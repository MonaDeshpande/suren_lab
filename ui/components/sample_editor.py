def _default_sample_rows(count: int = 1, *, default_category: str = "Food") -> list[dict]:
    return [
        {
            "Sr. No": i,
            "Category": default_category,
            "Name of sample": "",
            "Code/batch no.": "",
            "Sample qty.": "",
            "Parameters": "",
            "_category_other": "",
            "_sample_id": None,
            "_status": "pending",
        }
        for i in range(1, count + 1)
    ]
def _category_select_and_other(label: str, other: str) -> tuple[str, str]:
    """Keep Category inside the table dropdown. A typed name sits beside Other."""
    from services.sample_categories import INTAKE_CATEGORY_LABELS, OTHER_CATEGORY_LABEL

    text = (label or "").strip()
    detail = (other or "").strip()
    if text in INTAKE_CATEGORY_LABELS and text != OTHER_CATEGORY_LABEL:
        return text, ""
    if text == OTHER_CATEGORY_LABEL:
        return OTHER_CATEGORY_LABEL, detail
    if not text:
        return "Food", ""
    return OTHER_CATEGORY_LABEL, text
def _category_key_from_row(row: dict, cat_key_by_label: dict[str, str]) -> str:
    from services.protocols.test_catalog import CATEGORY_FOOD
    from services.sample_categories import OTHER_CATEGORY_LABEL, normalize_sample_category

    label = _cell_text(row.get("Category")).strip()
    other = _cell_text(row.get("_category_other")).strip()
    if label == OTHER_CATEGORY_LABEL:
        if other:
            return normalize_sample_category(other)
        return label
    if label in cat_key_by_label:
        return cat_key_by_label[label]
    if not label:
        return CATEGORY_FOOD
    return normalize_sample_category(label)
def _cell_text(value: object) -> str:
    """Normalize editor cells so None/NaN never render as the literal 'None'."""
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    text = str(value).strip()
    if text in {"None", "nan", "<NA>", "NaT"}:
        return ""
    return str(value) if not isinstance(value, str) else value
def _normalize_ctr_df(df: pd.DataFrame) -> pd.DataFrame:
    """Stable CTR table: fixed columns, empty strings instead of None/NaN."""
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return pd.DataFrame(_default_sample_rows())

    out = df.copy()
    for col in _CTR_TABLE_COLUMNS:
        if col not in out.columns:
            if col == "Sr. No":
                out[col] = list(range(1, len(out) + 1))
            elif col == "_sample_id":
                out[col] = None
            elif col == "_status":
                out[col] = "pending"
            else:
                out[col] = ""

    for col in _CTR_TEXT_COLUMNS:
        out[col] = [_cell_text(v) for v in out[col].tolist()]

    sr_vals: list[int] = []
    for i, raw in enumerate(out["Sr. No"].tolist(), start=1):
        try:
            sr_vals.append(int(raw))
        except (TypeError, ValueError):
            sr_vals.append(i)
    out["Sr. No"] = sr_vals

    sample_ids: list[object] = []
    for raw in out["_sample_id"].tolist():
        if raw is None:
            sample_ids.append(None)
            continue
        try:
            if pd.isna(raw):
                sample_ids.append(None)
                continue
        except (TypeError, ValueError):
            pass
        try:
            sample_ids.append(int(raw))
        except (TypeError, ValueError):
            sample_ids.append(None)
    out["_sample_id"] = sample_ids

    choices: list[str] = []
    details: list[str] = []
    for label, other in zip(out["Category"].tolist(), out["_category_other"].tolist()):
        choice, detail = _category_select_and_other(label, other)
        choices.append(choice)
        details.append(detail)
    out["Category"] = choices
    out["_category_other"] = details

    return out.loc[:, list(_CTR_TABLE_COLUMNS)]
def _reset_sample_editor(df: pd.DataFrame) -> None:
    """Replace editor data and clear widget state so Streamlit remounts cleanly."""
    normalized = _normalize_ctr_df(df)
    st.session_state[_SAMPLE_EDITOR_KEY] = normalized
    st.session_state[_SAMPLE_EDITOR_LIVE_KEY] = normalized
    st.session_state.pop(_SAMPLE_EDITOR_WIDGET_KEY, None)
def _apply_data_editor_state(base_df: pd.DataFrame, editing_state: dict) -> pd.DataFrame:
    """Merge Streamlit data_editor EditingState into a DataFrame."""
    out = _normalize_ctr_df(base_df).copy()
    edited = editing_state.get("edited_rows") or {}
    for idx_str, changes in edited.items():
        try:
            idx = int(idx_str)
        except (TypeError, ValueError):
            continue
        if idx < 0 or idx >= len(out):
            continue
        for col, val in (changes or {}).items():
            if col in out.columns:
                out.at[out.index[idx], col] = val

    for new_row in editing_state.get("added_rows") or []:
        if not isinstance(new_row, dict):
            continue
        row_dict = {col: new_row.get(col, "") for col in _CTR_TABLE_COLUMNS}
        if not row_dict.get("_status"):
            row_dict["_status"] = "pending"
        out = pd.concat([out, pd.DataFrame([row_dict])], ignore_index=True)

    deleted = editing_state.get("deleted_rows") or []
    if deleted:
        keep = [i for i in range(len(out)) if i not in deleted]
        out = out.iloc[keep].reset_index(drop=True)

    return _normalize_ctr_df(out)
def persist_sample_editor_state() -> None:
    """Snapshot sample table edits before leaving New request."""
    merged = _sample_editor_df_for_render()
    st.session_state[_SAMPLE_EDITOR_KEY] = merged
    st.session_state[_SAMPLE_EDITOR_LIVE_KEY] = merged
def _package_row_from_test_package(pkg, *, sr_no: int, param_label: str) -> dict:
    """One CTR sample-table row dict from a test package."""
    return {
        "Sr. No": sr_no,
        "Category": "Food",
        "Name of sample": pkg.sample_product_name,
        "Code/batch no.": "",
        "Sample qty.": "",
        "Parameters": param_label,
        "_category_other": "",
        "_sample_id": None,
        "_status": "pending",
    }
