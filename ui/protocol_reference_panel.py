"""Reference Word file used when the generated protocol layout is not acceptable."""

from __future__ import annotations

import hashlib

import streamlit as st

from services.docx_to_pdf import convert_docx_bytes_to_pdf, format_word_conversion_error
from services.document_templates import write_standards_reference
from services.protocol_reference_fill import (
    fill_reference_protocol_bytes,
    load_reference_docx,
)
from services.protocol_store import (
    get_protocol_reference_filename,
    load_protocol_reference,
    save_protocol_reference,
)
from services.protocols.test_catalog import (
    CATEGORY_MICRO,
    CATEGORY_WATER,
    normalize_category,
)
from ui.report_preview import (
    fingerprint_payload,
    render_document_preview,
    render_stored_document_preview,
    require_matching_preview,
)


def render_reference_protocol_panel(*, sample, header, results, actor) -> None:
    """Path and upload for a layout file. The normal protocol buttons are unchanged."""
    st.markdown("**If the preview layout is not acceptable**")
    st.caption(
        "Give a Word file that already has the layout you want. "
        "A path is used when it is filled in. Otherwise the chosen file is used, "
        "or the file already saved for this sample. "
        "The test name and the row label pick the calculated value, and only the "
        "yellow-marked text is replaced. Font, size, row height, and alignment stay "
        "as they are in that file."
    )
    saved_name = ""
    try:
        saved_name = get_protocol_reference_filename(sample.id)
    except Exception as exc:  # noqa: BLE001
        st.caption(f"Saved reference could not be read: {exc}")
    if saved_name:
        st.caption(f"Saved for this sample: {saved_name}")

    path = st.text_input(
        "Reference Word file path",
        placeholder=r"E:\reference_format.docx",
        key=f"proto_ref_path_{sample.id}",
    )
    upload = st.file_uploader(
        "Or choose the Word file",
        type=["docx"],
        key=f"proto_ref_upload_{sample.id}",
    )
    prev_col, gen_col = st.columns(2)
    with prev_col:
        do_preview = st.button(
            "Preview using reference file",
            use_container_width=True,
            key=f"proto_ref_preview_{sample.id}",
        )
    with gen_col:
        do_generate = st.button(
            "Generate using reference file",
            type="primary",
            use_container_width=True,
            key=f"proto_ref_generate_{sample.id}",
        )

    fp_key = f"proto_ref_preview_fp_{sample.id}"
    preview_drawn = False
    if do_preview or do_generate:
        preview_drawn = _run_reference(
            sample=sample,
            header=header,
            results=results,
            actor=actor,
            path=path,
            upload=upload,
            fp_key=fp_key,
            do_preview=do_preview,
            do_generate=do_generate,
        )
    if not preview_drawn:
        render_stored_document_preview(fp_key)
    _render_reference_downloads(sample)


def _run_reference(
    *,
    sample,
    header,
    results,
    actor,
    path: str,
    upload,
    fp_key: str,
    do_preview: bool,
    do_generate: bool,
) -> bool:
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
            save_protocol_reference(
                sample.id,
                source.filename,
                source.data,
                actor=actor,
            )
            st.caption(f"Saved outside the project: {saved_path}")
        except Exception as exc:  # noqa: BLE001
            st.warning(
                "The reference file was used, but it could not be saved "
                f"for this sample: {exc}"
            )

    appearance = (header.appearance_text if header else "") or ""
    try:
        filled = fill_reference_protocol_bytes(
            source.data,
            results,
            appearance_text=appearance,
        )
    except Exception as exc:  # noqa: BLE001
        st.error(str(exc))
        return False

    fingerprint = fingerprint_payload(
        {
            "sample": sample.sample_code,
            "appearance": appearance,
            "reference": hashlib.sha256(source.data).hexdigest(),
            "results": [
                (row.test_key, row.result_value, row.inputs) for row in results
            ],
        }
    )
    docx_name = source.filename or "reference.docx"
    pdf_name = docx_name[:-5] + ".pdf" if docx_name.lower().endswith(".docx") else f"{docx_name}.pdf"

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
        st.warning("No yellow field matched a saved test or input.")

    if do_generate and (do_preview or require_matching_preview(fp_key, fingerprint)):
        _store_downloads(
            sample,
            docx_bytes=filled.docx_bytes,
            docx_name=docx_name,
            pdf_bytes=pdf_bytes,
            pdf_name=pdf_name,
            pdf_error=pdf_error,
        )
        if pdf_bytes:
            st.success("Reference protocol generated. Download Word and/or PDF below.")
        elif pdf_error:
            st.warning(format_word_conversion_error(pdf_error))
    elif pdf_error and do_preview:
        st.warning(format_word_conversion_error(pdf_error))
    return bool(do_preview)


def _stored_reference(sample_id: int, path: str, upload) -> tuple[str, bytes | None]:
    if upload is not None or (path or "").strip():
        return "", None
    stored = load_protocol_reference(sample_id)
    if stored is None:
        return "", None
    return stored


def _pdf_bytes(sample, docx_bytes: bytes) -> tuple[bytes | None, str | None]:
    category = normalize_category(getattr(sample, "category", ""))
    rewrite = category not in (CATEGORY_WATER, CATEGORY_MICRO)
    return convert_docx_bytes_to_pdf(
        docx_bytes,
        rewrite_unicode_scripts=rewrite,
    )


def _store_downloads(sample, *, docx_bytes, docx_name, pdf_bytes, pdf_name, pdf_error) -> None:
    key = (sample.sample_code or "").strip() or str(sample.id)
    st.session_state[f"proto_ref_docx_bytes_{key}"] = docx_bytes
    st.session_state[f"proto_ref_docx_name_{key}"] = docx_name
    st.session_state[f"proto_ref_pdf_bytes_{key}"] = pdf_bytes
    st.session_state[f"proto_ref_pdf_name_{key}"] = pdf_name
    st.session_state[f"proto_ref_pdf_error_{key}"] = pdf_error
    st.session_state["proto_ref_active_code"] = key


def _render_reference_downloads(sample) -> None:
    key = (sample.sample_code or "").strip() or str(sample.id)
    docx_bytes = st.session_state.get(f"proto_ref_docx_bytes_{key}")
    if not docx_bytes:
        return
    word_col, pdf_col = st.columns(2)
    with word_col:
        st.download_button(
            "Download reference Word (.docx)",
            data=docx_bytes,
            file_name=st.session_state.get(f"proto_ref_docx_name_{key}") or "reference.docx",
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            use_container_width=True,
            key=f"proto_ref_dl_docx_{sample.id}",
        )
    with pdf_col:
        pdf_bytes = st.session_state.get(f"proto_ref_pdf_bytes_{key}")
        if pdf_bytes:
            st.download_button(
                "Download reference PDF",
                data=pdf_bytes,
                file_name=st.session_state.get(f"proto_ref_pdf_name_{key}") or "reference.pdf",
                mime="application/pdf",
                use_container_width=True,
                key=f"proto_ref_dl_pdf_{sample.id}",
            )
        else:
            pdf_error = st.session_state.get(f"proto_ref_pdf_error_{key}")
            if pdf_error:
                st.warning(f"PDF not available: {pdf_error}")
