"""Uploaded formula Word blocks keep their table and receive calculated values."""

from __future__ import annotations

import io
import json
import re

from docx import Document
from docx.text.paragraph import Paragraph

from services.formula_layout_fill import (
    apply_formula_layouts,
    layout_body_elements,
    placeholder_values,
)
from services.protocol_docx import fill_protocol_docx_bytes
from services.protocol_store import TestResultRow
from tests.unit.protocol_flow.helpers_core import _header, _sample


def _layout_bytes() -> bytes:
    doc = Document()
    doc.add_paragraph("Total Protein:")
    table = doc.add_table(rows=2, cols=2)
    table.rows[0].cells[0].text = "Description"
    table.rows[0].cells[1].text = "Readings"
    table.rows[1].cells[0].text = "Wt. of sample taken (W)"
    table.rows[1].cells[1].text = "{{W}} g"
    doc.add_paragraph("Nitrogen {{NITROGEN}}")
    doc.add_paragraph("Protein {{RESULT}} {{UNIT}}")
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def _host() -> Document:
    doc = Document()
    doc.add_paragraph("OBSERVATION TABLE :")
    doc.add_paragraph("4. Total Fat:")
    doc.add_paragraph("fat stays")
    doc.add_paragraph("5. Total Protein:")
    doc.add_paragraph("Nitrogen content x factor must leave")
    doc.add_paragraph("1 For Milk & Milk Products 6.38")
    doc.add_paragraph("6. Carbohydrate =")
    doc.add_paragraph("carbohydrate stays")
    return doc


def _protein_row() -> TestResultRow:
    return TestResultRow(
        test_key="protein",
        test_name="Protein",
        method="IS 7219",
        unit="%",
        inputs={
            "titrant": "HCl",
            "w": "0.1079",
            "n_hcl": "0.1086",
            "br_blank": "0.2",
            "br_sample": "0.6",
            "n_factor": "6.25",
        },
        result_value="-3.52",
        result_numeric=-3.52,
    )


def test_placeholders_use_readings_and_result():
    values = placeholder_values("protein", _protein_row(), {})
    assert values["W"] == "0.1079"
    assert values["RESULT"] == "-3.52"
    assert values["UNIT"] == "%"
    assert values["NITROGEN"] == "-0.56"
    elements = layout_body_elements(_layout_bytes(), values)
    blob = "\n".join(
        "".join(node.text or "" for node in element.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t"))
        for element in elements
    )
    assert "{{W}}" not in blob
    assert "0.1079" in blob
    assert "-3.52" in blob
    assert "-0.56" in blob


def test_protein_layout_replaces_template_section_and_keeps_neighbours():
    doc = _host()
    apply_formula_layouts(
        doc,
        ["protein"],
        {"protein": _protein_row()},
        {"protein": _layout_bytes()},
        {},
    )
    text = "\n".join(p.text for p in doc.paragraphs)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                text += "\n" + cell.text
    assert "fat stays" in text
    assert "carbohydrate stays" in text
    assert "must leave" not in text
    assert "Milk & Milk Products" not in text
    assert "0.1079" in text
    assert "-3.52" in text
    assert "5. Total Protein:" in text
    assert text.count("Total Protein:") == 1
    assert doc.tables[0].rows[1].cells[1].text == "0.1079 g"
    seen = []
    for child in doc.element.body:
        if child.tag.endswith("p"):
            seen.append(Paragraph(child, doc).text)
        elif child.tag.endswith("tbl"):
            seen.append("TABLE")
    heading_at = seen.index("5. Total Protein:")
    assert seen.index("fat stays") < heading_at
    assert seen[heading_at + 1] == "TABLE"
    assert heading_at < seen.index("TABLE") < seen.index("carbohydrate stays")


def _table_only_layout() -> bytes:
    doc = Document()
    table = doc.add_table(rows=2, cols=2)
    table.rows[0].cells[0].text = "Description"
    table.rows[0].cells[1].text = "Readings"
    table.rows[1].cells[0].text = "Wt. of sample taken (W)"
    table.rows[1].cells[1].text = "{{W}} g"
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def test_protein_layout_without_heading_keeps_numbered_title():
    doc = _host()
    apply_formula_layouts(
        doc,
        ["protein"],
        {"protein": _protein_row()},
        {"protein": _table_only_layout()},
        {},
    )
    seen = []
    for child in doc.element.body:
        if child.tag.endswith("p"):
            seen.append(Paragraph(child, doc).text)
        elif child.tag.endswith("tbl"):
            seen.append("TABLE")
    heading_at = seen.index("5. Total Protein:")
    assert seen[heading_at + 1] == "TABLE"
    assert "must leave" not in "\n".join(seen)
    assert doc.tables[0].rows[1].cells[1].text == "0.1079 g"


def test_food_protocol_inserts_uploaded_protein_layout(monkeypatch):
    layout = _layout_bytes()

    def _layouts(by_key):
        if "protein" in by_key:
            return {"protein": layout}
        return {}

    monkeypatch.setattr("services.formula_layouts.layouts_for_results", _layouts)
    sample = _sample(tests_json=json.dumps(["moisture", "protein"]))
    results = [
        TestResultRow(
            test_key="moisture",
            test_name="Moisture",
            method="IS :7874",
            unit="%",
            inputs={"w1": "52.1675", "w2": "52.1006", "w": "5.0171"},
            result_value="1.33",
            result_numeric=1.33,
        ),
        _protein_row(),
    ]
    doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, _header(), results)))
    body = "\n".join(p.text for p in doc.paragraphs)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                body += "\n" + cell.text
    assert "0.1079 g" in body
    assert "Protein -3.52 %" in body
    assert "For Gelatin" not in body
    assert "Nitrogen content x Factor" not in body
    assert "MOISTURE" in body.upper()
    order = []
    for child in doc.element.body:
        if child.tag.endswith("p"):
            order.append(Paragraph(child, doc).text.strip())
        elif child.tag.endswith("tbl"):
            order.append("TABLE")
    titles = [line for line in order if re.match(r"\d+\. Total Protein:", line)]
    assert len(titles) == 1
    heading_at = order.index(titles[0])
    assert order[heading_at + 1] == "TABLE"


