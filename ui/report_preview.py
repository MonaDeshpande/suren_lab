"""Shared preview-then-generate helpers for CTR, protocol, and final report."""

from __future__ import annotations

import hashlib
import json
from typing import Any

import streamlit as st


def fingerprint_payload(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _render_preview_downloads(
    session_fp_key: str,
    *,
    pdf_bytes: bytes | None,
    pdf_name: str,
    docx_bytes: bytes | None,
    docx_name: str,
) -> None:
    """Word and PDF downloads side by side. Skip a format that has no bytes."""
    word_col, pdf_col = st.columns(2)
    with word_col:
        if docx_bytes:
            st.download_button(
                "Download Word",
                data=docx_bytes,
                file_name=docx_name or "report.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                key=f"dl_preview_docx_{session_fp_key}",
                use_container_width=True,
            )
    with pdf_col:
        if pdf_bytes:
            st.download_button(
                "Download PDF",
                data=pdf_bytes,
                file_name=pdf_name or "report.pdf",
                mime="application/pdf",
                key=f"dl_preview_pdf_{session_fp_key}",
                use_container_width=True,
            )


def _render_pdf_iframe(pdf_bytes: bytes | None, pdf_name: str) -> None:
    if not pdf_bytes:
        return
    st.caption(f"Preview: {pdf_name or 'report.pdf'}")
    try:
        import base64

        b64 = base64.b64encode(pdf_bytes).decode("ascii")
        st.markdown(
            f'<iframe src="data:application/pdf;base64,{b64}" '
            'width="100%" height="640" type="application/pdf"></iframe>',
            unsafe_allow_html=True,
        )
    except Exception:  # noqa: BLE001
        st.info("PDF preview could not be embedded; use the download button.")


def render_document_preview(
    *,
    pdf_bytes: bytes | None,
    pdf_name: str,
    docx_bytes: bytes | None,
    docx_name: str,
    session_fp_key: str,
    current_fingerprint: str,
) -> None:
    """Store preview fingerprint and show Word and PDF downloads, then the PDF."""
    st.session_state[session_fp_key] = current_fingerprint
    st.session_state[f"{session_fp_key}_pdf"] = pdf_bytes
    st.session_state[f"{session_fp_key}_pdf_name"] = pdf_name
    st.session_state[f"{session_fp_key}_docx"] = docx_bytes
    st.session_state[f"{session_fp_key}_docx_name"] = docx_name
    _render_preview_downloads(
        session_fp_key,
        pdf_bytes=pdf_bytes,
        pdf_name=pdf_name,
        docx_bytes=docx_bytes,
        docx_name=docx_name,
    )
    _render_pdf_iframe(pdf_bytes, pdf_name)


def render_stored_document_preview(session_fp_key: str) -> None:
    """Redraw the last preview downloads after a rerun."""
    docx_bytes = st.session_state.get(f"{session_fp_key}_docx")
    pdf_bytes = st.session_state.get(f"{session_fp_key}_pdf")
    if not docx_bytes and not pdf_bytes:
        return
    _render_preview_downloads(
        session_fp_key,
        pdf_bytes=pdf_bytes,
        pdf_name=st.session_state.get(f"{session_fp_key}_pdf_name") or "",
        docx_bytes=docx_bytes,
        docx_name=st.session_state.get(f"{session_fp_key}_docx_name") or "",
    )
    _render_pdf_iframe(pdf_bytes, st.session_state.get(f"{session_fp_key}_pdf_name") or "")


def preview_matches(session_fp_key: str, current_fingerprint: str) -> bool:
    return st.session_state.get(session_fp_key) == current_fingerprint


def require_matching_preview(session_fp_key: str, current_fingerprint: str) -> bool:
    if preview_matches(session_fp_key, current_fingerprint):
        return True
    st.warning("Preview the document first. If you changed the form, preview again.")
    return False
