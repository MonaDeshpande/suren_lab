"""
pages/2_Analyst.py
------------------
Analyst workspace:

1. Find sample by lab code or sample code/name (50-day window)
2. Fill protocol header (same 2 rows for ANY sample)
3. Appearance
4. Select a catalog test assigned by reception → same worksheet/formula
   for that test_key regardless of sample name (e.g. Moisture always identical)
5. Save / edit result (popup if required fields empty; re-save overwrites)
6. Page-1 summary from saved results → generate protocol PDF/DOCX
7. Update sample status (pending → in progress → completed)
"""

from __future__ import annotations

from datetime import date, datetime

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

from db.connection import test_connection  # noqa: E402
from services.branding import ORGANIZATION_NAME  # noqa: E402
from services.audit import (  # noqa: E402
    actor_display_name,
    format_stamp_datetime,
    log_from_user,
    now_lab,
)
from services.auth import get_session_user  # noqa: E402
from services.protocol_docx import (  # noqa: E402
    suggest_protocol_filename,
    unsaved_selected_test_names,
)
from services.docx_to_pdf import format_word_conversion_error  # noqa: E402
from services.protocol_pdf import generate_protocol_documents  # noqa: E402
from services.appearance_master import get_or_create_appearance  # noqa: E402
from ui.appearance_picker import (  # noqa: E402
    render_appearance_picker,
    resolve_appearance_text,
)
from services.protocol_store import (  # noqa: E402
    ProtocolHeader,
    default_protocol_disclaimer_text,
    get_protocol_header,
    get_result_context,
    list_results,
    result_is_complete_for_protocol,
    result_is_skipped,
    save_test_result,
    skip_confirmation_accepted,
    skip_test_result,
    upsert_protocol_header,
    validate_analysis_date_range,
)
from services.protocols.test_catalog import (
    CATEGORY_MICRO,
    CATEGORY_WATER,
    TEST_CATALOG,
    WATER_MICRO_TEST_KEYS,
    get_test,
    is_dry_basis_test,
    moisture_ctx_key_for,
    normalize_category,
    nutrition_formula_display,
    protein_normality_key,
    protein_titrant_from,
    PROTEIN_TITRANT_NAOH,
)  # noqa: E402
from services.worksheet_inputs import apply_composite_defaults  # noqa: E402
from services.custom_formulas import (  # noqa: E402
    FORMULA_KIND_EXPRESSION,
    get_formula,
    list_formula_options,
    resolve_lab_test,
)
from services.worksheet_preview import preview_test_calculation  # noqa: E402
from services.samples import (  # noqa: E402
    SAMPLE_RETENTION_DAYS,
    ALLOWED_STATUSES,
    SampleRecord,
    analyst_test_checklist_rows,
    assigned_test_keys_for_sample,
    results_for_analyst_role,
    dedupe_samples_by_code,
    get_by_code,
    list_open,
    sample_scope_for_user,
    search_open,
    update_status,
    water_analyst_test_keys,
    water_protocol_includes_micro,
)
from ui.auth import require_page_access  # noqa: E402
from ui.components import (  # noqa: E402
    inject_styles,
    render_db_status,
    render_hero,
    render_section_title,
)
from ui.validation import show_missing_or_error  # noqa: E402

st.set_page_config(
    page_title=f"{ORGANIZATION_NAME} — Analyst",
    page_icon="🔬",
    layout="wide",
    initial_sidebar_state="expanded",
)

ANALYST_SEARCH_BY = ("lab_code", "sample")

_SEARCH_LABELS = {
    "lab_code": "Lab code",
    "sample": "Sample",
}

_SEARCH_PLACEHOLDERS = {
    "lab_code": "e.g. LAB/CTR/26/001",
    "sample": "Sample code or sample name",
}


def _fmt_dt(value) -> str:
    if value is None:
        return "—"
    if isinstance(value, datetime):
        return value.strftime("%d/%m/%Y %H:%M")
    return str(value)


def _samples_table_rows(
    samples: list[SampleRecord],
    *,
    show_analyst: bool = False,
) -> list[dict]:
    """Common columns for search hits and the open queue."""
    from services.protocols.test_catalog import category_label

    rows = []
    for s in samples:
        row = {
            "Lab code": s.lab_code or "—",
            "Sample code": s.sample_code,
            "Protocol No": getattr(s, "protocol_no", "") or "—",
            "Sample name": s.sample_name or "—",
            "Category": category_label(s.category),
            "Status": s.status,
            "Expires": _fmt_dt(s.expires_at),
        }
        if show_analyst:
            row["Chemical analyst"] = s.assigned_analyst_name or "—"
            if normalize_category(s.category) == CATEGORY_WATER:
                row["Micro analyst"] = getattr(s, "assigned_micro_analyst_name", "") or "—"
        rows.append(row)
    return rows


@st.dialog("Skip this test")
def confirm_skip_test(sample_id: int, test_key: str, test_name: str, actor) -> None:
    """Ask the analyst to type yes before marking a test as not required."""
    st.markdown("Are you sure you want to skip this test?")
    st.markdown(f"**{test_name}**")
    typed = st.text_input(
        "Type yes to confirm",
        key=f"analyst_skip_typed_{sample_id}_{test_key}",
    )
    if st.button(
        "Skip test",
        type="primary",
        key=f"analyst_skip_confirm_{sample_id}_{test_key}",
    ):
        if skip_confirmation_accepted(typed):
            skip_test_result(sample_id, test_key, actor=actor)
            st.session_state.pop(f"analyst_skip_open_{sample_id}", None)
            st.rerun()
        else:
            st.error("Type yes to skip this test.")
    if st.button("Cancel", key=f"analyst_skip_cancel_{sample_id}_{test_key}"):
        st.session_state.pop(f"analyst_skip_open_{sample_id}", None)
        st.rerun()


