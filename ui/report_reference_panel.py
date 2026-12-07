"""Reference Word file used when the generated final report layout is not acceptable."""

from __future__ import annotations

import hashlib

import streamlit as st

from services.audit import log_from_user
from services.docx_to_pdf import convert_docx_bytes_to_pdf, format_word_conversion_error
from services.document_templates import write_standards_reference
from services.protocol_reference_fill import (
    fill_reference_protocol_bytes,
    load_reference_docx,
)
from services.protocol_store import (
    get_report_reference_filename,
    load_report_reference,
    save_report_reference,
)
from services.protocols.test_catalog import (
    CATEGORY_MICRO,
    CATEGORY_WATER,
    normalize_category,
)
from services.samples import update_status
from ui.report_preview import (
    fingerprint_payload,
    render_document_preview,
    render_stored_document_preview,
    require_matching_preview,
)


def render_reference_report_panel(
    *,
    sample,
    header,
    results,
    actor,
    appearance: str = "",
    field_values: dict[str, str] | None = None,
    reviewer_note: str = "",
) -> None:
    """Path and upload for a final-report layout. The normal report buttons stay unchanged."""
    st.markdown("**If the final report layout is not acceptable**")
    st.caption(
        "After preview, correct the alignment in a Word file. "
        "Give that file here. A path is used when it is filled in. Otherwise the "
        "chosen file is used, or the file already saved for this sample. "
        "Yellow-marked text is replaced with the report values. Font, size, row "
        "height, and alignment stay as they are in that file."
    )
    saved_name = ""
    try:
        saved_name = get_report_reference_filename(sample.id)
    except Exception as exc:  # noqa: BLE001
        st.caption(f"Saved reference could not be read: {exc}")
    if saved_name:
        st.caption(f"Saved for this sample: {saved_name}")

    path = st.text_input(
        "Reference Word file path",
        placeholder=r"E:\reference_format.docx",
        key=f"report_ref_path_{sample.id}",
    )
    upload = st.file_uploader(
        "Or choose the Word file",
        type=["docx"],
        key=f"report_ref_upload_{sample.id}",
    )
    prev_col, gen_col = st.columns(2)
    with prev_col:
        do_preview = st.button(
            "Preview using reference file",
            use_container_width=True,
            key=f"report_ref_preview_{sample.id}",
        )
    with gen_col:
        do_generate = st.button(
            "Generate report using reference file",
            type="primary",
            use_container_width=True,
            key=f"report_ref_generate_{sample.id}",
        )

    fp_key = f"report_ref_preview_fp_{sample.id}"
    preview_drawn = False
    if do_preview or do_generate:
        preview_drawn = _run_reference(
            sample=sample,
            header=header,
            results=results,
            actor=actor,
            appearance=appearance,
            field_values=field_values or {},
            reviewer_note=reviewer_note,
            path=path,
            upload=upload,
            fp_key=fp_key,
            do_preview=do_preview,
            do_generate=do_generate,
        )
    if not preview_drawn:
        render_stored_document_preview(fp_key)
    _render_downloads(sample)


