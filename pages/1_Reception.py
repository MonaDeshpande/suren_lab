"""
pages/1_Reception.py
--------------------
Reception workspace: sample packages, customer master, new intake, and edits.

Saves permanent customer + request, creates one DB row per sample with an
auto-derived sample_code and tests_to_perform, then offers PDF/DOCX download.
Edits to existing customers or requests require a written reason and create a version.
"""

from __future__ import annotations

import streamlit as st
from dotenv import load_dotenv

load_dotenv()

from db.connection import test_connection  # noqa: E402
from services.audit import (  # noqa: E402
    document_actor_display_name,
    format_stamp_datetime,
    now_lab,
)
from services.branding import ORGANIZATION_NAME  # noqa: E402
from services.auth import get_session_user  # noqa: E402
from services.requests import (  # noqa: E402
    get_test_request,
    list_recent_test_requests,
    search_test_requests,
    update_test_request,
    validate_request,
    validation_warnings,
)
from services.samples import delete_expired_samples  # noqa: E402
from ui.auth import require_page_access  # noqa: E402
from ui.components import (  # noqa: E402
    RECEPTION_TAB_CUSTOMERS,
    RECEPTION_TAB_EDIT,
    RECEPTION_TAB_NEW,
    RECEPTION_TAB_PARAMETERS,
    RECEPTION_TAB_REGISTRATION,
    RECEPTION_TABS,
    apply_request_prefill,
    collect_form,
    inject_styles,
    apply_reception_workspace_selection,
    render_db_status,
    render_hero,
    render_section_title,
    require_edit_reason,
)
from ui.customer_master_panel import render_customer_master_panel  # noqa: E402
from ui.new_sample_registration_panel import render_new_sample_registration_panel  # noqa: E402
from ui.reception_save import render_ctr_downloads  # noqa: E402
from ui.parameters_panel import render_parameters_panel  # noqa: E402
from ui.reception_parameter_notices import render_reception_parameter_notices  # noqa: E402
from ui.test_packages_panel import render_test_packages_panel  # noqa: E402

st.set_page_config(
    page_title=f"{ORGANIZATION_NAME} — Reception",
    page_icon="📋",
    layout="wide",
    initial_sidebar_state="expanded",
)


def _edit_request_option_label(result) -> str:
    return (
        f"#{result.request_id}  |  {result.lab_code or '—'}  |  {result.customer_name}  "
        f"({result.sample_count} samples: {result.sample_codes or '—'})"
    )


def _on_edit_request_select() -> None:
    results = st.session_state.get("edit_request_results", [])
    if not results:
        return
    choice = st.session_state.get("edit_request_select")
    options = [_edit_request_option_label(r) for r in results]
    try:
        idx = options.index(choice)
    except ValueError:
        return
    request_data = get_test_request(results[idx].request_id)
    if request_data is not None:
        apply_request_prefill(request_data)


def _load_edit_request_results(search_q: str) -> None:
    query = (search_q or "").strip()
    try:
        if query:
            st.session_state["edit_request_results"] = search_test_requests(query)
            st.session_state["edit_request_list_mode"] = "search"
        else:
            st.session_state["edit_request_results"] = list_recent_test_requests()
            st.session_state["edit_request_list_mode"] = "recent"
    except Exception as exc:  # noqa: BLE001
        st.warning(f"Search failed: {exc}")
        st.session_state["edit_request_results"] = []
        st.session_state["edit_request_list_mode"] = "search" if query else "recent"


def _edit_request_flow(actor) -> None:
    render_section_title(
        "Find existing request",
        "Requests entered in the last 10 days are listed below. "
        "Search by lab code, sample code, or customer name to open an older request.",
    )
    c1, c2 = st.columns([3, 1])
    with c1:
        search_q = st.text_input(
            "Search",
            key="edit_request_search_q",
            placeholder="Lab code, sample code, or customer name",
        )
    with c2:
        st.write("")
        st.write("")
        do_search = st.button("Search requests", use_container_width=True)

    if do_search or "edit_request_results" not in st.session_state:
        _load_edit_request_results(search_q)

    results = st.session_state.get("edit_request_results", [])
    list_mode = st.session_state.get("edit_request_list_mode", "recent")
    if not results:
        if list_mode == "search":
            st.info("No matching requests. Try another search term.")
        else:
            st.info("No requests entered in the last 10 days.")
        return
    if list_mode == "recent":
        st.caption(
            "Open a request to add or remove samples. "
            "The lab code stays the same, and each sample is numbered "
            "SLS/26/880/01, /02, and so on."
        )

    options = [_edit_request_option_label(r) for r in results]
    choice = st.selectbox(
        "Select request to edit",
        options,
        key="edit_request_select",
        on_change=_on_edit_request_select,
    )
    idx = options.index(choice)
    request_id = results[idx].request_id

    request_data = get_test_request(request_id)
    if request_data is None:
        st.error("Could not load the selected request.")
        return

    non_pending = [s for s in request_data.samples if s.status != "pending"]
    if non_pending:
        st.warning(
            "Some samples have analyst activity — sample codes cannot be changed "
            "and those rows cannot be removed. Locked: "
            + ", ".join(f"{s.sample_code} ({s.status})" for s in non_pending)
        )

    st.divider()
    result = collect_form(
        request_data.customer,
        request_prefill=request_data,
        edit_mode=True,
        submit_label="Save changes & regenerate form",
        actor=actor,
    )
    from ui.reception_save import render_ctr_form_previews

    if result is None:
        render_ctr_form_previews()
        return

    data, edit_reason, action = result
    if action == "preview":
        from ui.reception_save import render_ctr_preview_only

        render_ctr_preview_only(data, actor)
        return
    render_ctr_form_previews()
    if not require_edit_reason(edit_reason):
        return

    errors = validate_request(data)
    if errors:
        st.error("Please fix the following before saving:")
        for e in errors:
            st.write(f"• {e}")
        return

    for w in validation_warnings(data):
        st.warning(w)

    from ui.reception_save import CTR_PREVIEW_FP_KEY, _ctr_fingerprint
    from ui.report_preview import require_matching_preview

    if not require_matching_preview(CTR_PREVIEW_FP_KEY, _ctr_fingerprint(data)):
        return

    gen_by = document_actor_display_name(actor)
    gen_at = format_stamp_datetime(now_lab())

    try:
        with st.spinner("Saving version & updated request…"):
            saved = update_test_request(data, edit_reason, actor=actor)
    except Exception as exc:  # noqa: BLE001
        st.error(f"Update failed: {exc}")
        return

    st.session_state.pop("_prefill_request_key", None)
    render_ctr_downloads(saved, actor, gen_by, gen_at)


