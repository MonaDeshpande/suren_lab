def _render_optional_test_details(
    sr_no: int, test_keys: list[str], *, locked: bool
) -> None:
    """Method and remark edits stay closed until reception opens them."""
    from ui.test_method_rows import method_section_open, render_test_method_rows
    from ui.test_remark_rows import remark_section_open, render_test_remark_rows

    keys = [str(key or "").strip() for key in test_keys if str(key or "").strip()]
    if not keys:
        return
    with st.expander(
        "Method for each test (optional)",
        expanded=method_section_open(sr_no, keys),
    ):
        render_test_method_rows(sr_no, keys, locked=locked)
    with st.expander(
        "Add remarks (optional)",
        expanded=remark_section_open(sr_no, keys),
    ):
        render_test_remark_rows(sr_no, keys, locked=locked)


def _ensure_date_state(key: str) -> None:
    """Replace saved date text with a date before the date box is created."""
    from services.intake_draft import date_from_session_value

    current = st.session_state.get(key, None)
    parsed = date_from_session_value(current)
    if key not in st.session_state or current != parsed:
        st.session_state[key] = parsed


def sample_panel_title(
    sr_no: int, *, name: str = "", batch: str = "", qty: str = ""
) -> str:
    """Collapsed reception header: Sr. No., sample name, and batch or qty when set."""
    label = str(name or "").strip() or "(unnamed)"
    title = f"Sr. No. {sr_no} — {label}"
    extras: list[str] = []
    batch_text = str(batch or "").strip()
    qty_text = str(qty or "").strip()
    if batch_text:
        extras.append(f"Batch {batch_text}")
    if qty_text:
        extras.append(qty_text)
    if extras:
        title += " · " + " · ".join(extras)
    return title


def sample_panels_collapsed(filled_count: int) -> bool:
    """Collapse per-sample forms only when more than one row has data."""
    return filled_count > 1


def _sample_panel(title: str, *, collapsed: bool, key: str):
    """Expander when several samples are filled; plain block for a single sample."""
    if collapsed:
        return st.expander(title, expanded=False, key=key)
    from contextlib import nullcontext

    return nullcontext()


def _filled_sample_count(rows: list[dict]) -> int:
    return sum(1 for row in rows if _sample_row_nonempty(row))