def _run_reference(
    *,
    sample,
    header,
    results,
    actor,
    appearance: str,
    field_values: dict[str, str],
    reviewer_note: str,
    path: str,
    upload,
    fp_key: str,
    do_preview: bool,
    do_generate: bool,
) -> bool:
    del header
    try:
        stored_name, stored_bytes = _stored_reference(sample.id, path, upload)
        source = load_reference_docx(
            upload_name=getattr(upload, "name", "") if upload is not None else "",
            upload_bytes=upload.getvalue() if upload is not None else None,
            path=path,
            stored_name=stored_name,
            stored_bytes=stored_bytes,
        )
    except Exception as exc:  # noqa: BLE001
        st.error(str(exc))
        return False

    if source.is_new:
        try:
            saved_path = write_standards_reference(source.filename, source.data)
            save_report_reference(sample.id, source.filename, source.data, actor=actor)
            st.caption(f"Saved outside the project: {saved_path}")
        except Exception as exc:  # noqa: BLE001
            st.warning(
                "The reference file was used, but it could not be saved "
                f"for this sample: {exc}"
            )

    try:
        filled = fill_reference_protocol_bytes(
            source.data,
            results,
            appearance_text=appearance,
            field_values=field_values,
        )
    except Exception as exc:  # noqa: BLE001
        st.error(str(exc))
        return False

    fingerprint = fingerprint_payload(
        {
            "sample": sample.sample_code,
            "appearance": appearance,
            "fields": field_values,
            "reference": hashlib.sha256(source.data).hexdigest(),
            "results": [
                (row.test_key, row.result_value, row.inputs) for row in results
            ],
        }
    )
    docx_name = source.filename or "reference.docx"
    pdf_name = (
        docx_name[:-5] + ".pdf"
        if docx_name.lower().endswith(".docx")
        else f"{docx_name}.pdf"
    )

    if do_generate and not do_preview:
        if not require_matching_preview(fp_key, fingerprint):
            return False

    pdf_bytes, pdf_error = _pdf_bytes(sample, filled.docx_bytes)
    if do_preview:
        render_document_preview(
            pdf_bytes=pdf_bytes,
            pdf_name=pdf_name,
            docx_bytes=filled.docx_bytes,
            docx_name=docx_name,
            session_fp_key=fp_key,
            current_fingerprint=fingerprint,
        )
    if filled.unmatched:
        shown = filled.unmatched[:8]
        extra = len(filled.unmatched) - len(shown)
        detail = "; ".join(shown)
        if extra > 0:
            detail = f"{detail}; and {extra} more"
        st.warning("Some yellow text was left unchanged: " + detail)
    if filled.filled:
        st.success(
            f"Filled {filled.filled} yellow field"
            f"{'' if filled.filled == 1 else 's'} in {docx_name}."
        )
    else:
        st.warning("No yellow field matched a saved test or report field.")

    if do_generate and (do_preview or require_matching_preview(fp_key, fingerprint)):
        _store_downloads(
            sample,
            docx_bytes=filled.docx_bytes,
            docx_name=docx_name,
            pdf_bytes=pdf_bytes,
            pdf_name=pdf_name,
            pdf_error=pdf_error,
        )
        _mark_reported(sample, actor, reviewer_note)
        if pdf_bytes:
            st.success(
                "Final report generated from the reference file. "
                "Sample status set to reported. Download Word and/or PDF below."
            )
        elif pdf_error:
            st.warning(format_word_conversion_error(pdf_error))
    elif pdf_error and do_preview:
        st.warning(format_word_conversion_error(pdf_error))
    return bool(do_preview)


def _mark_reported(sample, actor, reviewer_note: str) -> None:
    note = (reviewer_note or "").strip()
    remarks = sample.analyst_remarks or ""
    if note:
        remarks = (remarks + "\n" if remarks else "") + f"[Reviewer] {note}"
    update_status(sample.sample_code, "reported", remarks, actor=actor)
    log_from_user(actor, "report.final", "request_samples", sample.sample_code)
    from ui.reviewer_state import persist_reviewer_draft

    persist_reviewer_draft(sample.sample_code)


def _stored_reference(sample_id: int, path: str, upload) -> tuple[str, bytes | None]:
    if upload is not None or (path or "").strip():
        return "", None
    stored = load_report_reference(sample_id)
    if stored is None:
        return "", None
    return stored


def _pdf_bytes(sample, docx_bytes: bytes) -> tuple[bytes | None, str | None]:
    category = normalize_category(getattr(sample, "category", ""))
    rewrite = category not in (CATEGORY_WATER, CATEGORY_MICRO)
    return convert_docx_bytes_to_pdf(docx_bytes, rewrite_unicode_scripts=rewrite)


def _store_downloads(sample, *, docx_bytes, docx_name, pdf_bytes, pdf_name, pdf_error) -> None:
    key = (sample.sample_code or "").strip() or str(sample.id)
    st.session_state[f"report_ref_docx_bytes_{key}"] = docx_bytes
    st.session_state[f"report_ref_docx_name_{key}"] = docx_name
    st.session_state[f"report_ref_pdf_bytes_{key}"] = pdf_bytes
    st.session_state[f"report_ref_pdf_name_{key}"] = pdf_name
    st.session_state[f"report_ref_pdf_error_{key}"] = pdf_error


def _render_downloads(sample) -> None:
    key = (sample.sample_code or "").strip() or str(sample.id)
    docx_bytes = st.session_state.get(f"report_ref_docx_bytes_{key}")
    if not docx_bytes:
        return
    word_col, pdf_col = st.columns(2)
    with word_col:
        st.download_button(
            "Download reference Word report (.docx)",
            data=docx_bytes,
            file_name=st.session_state.get(f"report_ref_docx_name_{key}") or "reference.docx",
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            use_container_width=True,
            key=f"report_ref_dl_docx_{sample.id}",
        )
    with pdf_col:
        pdf_bytes = st.session_state.get(f"report_ref_pdf_bytes_{key}")
        if pdf_bytes:
            st.download_button(
                "Download reference PDF report",
                data=pdf_bytes,
                file_name=st.session_state.get(f"report_ref_pdf_name_{key}") or "reference.pdf",
                mime="application/pdf",
                use_container_width=True,
                key=f"report_ref_dl_pdf_{sample.id}",
            )
        else:
            pdf_error = st.session_state.get(f"report_ref_pdf_error_{key}")
            if pdf_error:
                st.warning(f"PDF not available: {pdf_error}")