def rebuild_sample_df_from_apply_stack(
    stack: list[int],
    preserved_rows: list[dict] | None = None,
    *,
    get_package_fn=None,
) -> pd.DataFrame:
    """Build sample table rows from applied package ids (canonical multi-Apply list)."""
    from services.test_packages import PACKAGE_TYPES, get_package

    loader = get_package_fn or get_package
    preserved = preserved_rows or []
    records: list[dict] = []
    for i, pkg_id in enumerate(stack):
        pkg = loader(int(pkg_id))
        if pkg is None:
            continue
        sr_no = i + 1
        param_label = PACKAGE_TYPES.get(pkg.package_type, pkg.package_type_label)
        row = _package_row_from_test_package(
            pkg, sr_no=sr_no, param_label=param_label
        )
        if i < len(preserved):
            prev = preserved[i]
            renamed = _cell_text(prev.get("Name of sample")).strip()
            if renamed:
                row["Name of sample"] = renamed
            row["Code/batch no."] = _cell_text(prev.get("Code/batch no."))
            row["Sample qty."] = _cell_text(prev.get("Sample qty."))
        records.append(row)
    for extra in preserved[len(stack) :]:
        if not isinstance(extra, dict):
            continue
        suffix = {col: extra.get(col, "") for col in _CTR_TABLE_COLUMNS}
        if not suffix.get("_status"):
            suffix["_status"] = "pending"
        if suffix.get("_sample_id") is None:
            suffix["_sample_id"] = None
        records.append(suffix)
    for i, row in enumerate(records):
        row["Sr. No"] = i + 1
    if not records:
        return _normalize_ctr_df(pd.DataFrame(_default_sample_rows(1)))
    return _normalize_ctr_df(pd.DataFrame(records))
def build_sample_df_after_package_apply(
    current_df: pd.DataFrame,
    pkg,
) -> tuple[pd.DataFrame, int]:
    """
    Fill row 1 when the table is a single empty row; otherwise append the next row.

    Returns (normalized DataFrame, target Sr. No that received the package).
    Used in unit tests; production Apply uses intake_package_apply_stack.
    """
    from services.test_packages import PACKAGE_TYPES

    base = _normalize_ctr_df(current_df)
    param_label = PACKAGE_TYPES.get(pkg.package_type, pkg.package_type_label)
    records = base.to_dict(orient="records")
    single_empty = len(records) == 1 and not _sample_row_nonempty(records[0])
    if single_empty:
        target_idx = 0
        records[0] = _package_row_from_test_package(
            pkg, sr_no=1, param_label=param_label
        )
    else:
        target_idx = len(records)
        next_sr = 1
        if records:
            next_sr = max(int(r.get("Sr. No") or 0) for r in records) + 1
        records.append(
            _package_row_from_test_package(
                pkg, sr_no=next_sr, param_label=param_label
            )
        )
    for i, row in enumerate(records, start=1):
        row["Sr. No"] = i
    target_sr = target_idx + 1
    return _normalize_ctr_df(pd.DataFrame(records)), target_sr
def _seed_intake_row_from_package(sr_no: int, pkg) -> None:
    """Bind session state for a Food row filled from Apply package."""
    from services.samples import REPORT_FORMAT_LABELS, REPORT_FORMAT_WITH_LOGO
    from services.test_packages import PACKAGE_TYPES, package_to_resolved

    param_label = PACKAGE_TYPES.get(pkg.package_type, pkg.package_type_label)
    st.session_state[f"intake_row_package_id_{sr_no}"] = int(pkg.id)
    st.session_state[f"sample_row_param_{sr_no - 1}"] = param_label
    st.session_state[f"sample_row_param_other_{sr_no - 1}"] = ""
    st.session_state[f"test_package_type_{sr_no}"] = pkg.package_type_label
    st.session_state.setdefault(
        f"workflow_report_format_{sr_no}",
        REPORT_FORMAT_LABELS[REPORT_FORMAT_WITH_LOGO],
    )
    resolved = package_to_resolved(pkg)
    _sync_intake_from_resolved(sr_no, resolved, overwrite=True)
    saved_wl, saved_nwl = _saved_keys_from_resolved(resolved)
    if not saved_wl and not saved_nwl:
        saved_wl = list(pkg.test_keys_with_logo or [])
        saved_nwl = list(pkg.test_keys_without_logo or [])
        catalog_wl, catalog_nwl = _catalog_keys_from_resolved(resolved)
        _, wl_map = _intake_test_label_options(catalog_wl)
        _, nwl_map = _intake_test_label_options(catalog_nwl)
        st.session_state[f"intake_wl_keys_{sr_no}"] = list(saved_wl)
        st.session_state[f"intake_nwl_keys_{sr_no}"] = list(saved_nwl)
        st.session_state[f"intake_wl_labels_{sr_no}"] = _test_keys_to_labels(
            saved_wl, wl_map
        )
        st.session_state[f"intake_nwl_labels_{sr_no}"] = _test_keys_to_labels(
            saved_nwl, nwl_map
        )
    st.session_state[f"intake_resolved_fp_{sr_no}"] = _intake_resolved_fingerprint(
        resolved
    )
def apply_pinned_package_to_intake(pkg) -> int:
    """Append a test package to the intake stack and rebuild the sample table. Returns target Sr. No."""
    from services.test_packages import get_package

    st.session_state["intake_pinned_package_id"] = int(pkg.id)
    persist_sample_editor_state()
    preserved = _sample_editor_df_for_render().to_dict(orient="records")
    stack = list(st.session_state.get(INTAKE_PACKAGE_APPLY_STACK_KEY, []))
    stack.append(int(pkg.id))
    st.session_state[INTAKE_PACKAGE_APPLY_STACK_KEY] = stack
    df = rebuild_sample_df_from_apply_stack(stack, preserved)
    for sr_no, pkg_id in enumerate(stack, start=1):
        loaded = get_package(int(pkg_id))
        if loaded is not None:
            _seed_intake_row_from_package(sr_no, loaded)
    _reset_sample_editor(df)
    return len(stack)