def _energy_layout() -> bytes:
    doc = Document()
    doc.add_paragraph("Energy =")
    table = doc.add_table(rows=2, cols=2)
    table.rows[0].cells[0].text = "Description"
    table.rows[0].cells[1].text = "Readings"
    table.rows[1].cells[0].text = "Energy"
    table.rows[1].cells[1].text = "{{RESULT}} {{UNIT}}"
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def _energy_row() -> TestResultRow:
    return TestResultRow(
        test_key="calories",
        test_name="Calories (Energy)",
        method="IS 9487",
        unit="Kcal/100g",
        inputs={},
        result_value="522.00",
        result_numeric=522.0,
    )


def test_calories_layout_replaces_energy_formula_under_numbered_heading():
    doc = Document()
    doc.add_paragraph("OBSERVATION TABLE :")
    doc.add_paragraph("6. Carbohydrate =")
    doc.add_paragraph("carbohydrate stays")
    doc.add_paragraph("7. Energy =")
    doc.add_paragraph("8. Energy = 4×(protein + carbohydrate) + 9×fat =")
    doc.add_paragraph("4×(-3.52+73) + 9×27.06 = 522.00")
    doc.add_paragraph("9. Crude Fiber:")
    doc.add_paragraph("fibre stays")
    apply_formula_layouts(
        doc,
        ["calories"],
        {"calories": _energy_row()},
        {"calories": _energy_layout()},
        {},
    )
    seen = []
    for child in doc.element.body:
        if child.tag.endswith("p"):
            seen.append(Paragraph(child, doc).text)
        elif child.tag.endswith("tbl"):
            seen.append("TABLE")
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                seen.append(cell.text)
    text = "\n".join(seen)
    heading_at = seen.index("7. Energy =")
    assert seen[heading_at + 1] == "TABLE"
    assert seen.count("7. Energy =") == 1
    assert "4×(protein + carbohydrate)" not in text
    assert "9×27.06" not in text
    assert "carbohydrate stays" in text
    assert "fibre stays" in text
    assert "522.00 Kcal/100g" in text