def main() -> None:
    require_page_access("analyst")
    actor = get_session_user()

    inject_styles()
    render_hero(
        title="Analyst — Sample protocol",
        subtitle=(
            f"Results are stored for <b>{SAMPLE_RETENTION_DAYS} days</b>. Find by lab code or sample, "
            "then reopen and edit until expiry. Catalog tests (e.g. <b>Moisture</b>) always "
            "use the same inputs and formula. Final customer Test Report is generated by "
            "<b>Reviewer</b>."
        ),
        badge=f"{SAMPLE_RETENTION_DAYS}-day find &amp; edit",
    )

    ok, msg = test_connection()
    render_db_status(ok, msg)
    st.write("")
    if not ok:
        st.error("Database not connected.")
        st.stop()

    scope_id, scoped = sample_scope_for_user(actor)
    scope_kw = {"assigned_analyst_id": scope_id} if scoped else {}

    # ----- Find sample (lab code / sample) -----
    render_section_title(
        "1. Find sample",
        f"Search within the {SAMPLE_RETENTION_DAYS}-day retention window, then open to edit results."
        + (" Only samples assigned to you are shown." if scoped else ""),
    )
    if st.session_state.get("analyst_search_by") not in ANALYST_SEARCH_BY:
        st.session_state["analyst_search_by"] = ANALYST_SEARCH_BY[0]
    search_by = st.radio(
        "Search by",
        options=list(ANALYST_SEARCH_BY),
        format_func=lambda k: _SEARCH_LABELS[k],
        horizontal=True,
        key="analyst_search_by",
    )
    c1, c2 = st.columns([3, 1])
    with c1:
        search_query = st.text_input(
            _SEARCH_LABELS[search_by],
            placeholder=_SEARCH_PLACEHOLDERS[search_by],
            key="analyst_search_query",
        )
    with c2:
        st.write("")
        st.write("")
        do_search = st.button("Search", type="primary", use_container_width=True)

    selected = None
    search_hits: list[SampleRecord] = []

    if do_search:
        if not search_query.strip():
            st.warning("Enter a search term.")
        else:
            try:
                search_hits = search_open(
                    search_query, by=search_by, limit=50, **scope_kw
                )
            except Exception as exc:  # noqa: BLE001
                st.error(str(exc))
                search_hits = []
            st.session_state["analyst_search_hits"] = [
                s.sample_code for s in search_hits
            ]
            if not search_hits:
                st.warning(
                    f"No matching samples in the {SAMPLE_RETENTION_DAYS}-day window."
                    + (" None are assigned to you." if scoped else "")
                )

    search_hits = dedupe_samples_by_code(search_hits)

    # Restore last search hit codes for selectbox when not re-searching this run
    if not search_hits and st.session_state.get("analyst_search_hits"):
        for code in st.session_state["analyst_search_hits"]:
            rec = get_by_code(code, **scope_kw)
            if rec:
                search_hits.append(rec)
        search_hits = dedupe_samples_by_code(search_hits)

    if search_hits:
        st.dataframe(
            pd.DataFrame(
                _samples_table_rows(search_hits, show_analyst=not scoped)
            ),
            use_container_width=True,
            hide_index=True,
        )
        pick_search = st.selectbox(
            "Select from search results",
            ["—"] + [s.sample_code for s in search_hits],
            key="analyst_pick_search",
        )
        if pick_search != "—":
            selected = get_by_code(pick_search, **scope_kw)
            if selected:
                st.session_state["analyst_active_code"] = selected.sample_code

    if selected is None and st.session_state.get("analyst_active_code"):
        selected = get_by_code(st.session_state["analyst_active_code"], **scope_kw)

    status_filter = st.selectbox(
        "Queue filter",
        ["all", "pending", "in_progress", "completed"],
        format_func=lambda x: x.replace("_", " ").title() if x != "all" else "All open",
    )

    filt = None if status_filter == "all" else status_filter
    try:
        queue = list_open(limit=50, status=filt, **scope_kw)
    except Exception as exc:  # noqa: BLE001
        st.error(str(exc))
        st.info("Run: scripts/migrate_sample_assignment.sql against the database.")
        st.stop()

    queue = dedupe_samples_by_code(queue)

    render_section_title(
        "2. Open samples",
        (
            "Your assigned non-expired jobs. Select one to edit."
            if scoped
            else "All non-expired jobs. Select one to edit."
        ),
    )
    if queue:
        st.dataframe(
            pd.DataFrame(
                _samples_table_rows(queue, show_analyst=not scoped)
            ),
            use_container_width=True,
            hide_index=True,
        )
        pick = st.selectbox(
            "Select from queue",
            ["—"] + [s.sample_code for s in queue],
            key="analyst_pick_queue",
        )
        if pick != "—":
            selected = get_by_code(pick, **scope_kw)
            if selected:
                st.session_state["analyst_active_code"] = selected.sample_code

    if selected is None:
        if not queue and not search_hits:
            if scoped:
                st.info(
                    f"No samples assigned to you in the {SAMPLE_RETENTION_DAYS}-day window."
                )
        elif queue:
            st.info("Choose the sample from Select from queue.")
        else:
            st.info("Choose the sample from Select from search results.")
        return

    st.divider()
    from services.protocols.test_catalog import category_label

    st.markdown(
        f"**Active:** `{selected.sample_code}` — **{selected.sample_name}**  \n"
        f"Category: **{category_label(selected.category)}** · "
        f"Lab code: `{selected.lab_code or '—'}` · "
        f"Expires: {_fmt_dt(selected.expires_at)}"
    )

    # ----- Protocol header (reception-owned fields are read-only) -----
    render_section_title(
        "3. Protocol header",
        "Protocol No, Issued to, and Issued by are set by Reception. "
        "You enter Date of Analysis and Appearance here.",
    )
    existing = get_protocol_header(selected.id)
    received_on = (
        (existing.sample_received_on if existing else None)
        or selected.request_date
    )
    protocol_no_display = (
        (existing.protocol_no if existing else "")
        or getattr(selected, "protocol_no", "")
        or "—"
    )
    issued_to_display = (
        (existing.issued_to if existing else "")
        or selected.assigned_analyst_name
        or "—"
    )
    issued_by_display = (existing.issued_by if existing else "") or "—"
    st.caption(
        "Sample Received On (from Reception): "
        + (received_on.isoformat() if received_on else "— not set on CTR yet")
    )
    h1, h2, h3 = st.columns(3)
    with h1:
        st.text_input("Protocol No", value=protocol_no_display, disabled=True)
    with h2:
        st.text_input("Sample Issued to", value=issued_to_display, disabled=True)
    with h3:
        st.text_input("Sample Issued by", value=issued_by_display, disabled=True)

    _stored_appearance = (existing.appearance_text if existing else "") or ""
    _default_analysis_from = (
        (existing.date_of_analysis_from if existing else None)
        or (existing.date_of_analysis if existing else None)
        or date.today()
    )
    _default_analysis_to = (
        (existing.date_of_analysis_to if existing else None)
        or (existing.date_of_analysis if existing else None)
        or _default_analysis_from
    )
    _default_disclaimer = (
        (existing.protocol_disclaimer_text if existing else "")
        or default_protocol_disclaimer_text()
    )

    with st.form("protocol_header_form"):
        analysis_from = st.date_input(
            "Analysis Date From",
            value=_default_analysis_from,
        )
        analysis_to = st.date_input(
            "Analysis Date To",
            value=_default_analysis_to,
        )
        appearance_choice, custom_appearance, appearance_search = render_appearance_picker(
            f"hdr_{selected.id}",
            _stored_appearance,
        )
        protocol_disclaimer = st.text_area(
            "Protocol disclaimer",
            value=_default_disclaimer,
            height=180,
            help="Editable disclaimer printed below the protocol tables.",
        )
        save_hdr = st.form_submit_button("Save analysis date & appearance", type="primary")

    if save_hdr:
        range_errors = validate_analysis_date_range(analysis_from, analysis_to)
        if range_errors:
            for msg in range_errors:
                st.error(msg)
        else:
            try:
                appearance_text = resolve_appearance_text(
                    appearance_choice, custom_appearance, appearance_search
                )
            except ValueError as exc:
                st.error(str(exc))
                appearance_text = None
            if appearance_text is not None:
                hdr = existing or ProtocolHeader(sample_id=selected.id)
                upsert_protocol_header(
                    ProtocolHeader(
                        sample_id=selected.id,
                        protocol_no=hdr.protocol_no or getattr(selected, "protocol_no", ""),
                        issued_to=hdr.issued_to or selected.assigned_analyst_name,
                        issued_by=hdr.issued_by,
                        sample_received_on=received_on,
                        date_of_analysis=analysis_from,
                        date_of_analysis_from=analysis_from,
                        date_of_analysis_to=analysis_to,
                        appearance_text=appearance_text,
                        protocol_disclaimer_text=protocol_disclaimer,
                    ),
                    actor=actor,
                )
                st.success("Analysis date, appearance, and disclaimer saved.")

    # ----- Assigned tests -----
    cat = normalize_category(selected.category)
    is_micro = cat == CATEGORY_MICRO
    is_admin_like = not scoped
    role_keys = (
        water_analyst_test_keys(
            selected,
            getattr(actor, "id", None),
            is_admin_like=is_admin_like,
        )
        if cat == CATEGORY_WATER
        else None
    )
    water_micro_only = bool(
        cat == CATEGORY_WATER
        and role_keys
        and all(key in WATER_MICRO_TEST_KEYS for key in role_keys)
    )
    # Chemical water protocol preview and download never include the micro page.
    # The micro analyst still gets that page alone via water_micro_only.
    if cat == CATEGORY_WATER and not water_micro_only:
        include_water_micro = False
    elif cat == CATEGORY_WATER:
        include_water_micro = water_protocol_includes_micro(role_keys)
    else:
        include_water_micro = None
    assigned = assigned_test_keys_for_sample(selected, role_keys=role_keys)
    if role_keys is not None and not assigned:
        st.warning(
            "No tests are assigned to you on this water sample. "
            "Ask reception to assign you as chemical or micro analyst."
        )
        st.stop()

    results = list_results(selected.id)
    from services.test_methods import list_pending_tests, notify_analyst_pending

    notify_analyst_pending(selected.id, selected.sample_code)
    checklist_rows = analyst_test_checklist_rows(
        selected, results, role_keys=role_keys
    )
    for item in list_pending_tests(selected.id):
        if item.get("status") != "pending_customization":
            continue
        checklist_rows.append(
            {
                "Sr": len(checklist_rows) + 1,
                "Test": item.get("name") or "Registered test",
                "Method": item.get("method") or "—",
                "Status": "Waiting for admin",
                "Result": "—",
            }
        )
    saved_count = sum(1 for row in checklist_rows if row["Status"] == "Saved")
    skipped_count = sum(1 for row in checklist_rows if row["Status"] == "Skipped")
    total_count = len(checklist_rows)

    render_section_title(
        "4. Tests to conduct",
        "All tests assigned by Reception for this sample (one list per sample — with-logo "
        "and without-logo splits apply only when Reviewer generates the final report). "
        "Complete each pending test before generating the protocol document. "
        "Skip a test only when it is not required.",
    )
    st.caption(
        f"**{saved_count}** saved, **{skipped_count}** skipped, **{total_count}** total"
    )
    if checklist_rows:
        st.dataframe(
            pd.DataFrame(checklist_rows),
            use_container_width=True,
            hide_index=True,
        )
        pending_names = [row["Test"] for row in checklist_rows if row["Status"] == "Pending"]
        waiting_names = [
            row["Test"] for row in checklist_rows if row["Status"] == "Waiting for admin"
        ]
        if waiting_names:
            st.warning(
                "These tests are not customized yet, so they cannot be entered. "
                "Admin has been notified. The final report cannot be generated "
                "until they are customized and completed: "
                + ", ".join(waiting_names)
            )
        if pending_names:
            shown = ", ".join(pending_names[:8])
            if len(pending_names) > 8:
                shown += f", … (+{len(pending_names) - 8} more)"
            st.warning(
                f"{len(pending_names)} test(s) still pending: {shown}"
            )
    else:
        st.caption("No catalog tests assigned for this sample.")

    render_section_title(
        "5. Perform catalog test",
        (
            "Pick a microbiological test, choose Answer type (Value, Quantitative, or "
            "Qualitative), then Calculate & save."
            if is_micro
            else f"Pick a test, edit inputs if needed, then Calculate & save (overwrites within {SAMPLE_RETENTION_DAYS} days)."
        ),
    )

    labels = {}
    performable: list[str] = []
    for test_key in assigned:
        try:
            labels[test_key] = get_test(test_key).name
        except KeyError:
            continue
        performable.append(test_key)
    if not performable:
        st.info(
            "No catalog test can be entered yet. Named tests that are not "
            "customized stay on the list above until admin validates them."
        )
        choice = None
    else:
        choice = st.selectbox(
            "Select test",
            options=performable,
            format_func=lambda k: f"{labels[k]}  —  {get_test(k).method or 'Observation Table'}",
            key="analyst_test_choice",
        )

    if choice:
        prior = {r.test_key: r for r in results}
        prior_row = prior.get(choice)
        if prior_row is not None and result_is_skipped(prior_row):
            st.info(
                f"**{labels[choice]}** is skipped. This test is not required. "
                "Calculate & save to perform it instead."
            )
        else:
            if st.button(
                "Skip this test",
                key=f"analyst_skip_btn_{selected.id}_{choice}",
            ):
                st.session_state[f"analyst_skip_open_{selected.id}"] = choice
            if st.session_state.get(f"analyst_skip_open_{selected.id}") == choice:
                confirm_skip_test(selected.id, choice, labels[choice], actor)
        formula_options = list_formula_options(choice)
        selected_formula_id: int | None = None
        if len(formula_options) > 1:
            default_fid = prior_row.formula_id if prior_row and prior_row.formula_id else None
            opt_keys: list[str] = []
            opt_labels: dict[str, str] = {}
            for opt in formula_options:
                key = "__inbuilt__" if opt.formula_id is None else str(opt.formula_id)
                opt_keys.append(key)
                opt_labels[key] = opt.label
            default_key = (
                str(default_fid)
                if default_fid is not None and str(default_fid) in opt_keys
                else opt_keys[0]
            )
            picked_formula = st.selectbox(
                "Select formula version",
                options=opt_keys,
                index=opt_keys.index(default_key),
                format_func=lambda k: opt_labels[k],
                key=f"analyst_formula_{selected.id}_{choice}",
            )
            selected_formula_id = (
                None if picked_formula == "__inbuilt__" else int(picked_formula)
            )
        elif formula_options:
            selected_formula_id = formula_options[0].formula_id

        test = resolve_lab_test(choice, selected_formula_id)

        if cat == CATEGORY_WATER and choice in WATER_MICRO_TEST_KEYS:
            st.caption(
                "This sheet matches the water micro protocol page. "
                "Saving writes Total Coliform and E. coli."
            )

        if is_micro:
            from services.micro_report_catalog import spec_for_key

            micro_spec = spec_for_key(choice)
            st.caption(
                f"**Limits (fixed):** {micro_spec.limits} · "
                f"**Method:** {micro_spec.method}"
            )

        from services.input_store import inputs_for_calculation

        prior_inputs = (
            inputs_for_calculation(prior[choice].inputs)
            if choice in prior
            else {}
        )
        preview_key = (
            f"worksheet_preview_{selected.id}_{choice}_"
            f"{selected_formula_id if selected_formula_id is not None else 'inbuilt'}"
        )

        def _worksheet_needs_moisture() -> bool:
            if selected_formula_id is not None:
                frec = get_formula(selected_formula_id)
                if (
                    frec is not None
                    and frec.formula_kind == FORMULA_KIND_EXPRESSION
                    and frec.use_dry_basis
                ):
                    return True
            return is_dry_basis_test(choice)

        def _run_save(form_inputs: dict, *, save_mode: str = "replace") -> None:
            if choice == "appearance" and form_inputs.get("appearance_obs"):
                canon = get_or_create_appearance(
                    str(form_inputs["appearance_obs"])
                ).appearance_text
                form_inputs["appearance_obs"] = canon
                hdr = get_protocol_header(selected.id) or ProtocolHeader(sample_id=selected.id)
                hdr.appearance_text = canon
                upsert_protocol_header(hdr, actor=actor)
            row = save_test_result(
                selected.id,
                choice,
                form_inputs,
                actor=actor,
                formula_id=selected_formula_id,
                save_mode=save_mode,
            )
            st.success(f"Saved **{row.test_name}** = **{row.result_value}** {row.unit}")
            if selected.status == "pending":
                update_status(
                    selected.sample_code,
                    "in_progress",
                    selected.analyst_remarks,
                    actor=actor,
                )
            st.session_state.pop(preview_key, None)
            st.rerun()

        if is_micro:
            from services.catalog_specs import get_spec as get_catalog_spec

            cat_spec = get_catalog_spec(choice)
            fixed_unit = bool(cat_spec and not cat_spec.unit_editable)
            default_unit = ""
            if prior_row and (prior_row.unit or "").strip():
                default_unit = prior_row.unit.strip()
            elif cat_spec and cat_spec.default_unit:
                default_unit = cat_spec.default_unit
            default_value = prior_inputs.get("result_value") or (
                prior_row.result_value if prior_row else ""
            )
            default_method = ""
            if prior_row and (prior_row.method or "").strip():
                default_method = prior_row.method.strip()
            else:
                from services.test_methods import sample_method_snapshot

                reception_method = sample_method_snapshot(selected.id, choice)
                if reception_method:
                    default_method = reception_method
                elif cat_spec and cat_spec.method_of_analysis:
                    default_method = cat_spec.method_of_analysis
                else:
                    default_method = micro_spec.method

            _micro_answer_modes = ("value", "quantitative", "qualitative")
            _micro_answer_labels = {
                "value": "Value",
                "quantitative": "Quantitative",
                "qualitative": "Qualitative",
            }
            saved_answer_mode = str(prior_inputs.get("answer_mode") or "value").strip().lower()
            if saved_answer_mode not in _micro_answer_modes:
                saved_answer_mode = "value"
            answer_mode = st.selectbox(
                "Answer type",
                options=_micro_answer_modes,
                index=_micro_answer_modes.index(saved_answer_mode),
                format_func=lambda k: _micro_answer_labels[k],
                key=f"micro_answer_mode_{selected.id}_{choice}",
            )

            default_colony = str(prior_inputs.get("colony_count") or "")
            default_dilution = str(prior_inputs.get("dilution_factor") or "")
            default_qualitative = str(prior_inputs.get("qualitative_result") or "").strip()
            if not default_qualitative and prior_row:
                rv = (prior_row.result_value or "").strip()
                if rv in ("Present", "Absent"):
                    default_qualitative = rv

            with st.form("micro_result_form"):
                st.markdown(f"#### {test.name}")
                micro_inputs: dict = {}
                micro_inputs["answer_mode"] = answer_mode
                micro_inputs["method_override"] = st.text_input(
                    "Method of Analysis",
                    value=default_method,
                    key=f"micro_method_{choice}",
                )
                from services.test_parameters import sample_parameter_snapshot

                micro_inputs["parameter_override"] = st.text_input(
                    "Parameter",
                    value=sample_parameter_snapshot(selected.id, choice),
                    key=f"micro_parameter_{selected.id}_{choice}",
                    help=(
                        "Use the parameter reception set for this sample. "
                        "If you change it, reception is asked to regenerate the CTR."
                    ),
                )
                if answer_mode == "value":
                    micro_inputs["result_value"] = st.text_input(
                        "Result",
                        value=str(default_value or ""),
                        key=f"micro_val_{choice}",
                        help="Enter the final result as it should appear in the protocol.",
                    )
                    if fixed_unit:
                        unit_display = (cat_spec.default_unit if cat_spec else "") or "cfu/gm"
                        st.text_input(
                            "Unit",
                            value=unit_display,
                            disabled=True,
                            key=f"micro_unit_ro_{choice}",
                        )
                        micro_inputs["result_unit"] = unit_display
                    else:
                        micro_inputs["result_unit"] = st.text_input(
                            "Unit",
                            value=str(default_unit or ""),
                            key=f"micro_unit_{choice}",
                        )
                elif answer_mode == "quantitative":
                    st.info("**Formula:** Number of Colony X Dilution Factor")
                    micro_inputs["colony_count"] = st.text_input(
                        "Number of Colony",
                        value=default_colony,
                        key=f"micro_colony_{choice}",
                    )
                    micro_inputs["dilution_factor"] = st.text_input(
                        "Dilution Factor",
                        value=default_dilution,
                        key=f"micro_dilution_{choice}",
                    )
                    if fixed_unit:
                        unit_display = (cat_spec.default_unit if cat_spec else "") or "cfu/gm"
                        st.text_input(
                            "Unit",
                            value=unit_display,
                            disabled=True,
                            key=f"micro_unit_ro_{choice}",
                        )
                        micro_inputs["result_unit"] = unit_display
                    else:
                        micro_inputs["result_unit"] = st.text_input(
                            "Unit",
                            value=str(default_unit or ""),
                            key=f"micro_unit_{choice}",
                        )
                else:
                    qual_choices = ["Present", "Absent"]
                    qual_idx = (
                        qual_choices.index(default_qualitative)
                        if default_qualitative in qual_choices
                        else 0
                    )
                    micro_inputs["qualitative_result"] = st.selectbox(
                        "Result",
                        options=qual_choices,
                        index=qual_idx,
                        key=f"micro_qual_{choice}",
                    )
                save_micro = st.form_submit_button(
                    "Calculate & save result", type="primary", use_container_width=True
                )

            if save_micro:
                try:
                    _run_save(micro_inputs)
                except ValueError as exc:
                    show_missing_or_error(str(exc))
                except Exception as exc:  # noqa: BLE001
                    st.error(str(exc))
        elif cat == CATEGORY_WATER and choice in WATER_MICRO_TEST_KEYS:
            sheet_prior: dict = {}
            for micro_key in WATER_MICRO_TEST_KEYS:
                if micro_key in prior:
                    sheet_prior.update(inputs_for_calculation(prior[micro_key].inputs))

            def _sheet_date(raw, fallback: date) -> date:
                text = str(raw or "").strip()
                if text:
                    try:
                        return date.fromisoformat(text[:10])
                    except ValueError:
                        pass
                return fallback

            def _choice_index(raw, options: list[str]) -> int:
                text = str(raw or "").strip()
                return options.index(text) if text in options else 0

            pink_options = ["Observed", "Not Observed"]
            oxidase_options = ["Positive", "Negative"]
            blue_options = ["Observed", "Not observed"]
            result_options = ["Present", "Absent"]
            def _prior_volume(specific_key: str) -> str:
                specific = str(sheet_prior.get(specific_key) or "").strip()
                if specific:
                    return specific
                shared = str(sheet_prior.get("filter_volume_ml") or "").strip()
                return shared or "100"

            from services.test_parameters import sample_parameter_snapshot

            with st.form("water_micro_sheet_form"):
                st.markdown("#### Water micro observation")
                water_parameters: dict[str, str] = {}
                for micro_key in WATER_MICRO_TEST_KEYS:
                    water_parameters[micro_key] = st.text_input(
                        f"Parameter — {get_test(micro_key).name}",
                        value=sample_parameter_snapshot(selected.id, micro_key),
                        key=f"wm_parameter_{selected.id}_{micro_key}",
                        help=(
                            "Use the parameter reception set for this sample. "
                            "If you change it, reception is asked to regenerate the CTR."
                        ),
                    )
                coliform_volume = st.text_input(
                    "Coliform — sample filtered (ml)",
                    value=_prior_volume("coliform_volume_ml"),
                    key=f"wm_coliform_volume_{selected.id}",
                )
                ecoli_volume = st.text_input(
                    "E. coli — sample filtered (ml)",
                    value=_prior_volume("ecoli_volume_ml"),
                    key=f"wm_ecoli_volume_{selected.id}",
                )
                incubation_from = st.date_input(
                    "Incubation from date",
                    value=_sheet_date(sheet_prior.get("incubation_from"), _default_analysis_from),
                    key=f"wm_from_{selected.id}",
                )
                incubation_to = st.date_input(
                    "Incubation to date",
                    value=_sheet_date(sheet_prior.get("incubation_to"), _default_analysis_to),
                    key=f"wm_to_{selected.id}",
                )
                pink_colonies = st.selectbox(
                    "Pink to red colonies",
                    pink_options,
                    index=_choice_index(sheet_prior.get("pink_colonies"), pink_options),
                    key=f"wm_pink_{selected.id}",
                )
                oxidase = st.selectbox(
                    "Oxidase test",
                    oxidase_options,
                    index=_choice_index(sheet_prior.get("oxidase"), oxidase_options),
                    key=f"wm_oxidase_{selected.id}",
                )
                blue_colonies = st.selectbox(
                    "Dark blue to violet colonies",
                    blue_options,
                    index=_choice_index(sheet_prior.get("blue_colonies"), blue_options),
                    key=f"wm_blue_{selected.id}",
                )
                coliform_result = st.selectbox(
                    "Coliform",
                    result_options,
                    index=_choice_index(sheet_prior.get("coliform_result"), result_options),
                    key=f"wm_coliform_{selected.id}",
                )
                ecoli_result = st.selectbox(
                    "E. coli",
                    result_options,
                    index=_choice_index(sheet_prior.get("ecoli_result"), result_options),
                    key=f"wm_ecoli_{selected.id}",
                )
                save_sheet = st.form_submit_button(
                    "Calculate & save result",
                    type="primary",
                    use_container_width=True,
                )
            if save_sheet:
                shared = {
                    "coliform_volume_ml": str(coliform_volume or "").strip(),
                    "ecoli_volume_ml": str(ecoli_volume or "").strip(),
                    "incubation_from": incubation_from.isoformat(),
                    "incubation_to": incubation_to.isoformat(),
                    "pink_colonies": pink_colonies,
                    "oxidase": oxidase,
                    "blue_colonies": blue_colonies,
                    "coliform_result": coliform_result,
                    "ecoli_result": ecoli_result,
                }
                try:
                    saved_bits = []
                    for micro_key in WATER_MICRO_TEST_KEYS:
                        payload = dict(shared)
                        payload["parameter_override"] = str(
                            water_parameters.get(micro_key) or ""
                        )
                        row = save_test_result(
                            selected.id,
                            micro_key,
                            payload,
                            actor=actor,
                        )
                        saved_bits.append(f"**{row.test_name}** = **{row.result_value}**")
                    st.success("Saved " + " and ".join(saved_bits))
                    if selected.status == "pending":
                        update_status(
                            selected.sample_code,
                            "in_progress",
                            selected.analyst_remarks,
                            actor=actor,
                        )
                    st.rerun()
                except ValueError as exc:
                    show_missing_or_error(str(exc))
                except Exception as exc:  # noqa: BLE001
                    st.error(str(exc))
        else:
            if selected_formula_id is not None:
                formula_text = test.formula_display or ""
            elif choice == "protein":
                formula_text = nutrition_formula_display(choice, prior_inputs) or (
                    test.formula_display or ""
                )
            else:
                formula_text = test.formula_display or nutrition_formula_display(
                    choice, prior_inputs
                ) or ""
            formula_lines = [p.strip() for p in formula_text.split(";") if p.strip()]
            if len(formula_lines) > 1:
                for line in formula_lines:
                    st.info(f"**Formula:** {line}")
            else:
                st.info(f"**Formula:** {formula_text}")

            saved_ctx = get_result_context(selected.id)
            moisture_key = moisture_ctx_key_for(choice) if is_dry_basis_test(choice) else None
            if _worksheet_needs_moisture() and moisture_key is None:
                moisture_key = "moisture"
            saved_moisture = saved_ctx.get(moisture_key) if moisture_key else None

            if _worksheet_needs_moisture():
                if saved_moisture is None and not str(prior_inputs.get("moisture_pct") or "").strip():
                    st.warning(
                        "**Moisture must be calculated and saved first.** "
                        "This test uses the Moisture % for dry-basis conversion. "
                        "Save the **Moisture** test, then return here."
                    )
                elif saved_moisture is not None:
                    st.caption(
                        f"Moisture from saved test: **{saved_moisture}%** (editable below if needed)"
                    )

            inputs: dict = {}
            ws_appearance_choice = ""
            ws_appearance_custom = ""
            ws_appearance_search = ""
            _formula_version_key = (
                str(selected_formula_id)
                if selected_formula_id is not None
                else "inbuilt"
            )

            def _worksheet_input_key(field_key: str) -> str:
                return f"in_{choice}_{field_key}_{_formula_version_key}"

            default_method = ""
            if prior_row and (prior_row.method or "").strip():
                default_method = prior_row.method.strip()
            else:
                from services.test_methods import sample_method_snapshot

                reception_method = sample_method_snapshot(selected.id, choice)
                if reception_method:
                    default_method = reception_method
                elif (test.method or "").strip():
                    default_method = test.method.strip()
                else:
                    try:
                        from services.catalog_specs import get_spec

                        cat_spec = get_spec(choice)
                        if cat_spec and cat_spec.method_of_analysis:
                            default_method = cat_spec.method_of_analysis.strip()
                    except Exception:  # noqa: BLE001
                        pass

            with st.form("worksheet_form"):
                st.markdown(f"#### Worksheet — {test.name}")
                protein_titrant = (
                    str(prior_inputs.get("titrant") or PROTEIN_TITRANT_NAOH)
                    if choice == "protein"
                    else ""
                )
                draft_inputs = dict(prior_inputs)
                for field in test.inputs:
                    session_key = _worksheet_input_key(field.key)
                    if session_key in st.session_state:
                        draft_inputs[field.key] = st.session_state[session_key]
                draft_inputs = apply_composite_defaults(choice, draft_inputs)
                total_sugar_inputs: dict = {}
                if choice == "added_sugar":
                    from services.protocol_store import saved_test_inputs
                    from services.worksheet_inputs import borrow_added_sugar_inputs

                    total_sugar_inputs = saved_test_inputs(selected.id, "total_sugar")
                    draft_inputs = borrow_added_sugar_inputs(
                        draft_inputs, total_sugar_inputs
                    )
                inputs["method_override"] = st.text_input(
                    "Method of Analysis",
                    value=default_method,
                    key=f"method_{choice}_{selected.id}_{_formula_version_key}",
                )
                from services.test_parameters import sample_parameter_snapshot

                inputs["parameter_override"] = st.text_input(
                    "Parameter",
                    value=sample_parameter_snapshot(selected.id, choice),
                    key=f"parameter_{choice}_{selected.id}_{_formula_version_key}",
                    help=(
                        "Use the parameter reception set for this sample. "
                        "If you change it, reception is asked to regenerate the CTR."
                    ),
                )
                if choice == "appearance":
                    ws_stored = (
                        str(draft_inputs.get("appearance_obs") or "").strip()
                        or _stored_appearance
                    )
                    (
                        ws_appearance_choice,
                        ws_appearance_custom,
                        ws_appearance_search,
                    ) = render_appearance_picker(
                        f"ws_{selected.id}",
                        ws_stored,
                    )
                for field in test.inputs:
                    if choice == "appearance" and field.key == "appearance_obs":
                        continue
                    if field.key == "moisture_pct":
                        continue
                    if choice == "protein" and field.key in ("n_naoh", "n_hcl"):
                        active_key = protein_normality_key(protein_titrant_from({"titrant": protein_titrant}))
                        if field.key != active_key:
                            continue
                    source = (getattr(field, "source_test_key", "") or "").strip()
                    if source:
                        saved_val = saved_ctx.get(source)
                        session_key = _worksheet_input_key(field.key)
                        current = st.session_state.get(session_key, draft_inputs.get(field.key, ""))
                        if saved_val is not None and not str(current or "").strip():
                            st.session_state[session_key] = str(saved_val)
                            draft_inputs[field.key] = str(saved_val)
                        if saved_val is not None:
                            st.caption(f"From saved test: **{saved_val}** (editable)")
                        elif not str(current or "").strip():
                            st.warning(
                                f"**{field.label}** must be calculated and saved first, "
                                "or enter the value below."
                            )
                    elif (
                        choice == "added_sugar"
                        and field.key in ("sample_wt", "sugar_conc")
                    ):
                        borrowed = total_sugar_inputs.get(field.key)
                        session_key = _worksheet_input_key(field.key)
                        current = st.session_state.get(
                            session_key, draft_inputs.get(field.key, "")
                        )
                        if (
                            borrowed is not None
                            and str(borrowed).strip()
                            and not str(current or "").strip()
                        ):
                            st.session_state[session_key] = str(borrowed)
                            draft_inputs[field.key] = str(borrowed)
                        if borrowed is not None and str(borrowed).strip():
                            st.caption(
                                f"From saved Total Sugar: **{borrowed}** (editable)"
                            )
                    default = draft_inputs.get(field.key, "")
                    opt = "" if field.required else " (optional)"
                    label = f"{field.label}{opt}" + (f" ({field.unit})" if field.unit else "")
                    if field.field_type == "choice":
                        idx = 0
                        if default in field.choices:
                            idx = field.choices.index(str(default))
                        inputs[field.key] = st.selectbox(
                            label,
                            field.choices,
                            index=idx,
                            key=_worksheet_input_key(field.key),
                        )
                        if choice == "protein" and field.key == "titrant":
                            protein_titrant = str(inputs[field.key])
                    elif field.field_type == "text":
                        inputs[field.key] = st.text_area(
                            label,
                            value=str(default or ""),
                            key=_worksheet_input_key(field.key),
                        )
                    else:
                        inputs[field.key] = st.text_input(
                            label,
                            value=str(default or ""),
                            key=_worksheet_input_key(field.key),
                            help=(
                                "A number, or a limit such as <1, >1, <=1, >=1."
                                if getattr(test, "accepts_comparison", False)
                                else None
                            ),
                        )

                if _worksheet_needs_moisture():
                    default_moisture = prior_inputs.get("moisture_pct") or (
                        str(saved_moisture) if saved_moisture is not None else ""
                    )
                    inputs["moisture_pct"] = st.text_input(
                        "Moisture % (auto-filled from saved Moisture — editable)",
                        value=str(default_moisture or ""),
                        key=_worksheet_input_key("moisture_pct"),
                        help="Fetched from the saved Moisture test. Edit only if an override is required.",
                    )

                btn_col1, btn_col2, btn_col3 = st.columns(3)
                with btn_col1:
                    recalc_test = st.form_submit_button(
                        "Recalculate", use_container_width=True
                    )
                with btn_col2:
                    save_test = st.form_submit_button(
                        "Calculate & save result", type="primary", use_container_width=True
                    )
                with btn_col3:
                    save_second = st.form_submit_button(
                        "Save as second reading",
                        use_container_width=True,
                        help="Keeps the first protocol column and adds a second reading column.",
                    )

            def _apply_worksheet_appearance() -> bool:
                if choice != "appearance":
                    return True
                try:
                    inputs["appearance_obs"] = resolve_appearance_text(
                        ws_appearance_choice,
                        ws_appearance_custom,
                        ws_appearance_search,
                    )
                except ValueError as exc:
                    show_missing_or_error(str(exc))
                    return False
                return True

            def _run_preview(form_inputs: dict) -> None:
                preview = preview_test_calculation(
                    selected.id,
                    choice,
                    form_inputs,
                    formula_id=selected_formula_id,
                )
                if preview.error:
                    show_missing_or_error(preview.error)
                else:
                    st.session_state[preview_key] = preview

            if recalc_test:
                try:
                    if _apply_worksheet_appearance():
                        _run_preview(inputs)
                except ValueError as exc:
                    show_missing_or_error(str(exc))
                except Exception as exc:  # noqa: BLE001
                    st.error(str(exc))

            if save_test or save_second:
                try:
                    mode = "recalc" if save_second else "replace"
                    if not _apply_worksheet_appearance():
                        pass
                    elif _worksheet_needs_moisture():
                        m_val = str(inputs.get("moisture_pct") or "").strip()
                        if not m_val and saved_moisture is None:
                            show_missing_or_error(
                                "MOISTURE_REQUIRED:Save the Moisture test before calculating this dry-basis test."
                            )
                        else:
                            _run_save(inputs, save_mode=mode)
                    else:
                        _run_save(inputs, save_mode=mode)
                except ValueError as exc:
                    show_missing_or_error(str(exc))
                except Exception as exc:  # noqa: BLE001
                    st.error(str(exc))

            preview = st.session_state.get(preview_key)
            if preview and not preview.error:
                st.markdown("##### Calculation preview")
                for step in preview.steps:
                    st.write(f"**{step.label}:** {step.value}")

    # ----- Page-1 summary -----
    render_section_title(
        "6. Page-1 result summary",
        f"Saved results from DB — reopen this sample anytime within {SAMPLE_RETENTION_DAYS} days to edit.",
    )
    summary_results = results_for_analyst_role(results, role_keys)
    if not summary_results:
        st.caption("No test results saved yet.")
    else:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Name of Test": r.test_name,
                        "Method of Analysis": r.method,
                        "Result": r.result_value,
                        "Unit": r.unit,
                    }
                    for r in summary_results
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )

    # ----- Generate protocol (Food / Water / Micro) -----
    render_section_title(
        "7. Generate protocol document",
        "Micro uses reference/Micro Protocol_template.docx (fill-in-place); "
        "Food and Water use their category templates.",
    )
    header = get_protocol_header(selected.id)
    from services.protocol_docx import test_unsaved_display_name
    from services.micro_protocol_docx import suggest_micro_protocol_filename

    saved_keys = {
        r.test_key for r in results if result_is_complete_for_protocol(r)
    }
    keys_to_check = role_keys if role_keys is not None else assigned
    missing_saves = [
        test_unsaved_display_name(k)
        for k in keys_to_check
        if k in TEST_CATALOG and k not in saved_keys
    ]
    if missing_saves:
        st.warning(
            "These selected tests have no saved result yet — their worksheet "
            "Readings will be blank until you Calculate & save: "
            + ", ".join(missing_saves)
        )
    PROTO_PREVIEW_FP = f"proto_preview_fp_{selected.id}"

    def _protocol_fingerprint() -> str:
        from ui.report_preview import fingerprint_payload

        return fingerprint_payload(
            {
                "sample": selected.sample_code,
                "protocol_no": (header.protocol_no if header else "") or "",
                "results": [
                    (r.test_key, r.result_value, r.inputs)
                    for r in results
                ],
            }
        )

    prev_col, gen_col = st.columns(2)
    with prev_col:
        preview_proto = st.button("Preview protocol", use_container_width=True)
    with gen_col:
        generate_proto = st.button(
            "Generate protocol document",
            type="primary",
            use_container_width=True,
        )

    preview_drawn = False
    if preview_proto:
        if missing_saves:
            st.error(
                "Cannot preview protocol until every selected test is calculated and saved: "
                + ", ".join(missing_saves)
            )
        elif header is None or not (header.protocol_no or "").strip():
            st.warning(
                "Protocol number is missing. Ask reception to enter it before generating."
            )
        else:
            try:
                gen_by = actor_display_name(actor)
                gen_at = format_stamp_datetime(now_lab())
                docx_bytes, pdf_bytes, docx_name, pdf_name, pdf_error = (
                    generate_protocol_documents(
                        selected,
                        header,
                        results,
                        generated_by=gen_by,
                        generated_at=gen_at,
                        include_water_micro=include_water_micro,
                        water_micro_only=water_micro_only,
                    )
                )
                from ui.report_preview import render_document_preview

                render_document_preview(
                    pdf_bytes=pdf_bytes,
                    pdf_name=pdf_name or "protocol-preview.pdf",
                    docx_bytes=docx_bytes,
                    docx_name=docx_name or "protocol-preview.docx",
                    session_fp_key=PROTO_PREVIEW_FP,
                    current_fingerprint=_protocol_fingerprint(),
                )
                preview_drawn = True
                if pdf_error:
                    st.warning(format_word_conversion_error(pdf_error))
            except Exception as exc:  # noqa: BLE001
                st.error(str(exc))
    if not preview_drawn:
        from ui.report_preview import render_stored_document_preview

        render_stored_document_preview(PROTO_PREVIEW_FP)

    if generate_proto:
        from ui.report_preview import require_matching_preview

        if not require_matching_preview(PROTO_PREVIEW_FP, _protocol_fingerprint()):
            pass
        elif missing_saves:
            st.error(
                "Cannot generate protocol until every selected test is calculated and saved: "
                + ", ".join(missing_saves)
            )
        elif header is None or not (header.protocol_no or "").strip():
            st.warning(
                "Protocol number is missing. Ask reception to enter it before generating."
            )
        else:
            try:
                gen_by = actor_display_name(actor)
                gen_at = format_stamp_datetime(now_lab())
                docx_bytes, pdf_bytes, docx_name, pdf_name, pdf_error = generate_protocol_documents(
                    selected,
                    header,
                    results,
                    generated_by=gen_by,
                    generated_at=gen_at,
                    include_water_micro=include_water_micro,
                    water_micro_only=water_micro_only,
                )
                proto_key = (selected.sample_code or "").strip() or str(selected.id)
                st.session_state[f"proto_docx_bytes_{proto_key}"] = docx_bytes
                st.session_state[f"proto_docx_name_{proto_key}"] = docx_name
                st.session_state[f"proto_pdf_bytes_{proto_key}"] = pdf_bytes
                st.session_state[f"proto_pdf_name_{proto_key}"] = pdf_name
                st.session_state[f"proto_pdf_error_{proto_key}"] = pdf_error
                st.session_state["proto_active_code"] = proto_key
                log_from_user(
                    actor,
                    "report.protocol",
                    "request_samples",
                    selected.sample_code,
                )
                if pdf_bytes:
                    st.success("Protocol generated. Download Word and/or PDF below.")
                else:
                    st.warning(
                        "Word protocol generated. PDF conversion failed — "
                        "see message below. You can still download the Word file."
                    )
            except Exception as exc:  # noqa: BLE001
                st.error(str(exc))

    proto_key = (selected.sample_code or "").strip() or str(selected.id)
    if st.session_state.get(f"proto_docx_bytes_{proto_key}"):
        default_name = (
            suggest_micro_protocol_filename(selected)
            if is_micro
            else suggest_protocol_filename(selected)
        )
        dl1, dl2 = st.columns(2)
        with dl1:
            st.download_button(
                "Download Word protocol (.docx)",
                data=st.session_state[f"proto_docx_bytes_{proto_key}"],
                file_name=st.session_state.get(
                    f"proto_docx_name_{proto_key}", default_name
                ),
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                use_container_width=True,
            )
        with dl2:
            if st.session_state.get(f"proto_pdf_bytes_{proto_key}"):
                st.download_button(
                    "Download PDF protocol",
                    data=st.session_state[f"proto_pdf_bytes_{proto_key}"],
                    file_name=st.session_state.get(
                        f"proto_pdf_name_{proto_key}", "protocol.pdf"
                    ),
                    mime="application/pdf",
                    use_container_width=True,
                )
            else:
                pdf_error = st.session_state.get(f"proto_pdf_error_{proto_key}")
                if pdf_error:
                    st.warning(f"PDF not available: {pdf_error}")
                else:
                    st.caption(
                        "PDF not available. Install Microsoft Word or LibreOffice "
                        "on the PC running this app, then generate again."
                    )

    if not water_micro_only:
        from ui.protocol_reference_panel import render_reference_protocol_panel

        render_reference_protocol_panel(
            sample=selected,
            header=header,
            results=results,
            actor=actor,
        )

    # ----- Status -----
    st.divider()
    render_section_title("8. Sample status")
    with st.form("status_form"):
        # Analyst may set pending / in_progress / completed (not reported)
        analyst_statuses = [s for s in ALLOWED_STATUSES if s != "reported"]
        current = selected.status if selected.status in analyst_statuses else "pending"
        new_status = st.selectbox(
            "Status",
            analyst_statuses,
            index=analyst_statuses.index(current),
        )
        remarks = st.text_area("Analyst remarks", value=selected.analyst_remarks or "")
        if st.form_submit_button("Update status"):
            update_status(selected.sample_code, new_status, remarks, actor=actor)
            st.success("Status updated.")
            st.rerun()


main()