def _rebind_row_packages_from_stack(stack: list[int]) -> None:
    """Point each applied row at its package without changing the report name or tests."""
    for index, pkg_id in enumerate(stack):
        st.session_state[f"intake_row_package_id_{index + 1}"] = int(pkg_id)


def _apply_stack_prefix_matches(stack: list[int]) -> bool:
    """True when the table still has a row for every applied package.

    A renamed sample name is the report name. It does not detach the package.
    """
    live = _current_sample_editor_df()
    return len(live) >= len(stack)


def sync_sample_table_from_apply_stack() -> None:
    """Realign stack-driven rows; keep manual rows after the apply prefix."""
    stack = list(st.session_state.get(INTAKE_PACKAGE_APPLY_STACK_KEY, []))
    if not stack:
        return
    if not _apply_stack_prefix_matches(stack):
        preserved = _current_sample_editor_df().to_dict(orient="records")
        _reset_sample_editor(rebuild_sample_df_from_apply_stack(stack, preserved))
    _rebind_row_packages_from_stack(stack)
def _sample_editor_df_for_render() -> pd.DataFrame:
    """Merge pending data_editor edits before passing data= to the widget."""
    base = _current_sample_editor_df()
    widget = st.session_state.get(_SAMPLE_EDITOR_WIDGET_KEY)
    if isinstance(widget, dict):
        return _apply_data_editor_state(base, widget)
    return base
def _current_sample_editor_df() -> pd.DataFrame:
    """
    Read the live sample table without writeback loops.

    Prefer the DataFrame snapshot written after each data_editor render.
    The widget key holds EditingState (dict), not a DataFrame — do not treat
    it as table data. Writing editor output back into the same key used as
    `data=` makes cell edits disappear on Enter — see Streamlit #7749.
    """
    live = st.session_state.get(_SAMPLE_EDITOR_LIVE_KEY)
    if isinstance(live, pd.DataFrame):
        return _normalize_ctr_df(live)
    # Legacy / unexpected: some Streamlit builds may mirror a DataFrame.
    widget_val = st.session_state.get(_SAMPLE_EDITOR_WIDGET_KEY)
    if isinstance(widget_val, pd.DataFrame):
        return _normalize_ctr_df(widget_val)
    stored = st.session_state.get(_SAMPLE_EDITOR_KEY)
    if isinstance(stored, pd.DataFrame):
        return _normalize_ctr_df(stored)
    return pd.DataFrame(_default_sample_rows())
def _sample_row_nonempty(row: dict) -> bool:
    if _cell_text(row.get("Name of sample")).strip():
        return True
    return any(
        _cell_text(row.get(col)).strip()
        for col in ("Sample qty.", "Parameters")
    )
def _sample_code_preview_map(lab_code: str, sample_df: pd.DataFrame) -> dict[int, str]:
    """Preview derived sample IDs for non-empty rows (by Sr. No)."""
    from services.samples import derive_sample_code

    filled_sr: list[int] = []
    for row in sample_df.to_dict(orient="records"):
        if not _sample_row_nonempty(row):
            continue
        try:
            filled_sr.append(int(row.get("Sr. No") or 0))
        except (TypeError, ValueError):
            continue
    filled_sr.sort()
    total = len(filled_sr)
    return {
        sr_no: derive_sample_code(lab_code, index=index, total=total)
        for index, sr_no in enumerate(filled_sr, start=1)
    }
def _migrate_sample_editor_df(df: pd.DataFrame, category: str) -> pd.DataFrame:
    """Normalize legacy wide editor state to the 5-column CTR table."""
    from services.protocols.test_catalog import CATEGORY_FOOD, normalize_category
    from services.samples import REPORT_FORMAT_LABELS, REPORT_FORMAT_WITH_LOGO

    if df is None or not isinstance(df, pd.DataFrame):
        return pd.DataFrame(_default_sample_rows())

    ready = [col for col in _CTR_TABLE_COLUMNS if col != "_category_other"]
    if all(c in df.columns for c in ready):
        return _normalize_ctr_df(df)

    if "Category" not in df.columns:
        from services.sample_categories import all_sample_categories

        default_label = all_sample_categories().get(
            normalize_category(category), "Food"
        )
        df = df.copy()
        df["Category"] = default_label

    rows: list[dict] = []
    for _, row in df.iterrows():
        try:
            sr_no = int(row.get("Sr. No") or len(rows) + 1)
        except (TypeError, ValueError):
            sr_no = len(rows) + 1

        params = ""
        if _cell_text(row.get("Parameters")).strip():
            params = _cell_text(row.get("Parameters"))
        elif _cell_text(row.get("Test type")).strip():
            params = _cell_text(row.get("Test type"))
        elif normalize_category(category) != CATEGORY_FOOD:
            params = _cell_text(row.get("Parameters"))

        rows.append(
            {
                "Sr. No": sr_no,
                "Name of sample": _cell_text(row.get("Name of sample")),
                "Code/batch no.": _cell_text(row.get("Code/batch no.")),
                "Category": _cell_text(row.get("Category")),
                "Sample qty.": _cell_text(row.get("Sample qty.")),
                "Parameters": params,
                "_category_other": _cell_text(row.get("_category_other")),
                "_sample_id": row.get("_sample_id"),
                "_status": _cell_text(row.get("_status")) or "pending",
            }
        )

        if "Assigned analyst" in df.columns:
            st.session_state.setdefault(
                f"workflow_analyst_{sr_no}",
                _cell_text(row.get("Assigned analyst")),
            )
        if "Micro analyst" in df.columns:
            st.session_state.setdefault(
                f"workflow_micro_analyst_{sr_no}",
                _cell_text(row.get("Micro analyst")),
            )
        if "Protocol No" in df.columns:
            st.session_state.setdefault(
                f"workflow_protocol_no_{sr_no}",
                _cell_text(row.get("Protocol No")),
            )
        if "Report format" in df.columns:
            fmt = _cell_text(row.get("Report format")).strip()
            st.session_state.setdefault(
                f"workflow_report_format_{sr_no}",
                fmt or REPORT_FORMAT_LABELS[REPORT_FORMAT_WITH_LOGO],
            )
        elif f"workflow_report_format_{sr_no}" not in st.session_state:
            st.session_state[f"workflow_report_format_{sr_no}"] = REPORT_FORMAT_LABELS[
                REPORT_FORMAT_WITH_LOGO
            ]

    return _normalize_ctr_df(
        pd.DataFrame(rows) if rows else pd.DataFrame(_default_sample_rows())
    )

