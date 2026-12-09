"""Protocol test names are bold. Worksheet reading labels stay regular."""

from __future__ import annotations

from docx import Document

from services.protocol_docx import _bold_protocol_test_names


def _run_is_bold(paragraph) -> bool:
    return any(run.bold for run in paragraph.runs if (run.text or "").strip())


def test_section_title_and_summary_name_are_bold_and_method_is_not():
    doc = Document()
    title = doc.add_paragraph("1. Moisture")
    summary = doc.add_table(rows=2, cols=4)
    headers = ("Sr", "Parameter", "Method", "Result")
    for index, label in enumerate(headers):
        summary.rows[0].cells[index].text = label
    summary.rows[1].cells[0].text = "1"
    summary.rows[1].cells[1].text = "Moisture"
    summary.rows[1].cells[2].text = "IS 15279:2003"
    summary.rows[1].cells[3].text = "5.2"

    worksheet = doc.add_table(rows=2, cols=3)
    for index, label in enumerate(("Sr. No.", "Parameter", "Reading")):
        worksheet.rows[0].cells[index].text = label
    worksheet.rows[1].cells[1].text = "W1"

    _bold_protocol_test_names(doc)

    assert _run_is_bold(title)
    assert _run_is_bold(summary.rows[1].cells[1].paragraphs[0])
    assert not _run_is_bold(summary.rows[1].cells[2].paragraphs[0])
    assert not _run_is_bold(worksheet.rows[1].cells[1].paragraphs[0])