def collect_form(
    prefill: Optional[Customer] = None,
    request_prefill: Optional[TestRequestData] = None,
    *,
    edit_mode: bool = False,
    sample_first: bool = False,
    include_customer_picker: bool = False,
    customer_from_master: bool = False,
    pinned_package_id: int | None = None,
    submit_label: str = "Save & Generate Form",
    actor=None,
) -> Optional[tuple[TestRequestData, str, str]]:
    """
    Render the main intake form and return data + edit reason on submit.

    Returns (TestRequestData, edit_reason, action) where action is ``save`` or
    ``preview``, or None when not submitted.
    """
    from services.samples import (
        LABEL_TO_REPORT_FORMAT,
        REPORT_FORMAT_BOTH,
        REPORT_FORMAT_LABELS,
        REPORT_FORMAT_WITHOUT_LOGO,
        REPORT_FORMAT_WITH_LOGO,
    )
    from services.custom_formulas import custom_formula_select_map
    from services.protocols.test_catalog import (
        CATEGORY_FOOD,
        CATEGORY_MICRO,
        CATEGORY_WATER,
        default_test_keys_for_category,
        get_test,
        normalize_category,
    )
    from services.sample_categories import category_select_options
    from services.test_packages import parameters_label_to_package_type

    report_format_options = list(REPORT_FORMAT_LABELS.values())

    cat_options = category_select_options()
    cat_key_by_label = {lbl: key for key, lbl in cat_options}

    def _row_base_test_keys(
        row: dict,
        category: str,
        *,
        report_format: str = REPORT_FORMAT_WITH_LOGO,
    ) -> list[str]:
        row_category = normalize_category(
            _category_key_from_row(row, cat_key_by_label)
        )
        if row_category == CATEGORY_WATER:
            return default_test_keys_for_category(CATEGORY_WATER)
        if row_category == CATEGORY_MICRO:
            return default_test_keys_for_category(CATEGORY_MICRO)
        if row_category == CATEGORY_FOOD:
            sample_name = _cell_text(row.get("Name of sample")).strip()
            if not sample_name:
                return []
            try:
                sr_no = int(row.get("Sr. No") or 0)
            except (TypeError, ValueError):
                sr_no = 0
            resolved = _food_resolved_for_row(row, row_category)
            wl, nwl = intake_effective_logo_lists(
                sr_no, resolved, report_format=report_format
            )
            fmt = report_format
            if fmt == REPORT_FORMAT_WITH_LOGO:
                return wl
            if fmt == REPORT_FORMAT_WITHOUT_LOGO:
                return nwl
            return _merge_test_keys(wl, nwl)
        return []

    def _custom_options_for_row(row: dict, category: str) -> dict[str, str]:
        row_category = normalize_category(
            _category_key_from_row(row, cat_key_by_label)
        )
        formulas = _cached_custom_formulas_for_scope(row_category)
        return custom_formula_select_map(formulas)

    def _merge_test_keys(base: list[str], custom: list[str]) -> list[str]:
        seen: set[str] = set()
        merged: list[str] = []
        for key in base + custom:
            if key and key not in seen:
                seen.add(key)
                merged.append(key)
        return merged

    def _custom_keys_for_row(row: dict, category: str) -> list[str]:
        try:
            sr_no = int(row.get("Sr. No") or 0)
        except (TypeError, ValueError):
            sr_no = 0
        options = _custom_options_for_row(row, category)
        selected_labels = st.session_state.get(f"custom_tests_sr_{sr_no}", [])
        return [options[label] for label in selected_labels if label in options]

    def _row_test_keys(
        row: dict,
        category: str,
        *,
        report_format: str = REPORT_FORMAT_WITH_LOGO,
    ) -> list[str]:
        row_cat = normalize_category(_category_key_from_row(row, cat_key_by_label))
        base = _row_base_test_keys(row, row_cat, report_format=report_format)
        custom = _custom_keys_for_row(row, row_cat)
        return _merge_test_keys(base, custom)

    if request_prefill is not None:
        apply_request_prefill(request_prefill)
        prefill = request_prefill.customer

    if pinned_package_id is not None:
        st.session_state["intake_pinned_package_id"] = int(pinned_package_id)

    customer_prefill = prefill
    if not sample_first and not customer_from_master:
        p = _sync_customer_prefill(prefill)

    editor_preview = _sample_editor_df_for_render()
    row_categories = [
        _category_key_from_row(row, cat_key_by_label)
        for row in editor_preview.to_dict(orient="records")
        if _sample_row_nonempty(row)
    ] or [CATEGORY_FOOD]
    filter_category = row_categories[0]
    food_package_first = (
        not edit_mode
        and row_categories
        and all(c == CATEGORY_FOOD for c in row_categories)
    )
    sec = ctr_section_numbers(
        sample_first=sample_first,
        include_customer_picker=include_customer_picker,
        filter_category=filter_category,
        food_package_first=food_package_first,
    )

    st.caption("* is required. (optional) can be left blank.")

    if filter_category == CATEGORY_WATER:
        st.info(
            "All **13 water protocol tests** are included automatically "
            "(11 chemical + 2 microbiological on the last Observation Table page). "
            f"Assign a **chemical analyst** and a **micro analyst** in "
            f"Section {sec['lab_workflow']}."
        )
    elif filter_category == CATEGORY_MICRO:
        st.info(
            "All **6 microbiological tests** are included automatically "
            "(Total Plate Count, T.coliform, E. Coli, Salmonella, "
            "Staphylococcus aureus, Yeast and Mould)."
        )
    elif filter_category == CATEGORY_FOOD:
        if food_package_first:
            st.info(
                "**Step 1:** Enter each sample **product name** in the table below. "
                "If no test package exists, create it under **Test packages** "
                "(your customer details are kept when you switch workspace). "
                "**Step 2:** After every product has a defined package, fill customer details."
            )
        else:
            st.info(
                "For each **Food** row: enter sample name (e.g. Jaggery, Masala). "
                "Tests load from that product's test package — pick report format "
                "and with-logo / without-logo tests. **Parameters** (FSSAI, Basic Nutrition, "
                "Detailed Nutrition, a saved name, or Other) is what prints in the CTR Parameters column only."
            )
    else:
        st.info(
            f"No catalog tests are defined yet for **{selected_cat_label}**. "
            "Assign custom formulas from Admin for this category."
        )

    from services.users import analyst_display_label, list_active_analysts

    analysts = list_active_analysts()
    analyst_options = [analyst_display_label(u) for u in analysts]
    label_to_id = {analyst_display_label(u): u.id for u in analysts}

    if not analyst_options:
        st.error("No active analyst users — create one in Admin before saving samples.")

    p_holder: list[Optional[Customer]] = [
        _sync_customer_prefill(prefill) if not sample_first else None
    ]

    def _render_customer_sections() -> int:
        nonlocal customer_prefill
        if include_customer_picker:
            picked = customer_picker(
                lookup_no=sec["customer_lookup"],
                customer_details_no=sec["customer_details"],
                key_prefix="ctr_edit_",
            )
            if picked is not None:
                customer_prefill = picked
            st.divider()
            if customer_prefill is not None:
                render_section_title(
                    "Edit reason (customer updates)",
                    "Required if you change permanent customer details for an existing GST record.",
                )
                edit_reason_field(key="new_ctr_customer_edit_reason")

        p_holder[0] = _sync_customer_prefill(customer_prefill)

        printed_sections = (
            f"Sections {sec['customer_details']}, {sec['request_details']}, "
            f"and {sec['sample_table']}"
        )
        st.markdown(
            f'<div class="sls-hint"><b>{printed_sections} — Customer Test Request '
            "(printed form)</b> — Fields below match the printed CTR (LLP.docx).</div>",
            unsafe_allow_html=True,
        )
        return render_customer_details_form(
            section_no=sec["customer_details"],
            show_gst_autoload=True,
        )

    def _render_request_details_section() -> None:
        render_section_title(
            f"{sec['request_details']}. Test request details",
            "Date, sampling, service, and payment fields printed on the CTR form.",
        )

        r1, r2 = st.columns(2)
        with r1:
            _ensure_date_state("f_request_date")
            st.date_input(
                "Sample receiving date *",
                key="f_request_date",
                value=None,
                help="Date the sample was received (printed on CTR and used as Sample Received On).",
            )
        with r2:
            st.number_input(
                "Number of Samples (optional)",
                min_value=0,
                max_value=100,
                value=1,
                step=1,
                key="f_number_of_samples",
            )

        st.text_area(
            "Payment Details (optional)",
            placeholder="Advance amount, UTR, billing notes…",
            height=70,
            key="f_payment_details",
        )

    def _render_lab_code_section() -> None:
        render_section_title(
            f"{sec['lab_code']}. Lab code",
            "One code for the whole request (printed on the CTR). Each sample gets "
            "the same base with /01, /02, … in Lab workflow and the verification checklist.",
        )
        st.text_input(
            "Lab code *",
            key="f_lab_code",
            placeholder="e.g. SLS/26/306",
            help=(
                "Enter once for all samples on this request. Sample IDs use /01, /02 "
                f"per row (Section {sec['lab_workflow']})."
            ),
        )

    @st.fragment
    def _sample_workflow_fragment(*, phase: str = "all") -> None:
        """Sample table and lab workflow — reruns live on edit."""
        run_table = phase in ("all", "table")
        run_workflow = phase in ("all", "workflow")

        if run_table:
            render_section_title(
                f"{sec['sample_table']}. Sample table",
                "Type **Sample Name**, **Batch No.**, and **Sample Quantity** in the table. "
                "Batch No. is optional. Set **Category** in the table dropdown: "
                "Food, Water, Micro, Cattle Feed / Fertilizer, or Other. "
                "For Other, type the category name under the row. "
                "Choose **Parameters** under the row for every category. "
                "A new name is saved and appears in the dropdown next time. "
                "Water and Micro tests are assigned automatically. "
                "When more than one sample is in the table, those details stay closed "
                "under **Sr. No. 1**, **Sr. No. 2**, and so on — open one sample at a time.",
            )

        default_rows = _default_sample_rows()
        if run_table:
            sync_sample_table_from_apply_stack()
            editor_df = _sample_editor_df_for_render()
            st.session_state[_SAMPLE_EDITOR_KEY] = editor_df
            if _SAMPLE_EDITOR_WIDGET_KEY not in st.session_state:
                st.session_state[_SAMPLE_EDITOR_KEY] = _migrate_sample_editor_df(
                    editor_df, filter_category
                )
                editor_df = st.session_state[_SAMPLE_EDITOR_KEY]

            if edit_mode and request_prefill is not None:
                locked = [
                    s.sample_code
                    for s in request_prefill.samples
                    if s.status != "pending"
                ]
                if locked:
                    st.warning(
                        "Sample codes and analyst assignments locked (analyst started): "
                        + ", ".join(locked)
                    )

            from services.sample_categories import INTAKE_CATEGORY_LABELS

            category_column = {
                "Category": st.column_config.SelectboxColumn(
                    "Category *",
                    options=list(INTAKE_CATEGORY_LABELS),
                    required=True,
                    help=(
                        "Food, Water, Micro, Cattle Feed / Fertilizer, or Other. "
                        "For Other, type the name under the row."
                    ),
                ),
                "_category_other": None,
            }
            column_config = {
                "Sr. No": st.column_config.NumberColumn("Sr. No", min_value=1, step=1),
                **category_column,
                "Name of sample": st.column_config.TextColumn("Sample Name *"),
                "Code/batch no.": st.column_config.TextColumn(
                    "Batch No.",
                    help="Customer batch/reference; optional; may repeat across rows.",
                ),
                "Sample qty.": st.column_config.TextColumn("Sample Quantity"),
                "Parameters": st.column_config.TextColumn(
                    "Parameters",
                    disabled=True,
                    help=(
                        "Chosen under the row: FSSAI, Basic Nutrition, "
                        "Detailed Nutrition, a saved name, or Other. "
                        "A new word is saved for the next sample. "
                        "Micro reports print this as Tests processed."
                    ),
                ),
                "_sample_id": None,
                "_status": None,
            }

            sample_df = st.data_editor(
                editor_df,
                num_rows="dynamic",
                use_container_width=True,
                hide_index=True,
                column_config=column_config,
                key=_SAMPLE_EDITOR_WIDGET_KEY,
            )
            sample_df = _restore_locked_row_categories(editor_df, sample_df)
            sample_df = _normalize_ctr_df(sample_df)
            st.session_state[_SAMPLE_EDITOR_KEY] = sample_df
            st.session_state[_SAMPLE_EDITOR_LIVE_KEY] = sample_df

            render_sample_table_toolbar(sample_df, list(INTAKE_CATEGORY_LABELS))

            table_rows = sample_df.to_dict(orient="records")
            collapse_sample_details = sample_panels_collapsed(
                _filled_sample_count(table_rows)
            )
            if collapse_sample_details:
                st.caption(
                    "Open each Sr. No. to choose parameters and tests for that sample."
                )

            for row in table_rows:
                row_category = _category_key_from_row(row, cat_key_by_label)
                try:
                    sr_no = int(row.get("Sr. No") or 0)
                except (TypeError, ValueError):
                    sr_no = 0
                if normalize_category(row_category) != CATEGORY_FOOD:
                    if _sample_row_nonempty(row) and sr_no:
                        sample_label = _cell_text(row.get("Name of sample")).strip()
                        with _sample_panel(
                            sample_panel_title(
                                sr_no,
                                name=sample_label,
                                batch=_cell_text(row.get("Code/batch no.")),
                                qty=_cell_text(row.get("Sample qty.")),
                            ),
                            collapsed=collapse_sample_details,
                            key=f"sample_tests_panel_{sr_no}",
                        ):
                            if row_category == CATEGORY_WATER:
                                st.caption(
                                    f"Sr. {sr_no} — **Water**: 13 protocol tests apply automatically "
                                    f"(assign chemical and micro analysts in Section {sec['lab_workflow']})."
                                )
                            elif row_category == CATEGORY_MICRO:
                                st.caption(
                                    f"Sr. {sr_no} — **Micro**: 6 microbiological tests apply automatically."
                                )
                            elif sample_label:
                                st.caption(f"Sr. {sr_no} — **{sample_label}**")
                            if row_category in (CATEGORY_WATER, CATEGORY_MICRO):
                                from ui.test_method_rows import render_named_uncustomized_tests

                                status = str(row.get("_status") or "pending")
                                _render_optional_test_details(
                                    sr_no,
                                    default_test_keys_for_category(row_category),
                                    locked=status != "pending",
                                )
                                render_named_uncustomized_tests(
                                    sr_no,
                                    locked=status != "pending",
                                )
                    continue
                sample_name = _cell_text(row.get("Name of sample")).strip()
                if not sample_name:
                    if _sample_row_nonempty(row):
                        st.caption(f"Sr. {sr_no}: enter sample name to load tests.")
                    continue
                status = str(row.get("_status") or "pending")
                locked = status != "pending"
                with _sample_panel(
                    sample_panel_title(
                        sr_no,
                        name=sample_name,
                        batch=_cell_text(row.get("Code/batch no.")),
                        qty=_cell_text(row.get("Sample qty.")),
                    ),
                    collapsed=collapse_sample_details,
                    key=f"sample_tests_panel_{sr_no}",
                ):
                    st.markdown(f"**Sr. {sr_no} — Sample & tests**")
                    st.caption(
                        "Parameters chosen under this row print in the CTR Parameters "
                        "column only. Tests below come from the full food catalog."
                    )
                    custom_count = len(
                        st.session_state.get(f"custom_tests_sr_{sr_no}", [])
                    )
                    resolved = _render_food_sample_package_block(
                        sr_no=sr_no,
                        sample_name=sample_name,
                        parameters_label="",
                        filter_category=row_category,
                        custom_count=custom_count,
                        actor=actor,
                    )
                    if resolved:
                        _render_food_intake_test_selection(
                            sr_no=sr_no,
                            resolved=resolved,
                            locked=locked,
                            report_format_options=report_format_options,
                        )
                        options = _custom_options_for_row(row, row_category)
                        if options:
                            st.multiselect(
                                f"Sr. {sr_no}: Additional formulas (optional)",
                                options=list(options.keys()),
                                key=f"custom_tests_sr_{sr_no}",
                                disabled=locked,
                                help="Optional custom tests from Admin for this category.",
                            )
                            from ui.components.food_package_ui import (
                                render_custom_formula_previews,
                            )

                            render_custom_formula_previews(sr_no, options)
                        fmt_label = str(
                            st.session_state.get(
                                f"workflow_report_format_{sr_no}",
                                REPORT_FORMAT_LABELS[REPORT_FORMAT_WITH_LOGO],
                            )
                        ).strip()
                        fmt_key = LABEL_TO_REPORT_FORMAT.get(
                            fmt_label, REPORT_FORMAT_WITH_LOGO
                        )
                        wl_keys, nwl_keys = intake_effective_logo_lists(
                            sr_no, resolved, report_format=fmt_key
                        )
                        if fmt_key == REPORT_FORMAT_WITH_LOGO:
                            names = ", ".join(get_test(k).name for k in wl_keys)
                            st.caption(f"Tests selected (with logo): {names or '—'}")
                        elif fmt_key == REPORT_FORMAT_WITHOUT_LOGO:
                            names = ", ".join(get_test(k).name for k in nwl_keys)
                            st.caption(f"Tests selected (without logo): {names or '—'}")
                        else:
                            wl = ", ".join(get_test(k).name for k in wl_keys)
                            nwl = ", ".join(get_test(k).name for k in nwl_keys)
                            st.caption(f"With-logo tests selected: {wl or '—'}")
                            st.caption(f"Without-logo tests selected: {nwl or '—'}")
                        selected_keys = _merge_test_keys(
                            wl_keys if fmt_key == REPORT_FORMAT_WITH_LOGO else (
                                nwl_keys if fmt_key == REPORT_FORMAT_WITHOUT_LOGO else _merge_test_keys(wl_keys, nwl_keys)
                            ),
                            _custom_keys_for_row(row, row_category),
                        )
                        _render_optional_test_details(
                            sr_no, selected_keys, locked=locked
                        )
                    from ui.test_method_rows import render_named_uncustomized_tests

                    render_named_uncustomized_tests(sr_no, locked=locked)

        if run_workflow:
            sample_df = _normalize_ctr_df(_current_sample_editor_df())

            pinned_by_sr: dict[int, tuple[Optional[int], Optional[int]]] = {}
            if edit_mode and request_prefill is not None:
                for s in request_prefill.samples:
                    if getattr(s, "package_id", None) is not None:
                        pinned_by_sr[s.sr_no] = (
                            s.package_id,
                            getattr(s, "package_version_no", None),
                        )

            st.markdown(
                f'<div class="sls-hint"><b>Section {sec["lab_workflow"]} — Lab workflow '
                "(not printed)</b> — Sample ID and analyst assignment for internal "
                "lab handoff only.</div>",
                unsafe_allow_html=True,
            )
            render_section_title(
                f"{sec['lab_workflow']}. Lab workflow",
                "Sample ID is auto-generated from the Lab Code "
                "(e.g. SLS/26/306/01, /02 for each sample on the request). "
                "Enter protocol number and assign analyst below. "
                "When more than one sample is listed, open each **Sr. No.** to enter "
                "protocol, analyst, and verification for that sample.",
            )

            st.text_area(
                "Internal notes (not printed on CTR)",
                height=70,
                key="f_sample_description",
                help="Optional reception notes; stored in the database but not on the printed form.",
            )

            analyst_select_options = [""] + analyst_options
            lab_code_preview = str(st.session_state.get("f_lab_code", "") or "")
            derived_codes = _sample_code_preview_map(lab_code_preview, sample_df)
            locked_code_by_sr: dict[int, str] = {}
            if edit_mode and request_prefill is not None:
                for s in request_prefill.samples:
                    if s.status != "pending" and s.sample_code:
                        locked_code_by_sr[s.sr_no] = s.sample_code
            workflow_rows = sample_df.to_dict(orient="records")
            collapse_workflow = sample_panels_collapsed(
                _filled_sample_count(workflow_rows)
            )
            if collapse_workflow:
                st.caption(
                    "Open each Sr. No. to enter protocol, analyst, and verification for that sample."
                )
            for row in workflow_rows:
                if not _sample_row_nonempty(row):
                    continue
                try:
                    sr_no = int(row.get("Sr. No") or 0)
                except (TypeError, ValueError):
                    continue
                status = str(row.get("_status") or "pending")
                locked = status != "pending"
                sample_label = _cell_text(row.get("Name of sample")).strip() or "(unnamed)"
                with _sample_panel(
                    sample_panel_title(
                        sr_no,
                        name=_cell_text(row.get("Name of sample")),
                        batch=_cell_text(row.get("Code/batch no.")),
                        qty=_cell_text(row.get("Sample qty.")),
                    ),
                    collapsed=collapse_workflow,
                    key=f"sample_workflow_panel_{sr_no}",
                ):

                    row_category = _category_key_from_row(row, cat_key_by_label)
                    if row_category != CATEGORY_FOOD:
                        st.session_state.setdefault(
                            f"workflow_report_format_{sr_no}",
                            REPORT_FORMAT_LABELS[REPORT_FORMAT_WITH_LOGO],
                        )

                    st.markdown(f"**Sr. {sr_no}** — {sample_label}")
                    if locked and sr_no in locked_code_by_sr:
                        sample_id_label = locked_code_by_sr[sr_no]
                    else:
                        sample_id_label = derived_codes.get(sr_no, "") or "—"
                    st.caption(f"Sample ID: **{sample_id_label}**")
                    if row_category == CATEGORY_FOOD:
                        st.text_input(
                            "Protocol No *",
                            key=f"workflow_protocol_no_{sr_no}",
                            disabled=locked,
                            help="Printed on the analyst protocol document.",
                        )
                    else:
                        p_col, r_col = st.columns(2)
                        with p_col:
                            st.text_input(
                                "Protocol No *",
                                key=f"workflow_protocol_no_{sr_no}",
                                disabled=locked,
                                help="Printed on the analyst protocol document.",
                            )
                        with r_col:
                            st.selectbox(
                                "Report format *",
                                options=report_format_options,
                                key=f"workflow_report_format_{sr_no}",
                                disabled=locked,
                                help=(
                                    "A uses with-logo tests; B uses without-logo; "
                                    "Both stores both sets separately."
                                ),
                            )
                    if row_category == CATEGORY_WATER:
                        chem_col, micro_col = st.columns(2)
                        with chem_col:
                            st.selectbox(
                                "Chemical analyst *",
                                options=analyst_select_options,
                                key=f"workflow_analyst_{sr_no}",
                                disabled=locked or not analyst_options,
                                help="Performs the 11 chemical water tests.",
                            )
                        with micro_col:
                            st.selectbox(
                                "Micro analyst *",
                                options=analyst_select_options,
                                key=f"workflow_micro_analyst_{sr_no}",
                                disabled=locked or not analyst_options,
                                help="Performs Total Coliform and E. coli on the last page.",
                            )
                    else:
                        st.selectbox(
                            "Assigned analyst *",
                            options=analyst_select_options,
                            key=f"workflow_analyst_{sr_no}",
                            disabled=locked or not analyst_options,
                        )

                    if row_category != CATEGORY_FOOD:
                        options = _custom_options_for_row(row, row_category)
                        if options:
                            st.multiselect(
                                f"Sr. {sr_no}: Additional formulas (optional)",
                                options=list(options.keys()),
                                key=f"custom_tests_sr_{sr_no}",
                                disabled=locked,
                                help="Optional custom tests from Admin for this category.",
                            )
                            from ui.components.food_package_ui import (
                                render_custom_formula_previews,
                            )

                            render_custom_formula_previews(sr_no, options)

                    if row_category in (CATEGORY_WATER, CATEGORY_MICRO):
                        auto_keys = intake_auto_test_keys_for_row(row, cat_key_by_label)
                        auto_names = ", ".join(get_test(k).name for k in auto_keys)
                        label = "Water" if row_category == CATEGORY_WATER else "Micro"
                        st.success(
                            f"**{label} — tests assigned automatically** ({len(auto_keys)}): "
                            f"{auto_names or '—'}"
                        )
                    elif row_category != CATEGORY_FOOD:
                        fmt_label = str(
                            st.session_state.get(
                                f"workflow_report_format_{sr_no}",
                                REPORT_FORMAT_LABELS[REPORT_FORMAT_WITH_LOGO],
                            )
                        ).strip()
                        fmt_key = LABEL_TO_REPORT_FORMAT.get(
                            fmt_label, REPORT_FORMAT_WITH_LOGO
                        )
                        row_keys = _row_test_keys(
                            row, row_category, report_format=fmt_key
                        )
                        names = ", ".join(get_test(k).name for k in row_keys)
                        st.caption(f"Tests included: {names or '—'}")

                    if f"verify_review_date_{sr_no}" not in st.session_state:
                        st.session_state[f"verify_review_date_{sr_no}"] = (
                            st.session_state.get("f_request_date")
                        )
                    sync_verify_sample_code(
                        derived_codes.get(sr_no, ""),
                        session=st.session_state,
                        sr_no=sr_no,
                        overwrite=True,
                    )
                    st.markdown("**Test request details (this sample)**")
                    rd1, rd2 = st.columns(2)
                    with rd1:
                        st.selectbox(
                            "Storage Temperature (optional)",
                            options=[""] + list(STORAGE_TEMPERATURE_OPTIONS),
                            format_func=lambda x: "Not specified" if x == "" else x,
                            key=f"f_storage_temperature_{sr_no}",
                            disabled=locked,
                        )
                        if (
                            st.session_state.get(f"f_storage_temperature_{sr_no}")
                            == STORAGE_TEMPERATURE_OTHER
                        ):
                            st.text_input(
                                "Storage temperature (other) (optional)",
                                key=f"f_storage_temperature_other_{sr_no}",
                                disabled=locked,
                            )
                        drawn_key = f"f_sample_drawn_by_{sr_no}"
                        drawn_current = sample_drawn_by_widget_value(
                            str(st.session_state.get(drawn_key, "") or ""),
                            None,
                        )
                        if (
                            drawn_key in st.session_state
                            and st.session_state.get(drawn_key) != drawn_current
                        ):
                            st.session_state[drawn_key] = drawn_current
                        st.selectbox(
                            "Sample Drawn by",
                            options=sample_drawn_by_options(
                                str(st.session_state.get(drawn_key, drawn_current) or "")
                            ),
                            key=drawn_key,
                            disabled=locked,
                        )
                        done_key = f"f_sampling_done_by_{sr_no}"
                        done_current = str(
                            st.session_state.get(done_key, SAMPLING_DONE_BY_UNSPECIFIED)
                            or SAMPLING_DONE_BY_UNSPECIFIED
                        )
                        done_options = sampling_done_by_options(done_current)
                        if done_key in st.session_state and done_current not in done_options:
                            st.session_state[done_key] = SAMPLING_DONE_BY_UNSPECIFIED
                        st.selectbox(
                            "Sampling done by",
                            options=done_options,
                            key=done_key,
                            disabled=locked,
                        )
                    with rd2:
                        st.radio(
                            "Service required (optional)",
                            options=["", "Urgent", "Regular"],
                            format_func=lambda x: "Not specified" if x == "" else x,
                            horizontal=True,
                            key=f"f_service_type_{sr_no}",
                            disabled=locked,
                        )
                        st.multiselect(
                            "Mode of report delivery (optional)",
                            options=DELIVERY_MODE_OPTIONS,
                            key=f"f_delivery_mode_{sr_no}",
                            disabled=locked,
                        )
                        st.radio(
                            "Decision Rule required (optional)",
                            options=["Not specified", "Yes", "No"],
                            horizontal=True,
                            key=f"f_decision_choice_{sr_no}",
                            disabled=locked,
                        )
                    st.text_area(
                        "Specific test method / Specification (optional)",
                        height=60,
                        key=f"f_test_method_spec_{sr_no}",
                        disabled=locked,
                    )
                    from ui.appearance_picker import render_appearance_picker
                    from ui.sample_condition_picker import render_sample_condition_picker

                    stored_condition = ""
                    stored_appearance = ""
                    if request_prefill is not None:
                        stored_row = next(
                            (s for s in request_prefill.samples if s.sr_no == sr_no),
                            None,
                        )
                        if stored_row is not None:
                            stored_condition = stored_row.verify_sample_condition or ""
                            stored_appearance = getattr(stored_row, "appearance", "") or ""
                    st.markdown("**Sample details**")
                    sd1, sd2 = st.columns(2)
                    with sd1:
                        render_sample_condition_picker(
                            f"f_condition_{sr_no}",
                            stored_condition,
                            select_label="Sample condition",
                            custom_label="Sample condition text",
                            disabled=locked,
                        )
                        render_appearance_picker(
                            f"f_appearance_{sr_no}",
                            stored_appearance,
                            select_label="Appearance",
                            disabled=locked,
                        )
                        st.text_input(
                            "Sampling method",
                            key=f"f_sampling_method_{sr_no}",
                            disabled=locked,
                        )
                    with sd2:
                        st.text_input(
                            "Location of sampling",
                            key=f"f_sampling_location_{sr_no}",
                            disabled=locked,
                        )
                        for date_label, date_key in (
                            ("Date of Manufacturing", f"f_mfg_date_{sr_no}"),
                            ("Best before", f"f_best_before_{sr_no}"),
                            ("Date of sampling", f"f_sampling_date_{sr_no}"),
                        ):
                            _ensure_date_state(date_key)
                            st.date_input(
                                date_label,
                                key=date_key,
                                value=None,
                                format="DD/MM/YYYY",
                                disabled=locked,
                            )
                    st.markdown("**Sample verification (printed on checklist)**")
                    shared_lab = request_lab_code_for_verification(lab_code_preview)
                    if shared_lab:
                        st.caption(
                            f"Lab code: **{shared_lab}** (same for all samples on this request)"
                        )
                    else:
                        st.caption(
                            "Lab code: enter **Lab Code** above — it applies to every sample."
                        )
                    v1, v2 = st.columns(2)
                    with v1:
                        _ensure_date_state(f"verify_review_date_{sr_no}")
                        st.date_input(
                            "Review Date *",
                            key=f"verify_review_date_{sr_no}",
                            disabled=locked,
                        )
                    with v2:
                        st.text_input(
                            "Sample Code (filled automatically)",
                            key=f"verify_sample_code_{sr_no}",
                            disabled=True,
                            help="Auto-filled from Lab Code (/01, /02, … per sample).",
                        )
                    v3, v4 = st.columns(2)
                    with v3:
                        st.radio(
                            "Checked for Sample Quantity *",
                            options=["Not specified", "Yes", "No"],
                            horizontal=True,
                            key=f"verify_qty_checked_{sr_no}",
                            disabled=locked,
                        )
                        st.radio(
                            "Checked for Availability of Chemical *",
                            options=["Not specified", "Yes", "No"],
                            horizontal=True,
                            key=f"verify_chemical_available_{sr_no}",
                            disabled=locked,
                        )
                        st.radio(
                            "Checked for Availability of Methods *",
                            options=["Not specified", "Yes", "No"],
                            horizontal=True,
                            key=f"verify_methods_available_{sr_no}",
                            disabled=locked,
                        )
                        st.radio(
                            "Informed testing Methods to Customer *",
                            options=["Not specified", "Yes", "No"],
                            horizontal=True,
                            key=f"verify_methods_informed_{sr_no}",
                            disabled=locked,
                        )
                    with v4:
                        st.radio(
                            "Informed turnaround time to Customer *",
                            options=["Not specified", "Yes", "No"],
                            horizontal=True,
                            key=f"verify_tat_informed_{sr_no}",
                            disabled=locked,
                        )
                        st.radio(
                            "Sample is ready to issue *",
                            options=["Not specified", "Yes", "No"],
                            horizontal=True,
                            key=f"verify_ready_to_issue_{sr_no}",
                            disabled=locked,
                        )
                        st.radio(
                            "About statement of conformity *",
                            options=["Not specified", "Yes", "No"],
                            horizontal=True,
                            key=f"verify_conformity_statement_{sr_no}",
                            disabled=locked,
                        )

    if customer_from_master:
        contact_count = 1
    else:
        contact_count = _render_customer_sections()
    _render_request_details_section()
    _render_lab_code_section()

    _sample_workflow_fragment(phase="all")
    sample_rows = _current_sample_editor_df().to_dict(orient="records")
    row_cats_in_table = [
        _category_key_from_row(r, cat_key_by_label)
        for r in sample_rows
        if _sample_row_nonempty(r)
    ]
    if CATEGORY_FOOD in row_cats_in_table:
        packages_ready, blocked = food_intake_packages_ready(
            sample_rows, filter_category
        )
        if not packages_ready:
            st.warning(
                "Define test packages for these products first (Sample registration tab), "
                "then continue with request details."
            )
            for item in blocked:
                st.markdown(f"- {item}")
            return None

    if edit_mode:
        edit_reason = edit_reason_field(key="ctr_edit_reason")
    else:
        edit_reason = ""

    btn_prev, btn_save = st.columns(2)
    with btn_prev:
        preview_clicked = st.button(
            "Preview Review of Request",
            use_container_width=True,
            disabled=not analyst_options,
            key="ctr_preview_button",
        )
    with btn_save:
        submitted = st.button(
            submit_label,
            use_container_width=True,
            type="primary",
            disabled=not analyst_options,
            key="ctr_save_button",
        )

    if not (preview_clicked or submitted):
        return None
    if preview_clicked:
        submit_action = "preview"
    else:
        submit_action = "save"

    sample_df = _sample_editor_df_for_render()
    from services.sample_categories import OTHER_CATEGORY_LABEL

    other_missing = []
    for idx, row in enumerate(sample_df.to_dict(orient="records")):
        if _cell_text(row.get("Category")).strip() != OTHER_CATEGORY_LABEL:
            continue
        typed = _cell_text(row.get("_category_other")).strip()
        if typed:
            continue
        sr = row.get("Sr. No") or (idx + 1)
        other_missing.append(f"Sample Sr. {sr}: enter a category name for Other.")
    if other_missing:
        for message in other_missing:
            st.error(message)
        return None
    customer_name = str(st.session_state.get("f_customer_name", "") or "")
    address = str(st.session_state.get("f_address", "") or "")
    contact_number = str(st.session_state.get("f_contact_number", "") or "")
    gst_number = str(st.session_state.get("f_gst_number", "") or "")
    request_date = st.session_state.get("f_request_date")
    lab_code = str(st.session_state.get("f_lab_code", "") or "")
    number_of_samples = st.session_state.get("f_number_of_samples", 1)
    sampling_choice = str(st.session_state.get("f_sampling_choice", "Not specified") or "")
    decision_choice = str(st.session_state.get("f_decision_choice", "Not specified") or "")
    service_type = str(st.session_state.get("f_service_type", "") or "")
    delivery_mode = format_delivery_modes(st.session_state.get("f_delivery_mode", []))
    storage_temperature = storage_temperature_for_save(
        str(st.session_state.get("f_storage_temperature", "") or ""),
        str(st.session_state.get("f_storage_temperature_other", "") or ""),
    )
    test_method_spec = str(st.session_state.get("f_test_method_spec", "") or "")
    payment_details = str(st.session_state.get("f_payment_details", "") or "")
    sample_description = str(st.session_state.get("f_sample_description", "") or "")

    # Map Yes/No radios to Optional[bool]
    def yn(choice: str) -> Optional[bool]:
        if choice == "Yes":
            return True
        if choice == "No":
            return False
        return None

    samples: list[SampleRow] = []
    save_derived_codes = _sample_code_preview_map(lab_code, sample_df)
    request_verify_lab = request_lab_code_for_verification(lab_code)

    def _yn_local(choice: str) -> Optional[bool]:
        if choice == "Yes":
            return True
        if choice == "No":
            return False
        return None

    for i, row in enumerate(sample_df.to_dict(orient="records"), start=1):
        sr = row.get("Sr. No") or i
        try:
            sr_no = int(sr)
        except (TypeError, ValueError):
            sr_no = i
        fmt_label = str(
            st.session_state.get(
                f"workflow_report_format_{sr_no}",
                REPORT_FORMAT_LABELS[REPORT_FORMAT_WITH_LOGO],
            )
            or ""
        ).strip()
        report_format = LABEL_TO_REPORT_FORMAT.get(fmt_label, REPORT_FORMAT_WITH_LOGO)
        row_category = _category_key_from_row(row, cat_key_by_label)
        row_keys = _row_test_keys(row, row_category, report_format=report_format)
        params_text = _cell_text(row.get("Parameters")).strip()
        resolved = None
        sample_name = _cell_text(row.get("Name of sample")).strip()
        ptype = None
        from services.parameter_master import PARAMETER_OTHER, resolved_parameter

        param_choice = st.session_state.get(f"sample_row_param_{i - 1}")
        param_other = st.session_state.get(f"sample_row_param_other_{i - 1}")
        if param_choice is None and param_other is None:
            parameters_field = params_text
            parameters_select = params_text
        else:
            parameters_field, param_invalid = resolved_parameter(
                None if param_choice is None else str(param_choice),
                None if param_other is None else str(param_other),
                params_text,
            )
            if param_invalid:
                st.error(
                    f"Sample Sr. {sr_no}: enter a parameter name for Other."
                )
                return None
            if str(param_choice or "").strip() == PARAMETER_OTHER:
                parameters_select = PARAMETER_OTHER
            else:
                parameters_select = parameters_field
        params_text = parameters_field
        if row_category == CATEGORY_FOOD and sample_name:
            resolved = _food_resolved_for_row(row, row_category)
            ptype = parameters_label_to_package_type(parameters_select) or None
        tests_with_logo: list[str] = []
        tests_without_logo: list[str] = []
        if row_category == CATEGORY_FOOD:
            tests_with_logo, tests_without_logo = intake_effective_logo_lists(
                sr_no, resolved, report_format=report_format
            )
        elif row_category == CATEGORY_WATER:
            display_names = ", ".join(get_test(k).name for k in row_keys)
            if report_format == REPORT_FORMAT_WITH_LOGO:
                tests_with_logo = list(row_keys)
            elif report_format == REPORT_FORMAT_WITHOUT_LOGO:
                tests_without_logo = list(row_keys)
            else:
                tests_with_logo = list(row_keys)
                tests_without_logo = list(row_keys)
        elif row_category == CATEGORY_MICRO:
            display_names = ", ".join(get_test(k).name for k in row_keys)
            if report_format == REPORT_FORMAT_WITH_LOGO:
                tests_with_logo = list(row_keys)
            elif report_format == REPORT_FORMAT_WITHOUT_LOGO:
                tests_without_logo = list(row_keys)
            else:
                tests_with_logo = list(row_keys)
                tests_without_logo = list(row_keys)
        else:
            display_names = params_text or ", ".join(
                get_test(k).name for k in row_keys
            )
        sample_id = row.get("_sample_id")
        if sample_id is not None and pd.isna(sample_id):
            sample_id = None
        elif sample_id is not None:
            try:
                sample_id = int(sample_id)
            except (TypeError, ValueError):
                sample_id = None
        status = _cell_text(row.get("_status")) or "pending"
        locked = status != "pending"
        analyst_label = str(
            st.session_state.get(f"workflow_analyst_{sr_no}", "") or ""
        ).strip()
        assigned_analyst_id = label_to_id.get(analyst_label)
        micro_label = str(
            st.session_state.get(f"workflow_micro_analyst_{sr_no}", "") or ""
        ).strip()
        assigned_micro_analyst_id = (
            label_to_id.get(micro_label)
            if row_category == CATEGORY_WATER
            else None
        )
        old_sample = None
        if locked and edit_mode and request_prefill is not None:
            old_sample = next(
                (s for s in request_prefill.samples if s.sr_no == sr_no),
                None,
            )
            protocol_no = (old_sample.protocol_no if old_sample else "") or ""
        else:
            protocol_no = str(
                st.session_state.get(f"workflow_protocol_no_{sr_no}", "") or ""
            ).strip()
        if locked and edit_mode and old_sample is not None:
            verify_review_date = old_sample.verify_review_date
            verify_lab_code = old_sample.verify_lab_code or request_verify_lab
            verify_sample_code = (
                getattr(old_sample, "verify_sample_code", None)
                or old_sample.sample_code
                or ""
            )
            verify_sample_condition = old_sample.verify_sample_condition or ""
            verify_qty_checked = old_sample.verify_qty_checked
            verify_chemical_available = old_sample.verify_chemical_available
            verify_methods_available = old_sample.verify_methods_available
            verify_methods_informed = old_sample.verify_methods_informed
            verify_tat_informed = old_sample.verify_tat_informed
            verify_ready_to_issue = old_sample.verify_ready_to_issue
            verify_conformity_statement = old_sample.verify_conformity_statement
        else:
            verify_review_date = st.session_state.get(f"verify_review_date_{sr_no}")
            verify_lab_code = request_verify_lab
            verify_sample_code = save_derived_codes.get(sr_no, "") or str(
                st.session_state.get(f"verify_sample_code_{sr_no}", "") or ""
            ).strip()
            stored_condition = ""
            if request_prefill is not None:
                stored = next(
                    (s for s in request_prefill.samples if s.sr_no == sr_no),
                    None,
                )
                if stored is not None:
                    stored_condition = stored.verify_sample_condition or ""
            verify_sample_condition = stored_condition
            verify_qty_checked = _yn_choice_to_bool(
                str(st.session_state.get(f"verify_qty_checked_{sr_no}", "") or "")
            )
            verify_chemical_available = _yn_choice_to_bool(
                str(
                    st.session_state.get(f"verify_chemical_available_{sr_no}", "")
                    or ""
                )
            )
            verify_methods_available = _yn_choice_to_bool(
                str(
                    st.session_state.get(f"verify_methods_available_{sr_no}", "")
                    or ""
                )
            )
            verify_methods_informed = _yn_choice_to_bool(
                str(
                    st.session_state.get(f"verify_methods_informed_{sr_no}", "")
                    or ""
                )
            )
            verify_tat_informed = _yn_choice_to_bool(
                str(st.session_state.get(f"verify_tat_informed_{sr_no}", "") or "")
            )