from services.sampling_labels import (
    SAMPLE_DRAWN_BY_CUSTOMER,
    SAMPLE_DRAWN_BY_UNSPECIFIED,
    SAMPLING_DONE_BY_LAB,
    SAMPLING_DONE_BY_UNSPECIFIED,
    report_sample_drawn_by,
    report_sampling_done_by,
)

_SAMPLE_DRAWN_BY_OPTIONS = (SAMPLE_DRAWN_BY_UNSPECIFIED, SAMPLE_DRAWN_BY_CUSTOMER)
_SAMPLING_DONE_BY_OPTIONS = (SAMPLING_DONE_BY_UNSPECIFIED, SAMPLING_DONE_BY_LAB)


def _options_with_current(options: tuple[str, ...], current: str) -> list[str]:
    values = list(options)
    text = (current or "").strip()
    if text and text not in values:
        values.append(text)
    return values


def sample_drawn_by_options(current: str) -> list[str]:
    return _options_with_current(_SAMPLE_DRAWN_BY_OPTIONS, current)


def sampling_done_by_options(current: str) -> list[str]:
    return _options_with_current(_SAMPLING_DONE_BY_OPTIONS, current)


def sample_drawn_by_widget_value(
    sample_drawn_by: str | None, sampling_by_lab: bool | None
) -> str:
    """Dropdown value for a stored name. An old explicit No with no name is Customer."""
    return report_sample_drawn_by(sample_drawn_by, sampling_by_lab)


def sampling_done_by_widget_value(sampling_by_lab: bool | None) -> str:
    return report_sampling_done_by(sampling_by_lab)


def sample_drawn_by_for_save(choice: str) -> str:
    value = (choice or "").strip()
    if not value or value == SAMPLE_DRAWN_BY_UNSPECIFIED:
        return ""
    if value.lower() == SAMPLE_DRAWN_BY_CUSTOMER.lower():
        return SAMPLE_DRAWN_BY_CUSTOMER
    return value


def sampling_by_lab_for_save(choice: str) -> Optional[bool]:
    if (choice or "").strip() == SAMPLING_DONE_BY_LAB:
        return True
    return None


_SR_WIDGET_PREFIXES = (
    "f_storage_temperature_other_",
    "f_storage_temperature_",
    "f_condition_",
    "f_appearance_",
    "f_sample_drawn_by_",
    "f_sampling_done_by_",
    "f_sampling_method_",
    "f_sampling_location_",
    "f_sampling_date_",
    "f_mfg_date_",
    "f_best_before_",
    "f_sampling_choice_",
    "f_service_type_",
    "f_delivery_mode_",
    "f_decision_choice_",
    "f_test_method_spec_",
    "workflow_protocol_no_",
    "workflow_micro_analyst_",
    "workflow_analyst_",
    "workflow_report_format_",
    "verify_review_date_",
    "verify_lab_code_",
    "verify_sample_code_",
    "verify_sample_condition_",
    "verify_qty_checked_",
    "verify_chemical_available_",
    "verify_methods_available_",
    "verify_methods_informed_",
    "verify_tat_informed_",
    "verify_ready_to_issue_",
    "verify_conformity_statement_",
    "parameters_other_",
    "food_parameters_",
)
_ROW_WIDGET_PREFIXES = (
    "sample_row_water_param_other_",
    "sample_row_water_param_",
    "sample_row_param_other_",
    "sample_row_param_",
    "sample_row_category_other_",
    "sample_row_category_",
    "sample_row_name_",
    "sample_row_batch_",
)
# Longer stems first so intake_method_edit_for_ is not read as intake_method_.
_INTAKE_SR_PREFIXES = (
    "intake_pending_clear_package_",
    "intake_row_package_id_",
    "intake_tests_customized_",
    "intake_formula_preview_",
    "intake_package_cleared_",
    "intake_pending_restore_",
    "intake_pending_remove_",
    "intake_removed_tests_",
    "intake_inactive_keys_",
    "intake_package_purge_",
    "intake_resolved_fp_",
    "intake_named_method_",
    "intake_named_remark_",
    "intake_named_remove_",
    "intake_named_tests_",
    "intake_named_name_",
    "intake_named_add_",
    "intake_method_edit_for_",
    "intake_method_edit_",
    "intake_method_save_",
    "intake_method_del_",
    "intake_method_new_",
    "intake_method_add_",
    "intake_nwl_labels_",
    "intake_wl_labels_",
    "intake_nwl_keys_",
    "intake_wl_keys_",
    "intake_method_",
    "intake_remark_",
    "test_package_type_",
)


def _widget_index(prefix: str, key: str) -> int | None:
    """Leading integer after a widget prefix, or None when the key is not per-row."""
    rest = key[len(prefix) :]
    digits = rest.split("_", 1)[0]
    if digits.isdigit():
        return int(digits)
    return None


def _drop_stale_sample_widget_keys(kept_sr: set[int], kept_rows: set[int]) -> None:
    """Remove per-row widget values that belong to a different request."""
    for key in list(st.session_state.keys()):
        name = str(key)
        matched = False
        for prefix in _SR_WIDGET_PREFIXES:
            if name.startswith(prefix):
                sr_no = _widget_index(prefix, name)
                if sr_no is not None and sr_no not in kept_sr:
                    st.session_state.pop(key, None)
                matched = True
                break
        if matched:
            continue
        for prefix in _ROW_WIDGET_PREFIXES:
            if name.startswith(prefix):
                idx = _widget_index(prefix, name)
                if idx is not None and idx not in kept_rows:
                    st.session_state.pop(key, None)
                break


