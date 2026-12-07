"""
Shared helpers for integration tests that generate CTR/protocol files and wipe DB rows.
"""

from __future__ import annotations

import io
import time
from pathlib import Path

import pytest
from docx import Document
from pypdf import PdfReader

from db.connection import get_db
from services.customers import Customer
from services.docx_to_pdf import format_word_conversion_error

def dummy_customer(gst: str, *, name: str = "Pytest Dummy Customer Pvt Ltd") -> Customer:
    return Customer(
        customer_name=name,
        address="1 Integration Test Road, Nashik",
        contact_person="Test User",
        contact_number="9876500000",
        email="pytest-dummy@example.com",
        gst_number=gst,
    )


def write_preview_bytes(out_dir: Path, filename: str, data: bytes) -> Path:
    safe = filename.replace("/", "-").replace("\\", "-")
    path = out_dir / safe
    try:
        path.write_bytes(data)
    except PermissionError:
        alt = out_dir / f"{Path(safe).stem}_{int(time.time())}{Path(safe).suffix}"
        alt.write_bytes(data)
        return alt
    return path


def require_pdf(
    pdf_bytes: bytes | None,
    pdf_error: str | None,
    label: str,
) -> bytes:
    """Fail pytest with a clear message when Word/LibreOffice PDF export is unavailable."""
    if pdf_bytes is not None and pdf_bytes[:4] == b"%PDF":
        return pdf_bytes
    detail = format_word_conversion_error(pdf_error) if pdf_error else "no PDF bytes"
    pytest.fail(
        f"{label} PDF required (install Microsoft Word or LibreOffice): {detail}"
    )


def pdf_text(pdf_bytes: bytes) -> str:
    reader = PdfReader(io.BytesIO(pdf_bytes))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def docx_body_text(docx_bytes: bytes) -> str:
    doc = Document(io.BytesIO(docx_bytes))
    parts = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                parts.append(cell.text)
    return "\n".join(parts)


def assert_db_clean_for_gst(gst: str) -> None:
    normalized = (gst or "").strip().upper()
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT 1 FROM customers WHERE gst_number = %s LIMIT 1",
                (normalized,),
            )
            assert cur.fetchone() is None
