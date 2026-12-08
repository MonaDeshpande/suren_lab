"""Untitled nutrition worksheets get a test name above the table."""

from __future__ import annotations

from docx import Document
from docx.text.paragraph import Paragraph

from services.document_templates import NUTRITION_PROTOCOL_PATH
from services.protocol_docx import (
    _ensure_missing_worksheet_section_titles,
    _promote_inline_worksheet_section_titles,
)


def _title_before(doc: Document, table) -> str:
    prev = table._tbl.getprevious()
    while prev is not None:
        if prev.tag.endswith("tbl"):
            return ""
        if prev.tag.endswith("p"):
            text = (Paragraph(prev, doc).text or "").strip()
            if text:
                return text
        prev = prev.getprevious()
    return ""


def test_missing_worksheet_headings_are_inserted_above_tables():
    doc = Document(str(NUTRITION_PROTOCOL_PATH))
    tables = list(doc.tables)
    sugar = tables[14]
    sulphated = tables[15]
    sulphur = tables[16]
    added = tables[12]
    total_ash = tables[11]

    assert len(sugar.rows) == 7
    assert len(sulphated.rows) == 9
    assert len(sulphur.rows) == 3
    assert "ADDED COLOR" in (added.rows[1].cells[0].text or "").upper()
    assert _title_before(doc, sugar) == ""
    assert _title_before(doc, sulphated) == ""
    assert _title_before(doc, sulphur) == ""
    assert _title_before(doc, total_ash) == ""

    conducted = {
        "invert_sugar",
        "reducing_sugar",
        "sucrose",
        "sulphated_ash",
        "sulphur_dioxide",
        "added_color",
    }
    _ensure_missing_worksheet_section_titles(doc, conducted)
    _promote_inline_worksheet_section_titles(doc, conducted)

    assert _title_before(doc, sugar) == "Sugar:"
    assert _title_before(doc, sulphated) == "Sulphated ash:"
    assert _title_before(doc, sulphur) == "Sulphur dioxide:"
    assert _title_before(doc, added).upper().startswith("ADDED COLOR")
    assert (added.rows[1].cells[0].text or "").strip() == "Added Color"
    assert _title_before(doc, total_ash) == ""
