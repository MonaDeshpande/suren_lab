"""
ui/reception_save.py
--------------------
Shared save + CTR download helpers for Reception intake tabs.
"""

from __future__ import annotations

import streamlit as st

from services.audit import (
    document_actor_display_name,
    format_stamp_datetime,
    log_from_user,
    now_lab,
)
from services.customers import customer_data_changed, get_customer_by_gst, get_customer_by_id, gst_ready_for_lookup
from services.ctr_pdf import generate_ctr_documents
from services.docx_to_pdf import format_word_conversion_error
from services.review_request_docx import generate_review_request_documents
from services.protocols.test_catalog import CATEGORY_FOOD, CATEGORY_WATER, normalize_category
from services.requests import (
    RequestSummary,
    TestRequestData,
    get_test_request,
    save_test_request,
    validate_request,
    validation_warnings,
)
from ui.components import RECEPTION_TAB_EDIT, apply_request_prefill
from ui.report_preview import (
    fingerprint_payload,
    render_document_preview,
    render_stored_document_preview,
    require_matching_preview,
)
from services.samples import REPORT_FORMAT_WITH_LOGO, report_format_label
from services.test_packages import describe_sample_package, get_package, package_status_label
from ui.components import require_edit_reason, render_section_title


CTR_PREVIEW_FP_KEY = "ctr_preview_fingerprint"
REVIEW_PREVIEW_FP_KEY = "review_request_preview_fingerprint"


def _ctr_fingerprint(data: TestRequestData) -> str:
    samples = [
        {
            "sr": s.sr_no,
            "name": s.sample_name,
            "code": s.sample_code,
            "tests": s.test_keys,
        }
        for s in data.samples
        if not s.is_empty()
    ]
    return fingerprint_payload(
        {
            "lab_code": data.lab_code,
            "customer": data.customer.customer_name,
            "request_date": str(data.request_date or ""),
            "samples": samples,
        }
    )


def _review_download_buttons(
    *,
    docx_bytes: bytes | None,
    docx_name: str,
    pdf_bytes: bytes | None,
    pdf_name: str,
    pdf_error: str | None,
    key_prefix: str,
) -> None:
    word_col, pdf_col = st.columns(2)
    with word_col:
        if docx_bytes:
            st.download_button(
                "Download Review of Request (Word)",
                data=docx_bytes,
                file_name=docx_name or "ReviewOfRequest.docx",
                mime=(
                    "application/vnd.openxmlformats-officedocument."
                    "wordprocessingml.document"
                ),
                key=f"{key_prefix}_docx",
                use_container_width=True,
            )
    with pdf_col:
        if pdf_bytes:
            st.download_button(
                "Download Review of Request (PDF)",
                data=pdf_bytes,
                file_name=pdf_name or "ReviewOfRequest.pdf",
                mime="application/pdf",
                key=f"{key_prefix}_pdf",
                use_container_width=True,
                type="primary",
            )
        elif pdf_error:
            st.warning(f"PDF not available: {format_word_conversion_error(pdf_error)}")


def _store_review_preview(
    docx_bytes: bytes | None,
    pdf_bytes: bytes | None,
    docx_name: str,
    pdf_name: str,
    pdf_error: str | None,
) -> None:
    st.session_state[f"{REVIEW_PREVIEW_FP_KEY}_docx"] = docx_bytes
    st.session_state[f"{REVIEW_PREVIEW_FP_KEY}_pdf"] = pdf_bytes
    st.session_state[f"{REVIEW_PREVIEW_FP_KEY}_docx_name"] = docx_name
    st.session_state[f"{REVIEW_PREVIEW_FP_KEY}_pdf_name"] = pdf_name
    st.session_state[f"{REVIEW_PREVIEW_FP_KEY}_pdf_error"] = pdf_error