def _sync_request_prefill(request: TestRequestData) -> None:
    """Push request header + sample table into session_state widget keys."""
    req_key = f"req:{request.request_id}"
    if st.session_state.get("_prefill_request_key") != req_key:
        st.session_state["_prefill_request_key"] = req_key
        st.session_state["f_request_date"] = request.request_date
        st.session_state["f_lab_code"] = request.lab_code or ""
        st.session_state["f_number_of_samples"] = (
            int(request.number_of_samples) if request.number_of_samples else 1
        )
        st.session_state["f_sampling_choice"] = _bool_to_yn(request.sampling_by_lab)
        st.session_state["f_decision_choice"] = _bool_to_yn(request.decision_rule)
        st.session_state["f_service_type"] = request.service_type or ""
        st.session_state["f_delivery_mode"] = parse_delivery_modes(
            request.delivery_mode
        )
        storage_select = storage_temperature_select_value(request.storage_temperature)
        st.session_state["f_storage_temperature"] = storage_select
        if storage_select == STORAGE_TEMPERATURE_OTHER:
            st.session_state["f_storage_temperature_other"] = (
                request.storage_temperature or ""
            ).strip()
        st.session_state["f_test_method_spec"] = request.test_method_spec or ""
        st.session_state["f_payment_details"] = request.payment_details or ""
        st.session_state["f_sample_description"] = request.sample_description or ""

        from services.protocols.test_catalog import (
            CATEGORY_FOOD,
            normalize_category,
        )
        from services.parameter_master import (
            parameter_dropdown_options,
            parameter_select_value,
        )
        from services.test_packages import (
            ctr_parameters_label_for_sample,
            normalize_package_type,
            package_type_label,
            resolve_package_for_product,
            resolve_package_tests,
        )
        from services.samples import (
            REPORT_FORMAT_BOTH,
            REPORT_FORMAT_LABELS,
            REPORT_FORMAT_WITH_LOGO,
            normalize_report_format,
            report_format_label,
        )
        from services.users import analyst_display_label, list_active_analysts

        analysts = list_active_analysts()
        id_to_label = {u.id: analyst_display_label(u) for u in analysts}

        kept_sr = {int(s.sr_no) for s in request.samples}
        kept_rows = set(range(len(request.samples)))
        _drop_stale_sample_widget_keys(kept_sr, kept_rows)
        rows = []
        for s in request.samples:
            cat = normalize_category(s.category)
            if cat == CATEGORY_FOOD:
                params_val = ctr_parameters_label_for_sample(
                    parameters=s.parameters,
                    package_type=s.package_type,
                )
            else:
                params_val = (s.parameters or "").strip()
            param_choice, param_other = parameter_select_value(
                params_val,
                parameter_dropdown_options(current=params_val),
            )
            st.session_state[f"sample_row_param_{len(rows)}"] = param_choice
            st.session_state[f"sample_row_param_other_{len(rows)}"] = param_other
            from services.protocols.test_catalog import category_label

            cat_label = category_label(s.category)
            rows.append(
                {
                    "Sr. No": s.sr_no,
                    "Category": cat_label,
                    "Name of sample": s.sample_name or "",
                    "Code/batch no.": s.batch_code or "",
                    "Sample qty.": s.quantity or "",
                    "Parameters": params_val,
                    "_category_other": "",
                    "_sample_id": s.id,
                    "_status": s.status,
                }
            )
            header_protocol = ""
            if s.id:
                try:
                    from services.protocol_store import get_protocol_header

                    header = get_protocol_header(int(s.id))
                except Exception:
                    header = None
                if header is not None:
                    header_protocol = (header.protocol_no or "").strip()
            raw_storage = (
                getattr(s, "storage_temperature", None) or request.storage_temperature or ""
            )
            storage_select = storage_temperature_select_value(raw_storage)
            st.session_state[f"f_storage_temperature_{s.sr_no}"] = storage_select
            st.session_state[f"f_storage_temperature_other_{s.sr_no}"] = (
                str(raw_storage).strip()
                if storage_select == STORAGE_TEMPERATURE_OTHER
                else ""
            )
            samp = getattr(s, "sampling_by_lab", None)
            if samp is None:
                samp = request.sampling_by_lab
            st.session_state[f"f_sampling_done_by_{s.sr_no}"] = (
                sampling_done_by_widget_value(samp)
            )
            st.session_state[f"f_sample_drawn_by_{s.sr_no}"] = (
                sample_drawn_by_widget_value(
                    getattr(s, "sample_drawn_by", "") or "",
                    samp,
                )
            )
            dec = getattr(s, "decision_rule", None)
            if dec is None:
                dec = request.decision_rule
            st.session_state[f"f_decision_choice_{s.sr_no}"] = _bool_to_yn_choice(dec)
            st.session_state[f"f_service_type_{s.sr_no}"] = (
                getattr(s, "service_type", None) or request.service_type or ""
            )
            st.session_state[f"f_delivery_mode_{s.sr_no}"] = parse_delivery_modes(
                getattr(s, "delivery_mode", None) or request.delivery_mode or ""
            )
            st.session_state[f"f_test_method_spec_{s.sr_no}"] = (
                getattr(s, "test_method_spec", None) or request.test_method_spec or ""
            )
            st.session_state[f"workflow_analyst_{s.sr_no}"] = id_to_label.get(
                s.assigned_analyst_id, ""
            )
            st.session_state[f"workflow_micro_analyst_{s.sr_no}"] = id_to_label.get(
                getattr(s, "assigned_micro_analyst_id", None), ""
            )
            st.session_state[f"workflow_protocol_no_{s.sr_no}"] = (
                (getattr(s, "protocol_no", "") or "").strip() or header_protocol
            )
            st.session_state[f"workflow_report_format_{s.sr_no}"] = report_format_label(
                s.report_format
            )
            if cat == CATEGORY_FOOD:
                ptype = normalize_package_type(s.package_type)
                if ptype:
                    st.session_state[f"test_package_type_{s.sr_no}"] = package_type_label(
                        ptype
                    )
                resolved = None
                if (s.sample_name or "").strip():
                    if ptype:
                        resolved = resolve_package_tests(
                            s.sample_name or "", ptype, category=cat
                        )
                    else:
                        resolved = resolve_package_for_product(
                            s.sample_name or "", category=cat
                        )
                catalog_wl, catalog_nwl = (
                    _catalog_keys_from_resolved(resolved) if resolved else ([], [])
                )
                _, wl_map = _intake_test_label_options(catalog_wl)
                _, nwl_map = _intake_test_label_options(catalog_nwl)
                st.session_state[f"intake_wl_labels_{s.sr_no}"] = _test_keys_to_labels(
                    list(s.tests_with_logo or []), wl_map
                )
                st.session_state[f"intake_nwl_labels_{s.sr_no}"] = _test_keys_to_labels(
                    list(s.tests_without_logo or []), nwl_map
                )
                st.session_state[f"intake_wl_keys_{s.sr_no}"] = list(
                    s.tests_with_logo or []
                )
                st.session_state[f"intake_nwl_keys_{s.sr_no}"] = list(
                    s.tests_without_logo or []
                )
                mark_saved_intake_test_selection(
                    s.sr_no,
                    resolved,
                    list(s.tests_with_logo or []),
                    list(s.tests_without_logo or []),
                )
                st.session_state[f"intake_inactive_keys_{s.sr_no}"] = list(
                    getattr(s, "tests_inactive", None) or []
                )
                if getattr(s, "package_cleared", False):
                    st.session_state[f"intake_package_cleared_{s.sr_no}"] = True
            for method_key, method_text in (
                getattr(s, "chosen_methods", None) or {}
            ).items():
                st.session_state[f"intake_method_{s.sr_no}_{method_key}"] = (
                    method_text or ""
                )
            for remark_key, remark_text in (
                getattr(s, "chosen_remarks", None) or {}
            ).items():
                st.session_state[f"intake_remark_{s.sr_no}_{remark_key}"] = (
                    remark_text or ""
                )
            st.session_state[f"intake_named_tests_{s.sr_no}"] = [
                {
                    "name": str((item or {}).get("name") or "").strip(),
                    "method": str((item or {}).get("method") or "").strip(),
                    "remark": str((item or {}).get("remark") or "").strip(),
                }
                for item in (getattr(s, "named_pending_tests", None) or [])
                if str((item or {}).get("name") or "").strip()
            ]
            st.session_state[f"verify_review_date_{s.sr_no}"] = (
                s.verify_review_date or request.request_date
            )
            st.session_state[f"verify_lab_code_{s.sr_no}"] = request.lab_code or ""
            st.session_state[f"verify_sample_code_{s.sr_no}"] = (
                getattr(s, "verify_sample_code", None) or s.sample_code or ""
            )
            st.session_state[f"verify_sample_condition_{s.sr_no}"] = (
                s.verify_sample_condition or ""
            )
            st.session_state[f"f_condition_{s.sr_no}_condition_select"] = (
                s.verify_sample_condition or ""
            )
            st.session_state[f"f_condition_{s.sr_no}_condition_custom"] = ""
            st.session_state[f"f_condition_{s.sr_no}_condition_search"] = ""
            appearance_text = (getattr(s, "appearance", "") or "").strip()
            st.session_state[f"f_appearance_{s.sr_no}_appearance_select"] = (
                appearance_text
            )
            st.session_state[f"f_appearance_{s.sr_no}_appearance_custom"] = ""
            st.session_state[f"f_appearance_{s.sr_no}_appearance_search"] = ""
            st.session_state[f"f_sampling_method_{s.sr_no}"] = (
                getattr(s, "sampling_method", "") or ""
            )
            st.session_state[f"f_sampling_location_{s.sr_no}"] = (
                getattr(s, "sampling_location", "") or ""
            )
            st.session_state[f"f_mfg_date_{s.sr_no}"] = getattr(s, "mfg_date", None)
            st.session_state[f"f_best_before_{s.sr_no}"] = getattr(
                s, "best_before", None
            )
            st.session_state[f"f_sampling_date_{s.sr_no}"] = getattr(
                s, "sampling_date", None
            )
            st.session_state[f"verify_qty_checked_{s.sr_no}"] = _bool_to_yn_choice(
                s.verify_qty_checked
            )
            st.session_state[f"verify_chemical_available_{s.sr_no}"] = _bool_to_yn_choice(
                s.verify_chemical_available
            )
            st.session_state[f"verify_methods_available_{s.sr_no}"] = _bool_to_yn_choice(
                s.verify_methods_available
            )
            st.session_state[f"verify_methods_informed_{s.sr_no}"] = _bool_to_yn_choice(
                s.verify_methods_informed
            )
            st.session_state[f"verify_tat_informed_{s.sr_no}"] = _bool_to_yn_choice(
                s.verify_tat_informed
            )
            st.session_state[f"verify_ready_to_issue_{s.sr_no}"] = _bool_to_yn_choice(
                s.verify_ready_to_issue
            )
            st.session_state[f"verify_conformity_statement_{s.sr_no}"] = _bool_to_yn_choice(
                s.verify_conformity_statement
            )
        if not rows:
            rows = _default_sample_rows()
        _reset_sample_editor(pd.DataFrame(rows))
        if request.samples:
            from services.protocols.test_catalog import category_label

            st.session_state["sample_category_select"] = category_label(
                request.samples[0].category
            )