def main() -> None:
    require_page_access("reception")
    actor = get_session_user()

    inject_styles()
    render_hero(
        title="Reception — Sample & customer intake",
        subtitle=(
            "Register test packages, maintain customers, receive new samples, "
            "or edit existing requests. Changes to existing data require a "
            "written reason and are versioned."
        ),
        badge="Reception desk",
    )

    ok, msg = test_connection()
    render_db_status(ok, msg)
    st.write("")
    if not ok:
        st.error("Database not connected. Start Docker Postgres, then refresh.")
        st.stop()

    render_reception_parameter_notices()

    if not st.session_state.get("_reception_purged"):
        try:
            delete_expired_samples(actor=actor)
        except Exception:  # noqa: BLE001
            pass
        st.session_state["_reception_purged"] = True

    if "reception_workspace" not in st.session_state:
        st.session_state["reception_workspace"] = RECEPTION_TAB_NEW

    st.markdown(
        """
        <style>
        #sls-reception-nav { display: none; }
        [data-testid="stElementContainer"]:has(#sls-reception-nav) + [data-testid="stElementContainer"] [data-testid="stRadio"] [role="radiogroup"],
        .element-container:has(#sls-reception-nav) + .element-container [data-testid="stRadio"] [role="radiogroup"] {
          background: #ffffff;
          border: 1px solid #d5e4e9;
          border-radius: 12px;
          padding: 0.3rem;
          gap: 0.25rem;
          width: fit-content;
          max-width: 100%;
          flex-wrap: wrap;
        }
        [data-testid="stElementContainer"]:has(#sls-reception-nav) + [data-testid="stElementContainer"] [data-testid="stRadio"] label[data-baseweb="radio"],
        .element-container:has(#sls-reception-nav) + .element-container [data-testid="stRadio"] label[data-baseweb="radio"] {
          border-radius: 8px;
          padding: 0.28rem 0.8rem;
          margin: 0;
        }
        [data-testid="stElementContainer"]:has(#sls-reception-nav) + [data-testid="stElementContainer"] [data-testid="stRadio"] label[data-baseweb="radio"] > div > span,
        .element-container:has(#sls-reception-nav) + .element-container [data-testid="stRadio"] label[data-baseweb="radio"] > div > span {
          display: none !important;
        }
        [data-testid="stElementContainer"]:has(#sls-reception-nav) + [data-testid="stElementContainer"] [data-testid="stRadio"] label[data-baseweb="radio"]:has(input:checked),
        .element-container:has(#sls-reception-nav) + .element-container [data-testid="stRadio"] label[data-baseweb="radio"]:has(input:checked) {
          background: #0b3d4a;
        }
        [data-testid="stElementContainer"]:has(#sls-reception-nav) + [data-testid="stElementContainer"] [data-testid="stRadio"] label[data-baseweb="radio"]:has(input:checked) p,
        [data-testid="stElementContainer"]:has(#sls-reception-nav) + [data-testid="stElementContainer"] [data-testid="stRadio"] label[data-baseweb="radio"]:has(input:checked) div,
        .element-container:has(#sls-reception-nav) + .element-container [data-testid="stRadio"] label[data-baseweb="radio"]:has(input:checked) p,
        .element-container:has(#sls-reception-nav) + .element-container [data-testid="stRadio"] label[data-baseweb="radio"]:has(input:checked) div {
          color: #f5fbfc !important;
        }
        </style>
        <div id="sls-reception-nav"></div>
        """,
        unsafe_allow_html=True,
    )
    st.radio(
        "Reception workspace",
        options=list(RECEPTION_TABS),
        horizontal=True,
        key="reception_workspace",
        label_visibility="collapsed",
    )
    apply_reception_workspace_selection(st.session_state["reception_workspace"])

    workspace = st.session_state["reception_workspace"]
    if workspace == RECEPTION_TAB_REGISTRATION:
        render_test_packages_panel(actor)
    elif workspace == RECEPTION_TAB_PARAMETERS:
        render_parameters_panel()
    elif workspace == RECEPTION_TAB_CUSTOMERS:
        render_customer_master_panel(actor)
    elif workspace == RECEPTION_TAB_NEW:
        render_new_sample_registration_panel(actor)
    elif workspace == RECEPTION_TAB_EDIT:
        _edit_request_flow(actor)


main()