def render_stored_review_request_preview() -> None:
    """Redraw the last Review of Request preview after a rerun."""
    docx_bytes = st.session_state.get(f"{REVIEW_PREVIEW_FP_KEY}_docx")
    pdf_bytes = st.session_state.get(f"{REVIEW_PREVIEW_FP_KEY}_pdf")
    if not docx_bytes and not pdf_bytes:
        return
    st.markdown("**Plan B: Review of Request**")
    _review_download_buttons(
        docx_bytes=docx_bytes,
        docx_name=st.session_state.get(f"{REVIEW_PREVIEW_FP_KEY}_docx_name") or "",
        pdf_bytes=pdf_bytes,
        pdf_name=st.session_state.get(f"{REVIEW_PREVIEW_FP_KEY}_pdf_name") or "",
        pdf_error=st.session_state.get(f"{REVIEW_PREVIEW_FP_KEY}_pdf_error"),
        key_prefix="dl_preview_review",
    )
    if pdf_bytes:
        from ui.report_preview import _render_pdf_iframe

        _render_pdf_iframe(
            pdf_bytes,
            st.session_state.get(f"{REVIEW_PREVIEW_FP_KEY}_pdf_name") or "",
        )


def render_ctr_form_previews() -> None:
    """Show the last CTR preview and the last Review of Request preview."""
    render_stored_document_preview(CTR_PREVIEW_FP_KEY)
    render_stored_review_request_preview()


def _build_review_request_preview(data: TestRequestData) -> None:
    try:
        with st.spinner("Building Review of Request preview…"):
            docx_bytes, pdf_bytes, docx_name, pdf_name, pdf_error = (
                generate_review_request_documents(data)
            )
    except Exception as exc:  # noqa: BLE001
        st.error(f"Review of Request preview failed: {exc}")
        _store_review_preview(None, None, "", "", None)
        return
    if pdf_error:
        st.warning(format_word_conversion_error(pdf_error))
    _store_review_preview(docx_bytes, pdf_bytes, docx_name, pdf_name, pdf_error)
    render_stored_review_request_preview()


def render_ctr_preview_only(data: TestRequestData, actor) -> None:
    """Build CTR bytes for preview without saving or audit."""
    gen_by = document_actor_display_name(actor)
    gen_at = format_stamp_datetime(now_lab())
    try:
        with st.spinner("Building CTR preview…"):
            docx_bytes, pdf_bytes, docx_name, pdf_name, pdf_error = generate_ctr_documents(
                data,
                generated_by=gen_by,
                generated_at=gen_at,
            )
    except Exception as exc:  # noqa: BLE001
        st.error(str(exc))
        return
    if pdf_error:
        st.warning(format_word_conversion_error(pdf_error))
    fp = _ctr_fingerprint(data)
    st.markdown("**Plan A: Customer Test Request**")
    render_document_preview(
        pdf_bytes=pdf_bytes,
        pdf_name=pdf_name or "CTR-preview.pdf",
        docx_bytes=docx_bytes,
        docx_name=docx_name or "CTR-preview.docx",
        session_fp_key=CTR_PREVIEW_FP_KEY,
        current_fingerprint=fp,
    )
    _build_review_request_preview(data)
    st.success("Preview ready. Save & generate when this matches what you expect.")


def schedule_reception_edit_request(saved: TestRequestData) -> None:
    """Switch to Edit existing request with this CTR loaded."""
    if saved.request_id is None:
        return
    codes = ", ".join(s.sample_code for s in saved.samples if s.sample_code)
    summary = RequestSummary(
        request_id=saved.request_id,
        lab_code=saved.lab_code or "",
        request_date=saved.request_date,
        customer_name=(saved.customer.customer_name or "").strip(),
        sample_count=len(saved.samples),
        sample_codes=codes,
    )
    label = (
        f"#{summary.request_id}  |  {summary.lab_code or '—'}  |  "
        f"{summary.customer_name}  "
        f"({summary.sample_count} samples: {summary.sample_codes or '—'})"
    )
    st.session_state["edit_request_results"] = [summary]
    st.session_state["edit_request_select"] = label
    st.session_state["reception_workspace"] = RECEPTION_TAB_EDIT
    refreshed = get_test_request(saved.request_id)
    if refreshed is not None:
        apply_request_prefill(refreshed)