def apply_request_prefill(request: TestRequestData) -> None:
    """Load a saved request into CTR form session keys before widgets render."""
    _sync_request_prefill(request)
    _sync_customer_prefill(request.customer)


def _renumber_sample_rows(df: pd.DataFrame) -> pd.DataFrame:
    out = _normalize_ctr_df(df)
    for i, idx in enumerate(out.index):
        out.at[idx, "Sr. No"] = i + 1
    return out


def _mark_category_widgets_stale() -> None:
    """Drop per-row category widgets on the next run so they follow the table."""
    st.session_state["sample_category_widgets_stale"] = True


def _consume_stale_category_widgets() -> None:
    if not st.session_state.pop("sample_category_widgets_stale", None):
        return
    for key in list(st.session_state.keys()):
        name = str(key)
        if name.startswith(
            (
                "sample_row_category_",
                "sample_row_name_",
                "sample_row_batch_",
                "sample_row_water_param_",
            )
        ):
            st.session_state.pop(key, None)


def _mutate_sample_editor(mutator) -> None:
    base = _sample_editor_df_for_render()
    updated = _normalize_ctr_df(mutator(base))
    _reset_sample_editor(updated)


def add_sample_row_to_editor() -> None:
    """Append an empty pending sample row."""

    def mut(df: pd.DataFrame) -> pd.DataFrame:
        records = df.to_dict(orient="records")
        row = _default_sample_rows(1)[0]
        records.append(row)
        return _renumber_sample_rows(pd.DataFrame(records))

    _mutate_sample_editor(mut)
    _mark_category_widgets_stale()


