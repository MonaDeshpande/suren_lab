"""Water protocol signature column and fraction-denominator rows."""

from docx import Document

from services.protocol_docx import (
    WATER_REFERENCE_FRACTION_ROWS,
    _apply_checked_by_signature_line,
)


def test_long_analyst_name_keeps_technical_manager_on_the_right():
    doc = Document()
    paragraph = doc.add_paragraph("")
    _apply_checked_by_signature_line(
        paragraph,
        "Name: Analyst1 Analyst1",
        "Technical Manager:",
    )
    assert paragraph.text == "Name: Analyst1 Analyst1\tTechnical Manager:"
    assert paragraph.text.endswith("Technical Manager:")
    assert "\n" not in paragraph.text
    tabs = paragraph._element.find(
        "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}pPr"
    )
    assert tabs is not None
    assert "right" in tabs.xml


def test_calcium_fraction_rows_use_denominator_paragraph_1():
    calcium = {
        key: (rows, denom_idx)
        for key, _table, rows, denom_idx in WATER_REFERENCE_FRACTION_ROWS
        if key.startswith("calcium_")
    }
    assert calcium["calcium_ca"] == ((4, 5), 1)
    assert calcium["calcium_caco3"] == ((6, 7), 1)


def test_chemical_template_keeps_result_table_without_embedded_micro():
    from services.document_templates import WATER_PROTOCOL_PATH
    from services.protocol_docx import _prune_water_template_micro_appendix

    doc = Document(str(WATER_PROTOCOL_PATH))
    _prune_water_template_micro_appendix(doc)
    body = "\n".join(p.text or "" for p in doc.paragraphs)
    assert "Result Table" in body
    assert "Other Tests" in body
    assert "Observation Table:" not in body