def render_ctr_downloads(saved, actor, gen_by: str, gen_at: str) -> None:
    """Show success message, sample codes table, and PDF/DOCX download buttons."""
    docx_bytes = None
    pdf_bytes = None
    docx_name = ""
    pdf_name = ""
    docx_error = None
    pdf_error = None
    try:
        with st.spinner("Generating Customer Test Request (Word + PDF)…"):
            (
                docx_bytes,
                pdf_bytes,
                docx_name,
                pdf_name,
                pdf_error,
            ) = generate_ctr_documents(
                saved, generated_by=gen_by, generated_at=gen_at
            )

        log_from_user(
            actor,
            "report.ctr",
            "test_requests",
            saved.request_id,
            details=f"lab={saved.lab_code or ''}",
        )
    except Exception as exc:  # noqa: BLE001
        docx_error = str(exc)
        st.error(f"Generate failed: {docx_error}")
        return

    render_section_title("Saved — sample codes & downloads")
    if saved.request_id is not None:
        if st.button(
            "Edit this request — add samples",
            key=f"edit_saved_request_{saved.request_id}",
            type="secondary",
        ):
            schedule_reception_edit_request(saved)
            st.rerun()
    st.success(
        f"Request saved (ID #{saved.request_id}). "
        f"Customer ID #{saved.customer.id}"
        + (
            f" (GST {saved.customer.gst_number})"
            if (saved.customer.gst_number or "").strip()
            else ""
        )
        + "."
    )
    st.caption(
        "Plan A is the Customer Test Request. Plan B is the Review of Request. "
        "Download either form as PDF or Word."
    )

    if saved.samples:
        render_section_title(
            "Sample codes for analyst",
            "Write these codes on sample labels. Analyst opens them in the Analyst page.",
        )
        code_rows = []
        for s in saved.samples:
            cat = normalize_category(getattr(s, "category", "food"))
            pkg_label = "—"
            pkg_version = "—"
            pkg_status = "—"
            if cat == CATEGORY_FOOD:
                ptype = getattr(s, "package_type", None)
                if s.package_id:
                    pkg = get_package(s.package_id)
                    if pkg:
                        pkg_label = pkg.display_label
                    pkg_version = (
                        str(s.package_version_no)
                        if s.package_version_no is not None
                        else "—"
                    )
                    desc = describe_sample_package(
                        s.sample_name or "",
                        ptype or "",
                        pinned_package_id=s.package_id,
                        pinned_version_no=s.package_version_no,
                    )
                    pkg_status = package_status_label(desc)
                elif ptype:
                    desc = describe_sample_package(
                        s.sample_name or "",
                        ptype,
                    )
                    pkg_status = package_status_label(desc)
                    if desc.get("display_label"):
                        pkg_label = desc["display_label"]
            code_rows.append(
                {
                    "Sample code": s.sample_code,
                    "Protocol No": getattr(s, "protocol_no", "") or "—",
                    "Sr.": s.sr_no,
                    "Name of sample": s.sample_name,
                    "Batch": s.batch_code,
                    "Qty": s.quantity,
                    "Package": pkg_label,
                    "Pkg version": pkg_version,
                    "Package status": pkg_status,
                    "Assigned analyst": getattr(s, "assigned_analyst_name", "") or "—",
                    "Micro analyst": (
                        getattr(s, "assigned_micro_analyst_name", "") or "—"
                        if normalize_category(getattr(s, "category", "food"))
                        == CATEGORY_WATER
                        else "—"
                    ),
                    "Report format": report_format_label(
                        getattr(s, "report_format", REPORT_FORMAT_WITH_LOGO)
                    ),
                    "Tests to perform": s.parameters,
                    "Status": getattr(s, "status", "pending"),
                }
            )
        st.dataframe(code_rows, use_container_width=True, hide_index=True)

    st.markdown("**Plan A: Customer Test Request**")
    d1, d2 = st.columns(2)
    with d1:
        if pdf_bytes is not None:
            st.download_button(
                label="Download CTR PDF",
                data=pdf_bytes,
                file_name=pdf_name,
                mime="application/pdf",
                use_container_width=True,
                type="primary",
                key=f"dl_ctr_pdf_{saved.request_id}",
            )
        elif pdf_error:
            st.warning(f"PDF not available: {format_word_conversion_error(pdf_error)}")
        else:
            st.warning("PDF not available.")
    with d2:
        if docx_bytes is not None:
            st.download_button(
                label="Download CTR Word (.docx)",
                data=docx_bytes,
                file_name=docx_name,
                mime=(
                    "application/vnd.openxmlformats-officedocument."
                    "wordprocessingml.document"
                ),
                use_container_width=True,
                key=f"dl_ctr_docx_{saved.request_id}",
            )

    review_docx = None
    review_pdf = None
    review_docx_name = ""
    review_pdf_name = ""
    review_pdf_error = None
    try:
        with st.spinner("Generating Review of Request (Word + PDF)…"):
            (
                review_docx,
                review_pdf,
                review_docx_name,
                review_pdf_name,
                review_pdf_error,
            ) = generate_review_request_documents(saved)
    except Exception as exc:  # noqa: BLE001
        st.error(f"Review of Request failed: {exc}")
    else:
        st.markdown("**Plan B: Review of Request**")
        _review_download_buttons(
            docx_bytes=review_docx,
            docx_name=review_docx_name,
            pdf_bytes=review_pdf,
            pdf_name=review_pdf_name,
            pdf_error=review_pdf_error,
            key_prefix=f"dl_saved_review_{saved.request_id}",
        )

    if pdf_bytes is not None:
        st.session_state["last_pdf_bytes"] = pdf_bytes
        st.session_state["last_pdf_name"] = pdf_name