def set_sample_row_category(row_index: int, label: str) -> None:
    """Set one pending row's category. A typed Other name is stored beside the dropdown."""
    from services.sample_categories import INTAKE_CATEGORY_LABELS, OTHER_CATEGORY_LABEL

    clean = (label or "").strip()
    if not clean or clean == OTHER_CATEGORY_LABEL:
        return

    def mut(df: pd.DataFrame) -> pd.DataFrame:
        if row_index < 0 or row_index >= len(df):
            return df
        status = str(df.iloc[row_index].get("_status") or "pending")
        if status != "pending":
            return df
        out = df.copy()
        idx = out.index[row_index]
        if clean in INTAKE_CATEGORY_LABELS:
            out.at[idx, "Category"] = clean
            out.at[idx, "_category_other"] = ""
        else:
            out.at[idx, "Category"] = OTHER_CATEGORY_LABEL
            out.at[idx, "_category_other"] = clean
        return out

    _mutate_sample_editor(mut)
    _mark_category_widgets_stale()


def _sample_id_or_none(raw: object) -> int | None:
    if raw is None:
        return None
    try:
        if pd.isna(raw):
            return None
    except (TypeError, ValueError):
        pass
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _restore_locked_row_categories(
    previous: pd.DataFrame, edited: pd.DataFrame
) -> pd.DataFrame:
    """Put back category on samples the analyst has already started."""
    if (
        previous is None
        or not isinstance(previous, pd.DataFrame)
        or previous.empty
        or edited is None
        or not isinstance(edited, pd.DataFrame)
        or edited.empty
    ):
        return edited
    prev = _normalize_ctr_df(previous)
    out = edited.copy()
    if "_category_other" not in out.columns:
        out["_category_other"] = ""
    if "Category" not in out.columns:
        out["Category"] = "Food"
    if "_sample_id" not in out.columns:
        return out
    if "_status" not in out.columns:
        out["_status"] = "pending"
    by_id: dict[int, pd.Series] = {}
    for _, row in prev.iterrows():
        sid = _sample_id_or_none(row.get("_sample_id"))
        if sid is not None:
            by_id[sid] = row
    for idx in out.index:
        sid = _sample_id_or_none(out.at[idx, "_sample_id"])
        if sid is None or sid not in by_id:
            continue
        original = by_id[sid]
        status = _cell_text(out.at[idx, "_status"]) or _cell_text(
            original.get("_status")
        ) or "pending"
        if status == "pending":
            continue
        out.at[idx, "Category"] = original["Category"]
        out.at[idx, "_category_other"] = original["_category_other"]
    return out


def set_sample_row_text(row_index: int, column: str, value: str) -> None:
    """Set one pending row's name, batch, parameters, or Other category name."""
    if column not in {
        "Name of sample",
        "Code/batch no.",
        "Parameters",
        "_category_other",
    }:
        return
    clean = (value or "").strip()

    def mut(df: pd.DataFrame) -> pd.DataFrame:
        if row_index < 0 or row_index >= len(df):
            return df
        status = str(df.iloc[row_index].get("_status") or "pending")
        if status != "pending":
            return df
        out = df.copy()
        out.at[out.index[row_index], column] = clean
        return out

    _mutate_sample_editor(mut)
    _mark_category_widgets_stale()


def _indexed_key_tail(prefix: str, key: str) -> tuple[int, str] | None:
    """Row number and the text after it, for a per-row session key."""
    rest = key[len(prefix) :]
    digits, sep, tail = rest.partition("_")
    if not digits.isdigit():
        return None
    return int(digits), (sep + tail if sep else "")


def _reindex_widget_keys(prefixes: tuple[str, ...], removed: int) -> None:
    """Drop keys for *removed* and move later rows down by one."""
    drops: list[str] = []
    moves: list[tuple[int, str, str]] = []
    for key in list(st.session_state.keys()):
        name = str(key)
        for prefix in prefixes:
            if not name.startswith(prefix):
                continue
            parsed = _indexed_key_tail(prefix, name)
            if parsed is None:
                break
            index, tail = parsed
            if index == removed:
                drops.append(name)
            elif index > removed:
                moves.append((index, name, f"{prefix}{index - 1}{tail}"))
            break
    for key in drops:
        st.session_state.pop(key, None)
    for _index, old, new in sorted(moves):
        st.session_state[new] = st.session_state.pop(old)


def remove_sample_row_at(row_index: int) -> None:
    """Remove a row by position; raises if sample is not pending."""
    base = _sample_editor_df_for_render()
    if row_index < 0 or row_index >= len(base):
        return
    status = str(base.iloc[row_index].get("_status") or "pending")
    if status != "pending":
        raise ValueError(
            "Cannot remove this sample — analyst work has already started."
        )
    stack = list(st.session_state.get(INTAKE_PACKAGE_APPLY_STACK_KEY, []) or [])
    if row_index < len(stack):
        stack.pop(row_index)
        st.session_state[INTAKE_PACKAGE_APPLY_STACK_KEY] = stack
    _reindex_widget_keys(_SR_WIDGET_PREFIXES + _INTAKE_SR_PREFIXES, row_index + 1)
    _reindex_widget_keys(_ROW_WIDGET_PREFIXES, row_index)

    def mut(df: pd.DataFrame) -> pd.DataFrame:
        if row_index < 0 or row_index >= len(df):
            return df
        status = str(df.iloc[row_index].get("_status") or "pending")
        if status != "pending":
            raise ValueError(
                "Cannot remove this sample — analyst work has already started."
            )
        out = df.drop(df.index[row_index]).reset_index(drop=True)
        return _renumber_sample_rows(out)

    _mutate_sample_editor(mut)
    _mark_category_widgets_stale()


def move_sample_row(row_index: int, direction: int) -> None:
    """Move a row up (-1) or down (+1) and renumber Sr. No."""

    def mut(df: pd.DataFrame) -> pd.DataFrame:
        target = row_index + direction
        if row_index < 0 or row_index >= len(df):
            return df
        if target < 0 or target >= len(df):
            return df
        records = df.to_dict(orient="records")
        records[row_index], records[target] = records[target], records[row_index]
        return _renumber_sample_rows(pd.DataFrame(records))

    _mutate_sample_editor(mut)
    _mark_category_widgets_stale()


def render_sample_table_toolbar(
    sample_df: pd.DataFrame,
    category_labels: list[str] | None = None,
) -> None:
    """Add rows, collect Other names and water parameters, then reorder or remove."""
    from services.sample_categories import OTHER_CATEGORY_LABEL

    _ = category_labels
    _consume_stale_category_widgets()
    if st.button("Add sample", key="sample_table_add_row", type="secondary"):
        add_sample_row_to_editor()
        st.rerun()

    records = sample_df.to_dict(orient="records")
    if records:
        st.caption(
            "For **Other**, type the category name. "
            "Choose **Parameters** for each sample: FSSAI, Basic Nutrition, "
            "Detailed Nutrition, a saved name, or Other. "
            "A new word is saved and can be selected next time. "
            "It is printed on the request and does not change which tests apply."
        )
    for idx, row in enumerate(records):
        sr = row.get("Sr. No")
        status = str(row.get("_status") or "pending")
        locked = status != "pending"
        choice = _cell_text(row.get("Category")).strip()
        stored_other = _cell_text(row.get("_category_other")).strip()
        if choice == OTHER_CATEGORY_LABEL:
            other_key = f"sample_row_category_other_{idx}"
            if other_key not in st.session_state:
                st.session_state[other_key] = stored_other
            typed = st.text_input(
                f"Category name for Sr. {sr} *",
                key=other_key,
                disabled=locked,
                placeholder="Type any category",
            )
            if not locked:
                typed_clean = (typed or "").strip()
                if typed_clean != stored_other:
                    set_sample_row_text(idx, "_category_other", typed_clean)
                    st.rerun()
        if choice:
            from services.parameter_master import (
                PARAMETER_OTHER,
                parameter_dropdown_options,
                parameter_select_value,
            )

            param_cell = _cell_text(row.get("Parameters")).strip()
            has_name = bool(_cell_text(row.get("Name of sample")).strip())
            required = choice == "Food"
            listed_options = parameter_dropdown_options(current=param_cell)
            if not required:
                listed_options = [""] + [
                    item for item in listed_options if item != ""
                ]
            default_param, default_param_other = parameter_select_value(
                param_cell,
                listed_options,
            )
            if required and not default_param:
                for item in listed_options:
                    if item and item != PARAMETER_OTHER:
                        default_param = item
                        default_param_other = ""
                        break
            if default_param not in listed_options:
                default_param = next(
                    (
                        item
                        for item in listed_options
                        if item and item != PARAMETER_OTHER
                    ),
                    listed_options[0] if listed_options else "",
                )
                default_param_other = ""
            param_key = f"sample_row_param_{idx}"
            param_other_key = f"sample_row_param_other_{idx}"
            if param_key not in st.session_state:
                st.session_state[param_key] = default_param
            if param_other_key not in st.session_state:
                st.session_state[param_other_key] = default_param_other
            p1, p2 = st.columns(2)
            with p1:
                listed_choice = st.selectbox(
                    f"Parameters for Sr. {sr}"
                    + (" *" if required else " (optional)"),
                    options=listed_options,
                    key=param_key,
                    disabled=locked,
                    help=(
                        "FSSAI, Basic Nutrition, Detailed Nutrition, a saved name, "
                        "or Other. A new word is saved for the next sample."
                    ),
                )
            listed_typed = ""
            if listed_choice == PARAMETER_OTHER:
                with p2:
                    listed_typed = st.text_input(
                        f"Parameter name for Sr. {sr} *",
                        key=param_other_key,
                        disabled=locked,
                        placeholder="Type the parameter",
                    )
            if locked:
                continue
            if listed_choice == PARAMETER_OTHER:
                typed_param = (listed_typed or "").strip()
                if typed_param and typed_param != param_cell:
                    set_sample_row_text(idx, "Parameters", typed_param)
                    st.rerun()
            elif listed_choice != param_cell and (
                has_name or param_cell or not required
            ):
                set_sample_row_text(idx, "Parameters", listed_choice)
                st.rerun()

    if len(records) <= 1:
        return

    st.caption("Reorder or remove samples (pending rows only). Started samples stay locked.")
    for idx, row in enumerate(records):
        name = _cell_text(row.get("Name of sample")).strip() or "(unnamed)"
        status = str(row.get("_status") or "pending")
        locked = status != "pending"
        c1, c2, c3, c4, c5 = st.columns([1, 4, 1, 1, 1])
        with c1:
            st.write(f"**{row.get('Sr. No')}**")
        with c2:
            label = name if not locked else f"{name} — locked ({status})"
            st.write(label)
        with c3:
            if st.button("Up", key=f"sample_row_up_{idx}", disabled=idx == 0):
                move_sample_row(idx, -1)
                st.rerun()
        with c4:
            if st.button(
                "Down",
                key=f"sample_row_down_{idx}",
                disabled=idx >= len(records) - 1,
            ):
                move_sample_row(idx, 1)
                st.rerun()
        with c5:
            if st.button(
                "Remove",
                key=f"sample_row_remove_{idx}",
                disabled=locked,
            ):
                try:
                    remove_sample_row_at(idx)
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