def submit_new_intake_request(
    data: TestRequestData,
    actor,
    *,
    form_edit_reason: str = "",
) -> bool:
    """
    Validate and save a new CTR intake request; render downloads on success.

    Returns True when save completed.
    """
    errors = validate_request(data)
    if errors:
        st.error("Please fix the following before saving:")
        for e in errors:
            st.write(f"• {e}")
        return False

    for w in validation_warnings(data):
        st.warning(w)

    edit_reason = (form_edit_reason or "").strip()
    if not edit_reason:
        edit_reason = str(
            st.session_state.get("new_ctr_customer_edit_reason", "") or ""
        ).strip()

    existing = None
    if gst_ready_for_lookup(data.customer.gst_number):
        existing = get_customer_by_gst(data.customer.gst_number)
    elif data.customer.id is not None:
        existing = get_customer_by_id(data.customer.id)
    if existing and customer_data_changed(existing, data.customer):
        if not require_edit_reason(edit_reason):
            return False

    if not require_matching_preview(CTR_PREVIEW_FP_KEY, _ctr_fingerprint(data)):
        return False

    gen_by = document_actor_display_name(actor)
    gen_at = format_stamp_datetime(now_lab())

    try:
        with st.spinner("Saving customer, request & sample codes…"):
            saved = save_test_request(data, actor=actor, edit_reason=edit_reason or None)
    except Exception as exc:  # noqa: BLE001
        st.error(f"Save failed: {exc}")
        st.info(
            "If you see a database schema error, apply pending migrations. "
            "From the project root:\n\n"
            '`python -c "from db.migrate import ensure_schema; ensure_schema(force=True)"`'
        )
        return False

    render_ctr_downloads(saved, actor, gen_by, gen_at)
    from services.intake_draft import note_intake_saved

    note_intake_saved(getattr(actor, "id", None), st.session_state)
    return True
