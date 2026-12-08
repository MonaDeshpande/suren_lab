"""Uploaded formula Word blocks keep their table and receive calculated values."""

from __future__ import annotations

import io
import json
import re

from docx import Document
from docx.enum.text import WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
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


def test_last_observation_layout_keeps_document_section():
    doc = Document()
    doc.add_paragraph("OBSERVATION TABLE :")
    doc.add_paragraph("5. Total Protein:")
    doc.add_paragraph("Nitrogen content x factor must leave")
    assert len(doc.sections) == 1
    apply_formula_layouts(
        doc,
        ["protein"],
        {"protein": _protein_row()},
        {"protein": _layout_bytes()},
        {},
    )
    assert len(doc.sections) == 1
    assert doc.element.body[-1].tag.endswith("sectPr")
    doc.add_table(rows=1, cols=2)
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "must leave" not in text
    assert doc.tables[0].rows[1].cells[1].text == "0.1079 g"


def _sugar_layout() -> bytes:
    doc = Document()
    doc.add_paragraph("Total Sugar:")
    table = doc.add_table(rows=1, cols=1)
    table.rows[0].cells[0].text = "{{RESULT}}"
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def test_food_protocol_fill_survives_layout_on_last_test(monkeypatch):
    layout = _sugar_layout()

    def _layouts(by_key):
        if "total_sugar" in by_key:
            return {"total_sugar": layout}
        return {}

    monkeypatch.setattr("services.formula_layouts.layouts_for_results", _layouts)
    sample = _sample(
        tests_json=json.dumps(["moisture", "total_sugar"]),
        package_type="basic_nutrition",
    )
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
        TestResultRow(
            test_key="total_sugar",
            test_name="Total Sugar",
            method="IS 15279",
            unit="%",
            inputs={
                "sample_wt": "1.02",
                "fehling": "10",
                "br": "22.5",
                "sugar_conc": "0.2",
            },
            result_value="91.96",
            result_numeric=91.96,
        ),
    ]
    out = fill_protocol_docx_bytes(sample, _header(), results)
    assert out
    doc = Document(io.BytesIO(out))
    assert len(doc.sections) >= 1
    assert "91.96" in "\n".join(p.text for p in doc.paragraphs) or any(
        "91.96" in cell.text
        for table in doc.tables
        for row in table.rows
        for cell in row.cells
    )


def _yellow_result_layout() -> bytes:
    doc = Document()
    paragraph = doc.add_paragraph()
    paragraph.add_run("Protein ")
    result = paragraph.add_run("{{RESULT}}")
    result.font.highlight_color = WD_COLOR_INDEX.YELLOW
    p_pr = paragraph._p.get_or_add_pPr()
    mark = p_pr.find(qn("w:rPr"))
    if mark is None:
        mark = OxmlElement("w:rPr")
        p_pr.append(mark)
    highlight = OxmlElement("w:highlight")
    highlight.set(qn("w:val"), "yellow")
    mark.append(highlight)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def _has_yellow_highlight(element) -> bool:
    for highlight in element.findall(".//" + qn("w:highlight")):
        val = (highlight.get(qn("w:val")) or highlight.get("val") or "").lower()
        if val == "yellow":
            return True
    return False


def test_uploaded_layout_drops_yellow_highlight():
    layout = _yellow_result_layout()
    source = Document(io.BytesIO(layout))
    assert _has_yellow_highlight(source.element.body)
    doc = Document()
    doc.add_paragraph("OBSERVATION TABLE :")
    doc.add_paragraph("5. Total Protein:")
    doc.add_paragraph("old line")
    apply_formula_layouts(
        doc,
        ["protein"],
        {"protein": _protein_row()},
        {"protein": layout},
        {},
    )
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "-3.52" in text
    assert "old line" not in text
    assert not _has_yellow_highlight(doc.element.body)


def _mark_yellow(run) -> None:
    highlight = OxmlElement("w:highlight")
    highlight.set(qn("w:val"), "yellow")
    run._element.get_or_add_rPr().append(highlight)


def _yellow_cell(cell, text: str) -> None:
    run = cell.paragraphs[0].add_run(text)
    _mark_yellow(run)


def _reducing_sugar_layout() -> bytes:
    doc = Document()
    table = doc.add_table(rows=6, cols=2)
    readings = [
        ("Amount of sample Taken in (gms)", "1"),
        ("Fehling solution for Reducing sugar in ml", "1"),
        ("B.R. reading for reducing sugar in ml", "1"),
        ("Concentration of sugar in mg", "1"),
    ]
    for index, (label, value) in enumerate(readings):
        table.rows[index].cells[0].text = label
        _yellow_cell(table.rows[index].cells[1], value)
    formula = table.rows[4].cells[1]
    lead = formula.paragraphs[0]
    lead.add_run("Total reducing sugar (%) = ")
    example = lead.add_run("1 X 250 X 10 / 1 X 1 = 250000")
    _mark_yellow(example)
    dry = formula.add_paragraph()
    dry.add_run("On dry basis ")
    marked = dry.add_run("=1555")
    _mark_yellow(marked)
    table.rows[5].cells[0].text = "Moisture %"
    _yellow_cell(table.rows[5].cells[1], "1.50 %")
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def _reducing_sugar_row() -> TestResultRow:
    return TestResultRow(
        test_key="reducing_sugar",
        test_name="Total sugar expressed as Reduced sugar (on dry basis)",
        method="IS:15279 : 2003",
        unit="%",
        inputs={
            "sample_wt": "1.0201",
            "fehling_reducing": "10",
            "br_reducing": "23.5",
            "sugar_conc": "0.5",
        },
        result_value="107.76",
        result_numeric=107.76,
    )


def test_reducing_sugar_layout_replaces_yellow_examples():
    row = _reducing_sugar_row()
    ctx = {"moisture": 3.22}
    worked = placeholder_values("reducing_sugar", row, ctx)["WORKED"].split("\n")
    doc = Document()
    doc.add_paragraph("OBSERVATION TABLE :")
    apply_formula_layouts(
        doc,
        ["reducing_sugar"],
        {"reducing_sugar": row},
        {"reducing_sugar": _reducing_sugar_layout()},
        ctx,
    )
    table = doc.tables[0]
    assert table.rows[0].cells[1].text.strip() == "1.0201"
    assert table.rows[1].cells[1].text.strip() == "10"
    assert table.rows[2].cells[1].text.strip() == "23.5"
    assert table.rows[3].cells[1].text.strip() == "0.5"
    formula = table.rows[4].cells[1].text
    for line in worked:
        assert line in formula
    assert "250000" not in formula
    assert "1555" not in formula
    assert "3.22" in table.rows[5].cells[1].text
    assert "1.50" not in table.rows[5].cells[1].text
    assert not _has_yellow_highlight(doc.element.body)


def _moisture_layout() -> bytes:
    doc = Document()
    table = doc.add_table(rows=4, cols=2)
    readings = [
        ("Weight of dish + Sample before drying (W1)", "1"),
        ("Weight of sample taken (W)", "1"),
        ("Weight of dish + Sample after drying (W2)", "1"),
    ]
    for index, (label, value) in enumerate(readings):
        table.rows[index].cells[0].text = label
        _yellow_cell(table.rows[index].cells[1], value)
    formula = table.rows[3].cells[1]
    lead = formula.paragraphs[0]
    lead.add_run("Moisture % = ")
    example = lead.add_run("(1 - 1) × 100 / 1 = 1")
    _mark_yellow(example)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def _moisture_row() -> TestResultRow:
    return TestResultRow(
        test_key="moisture",
        test_name="Moisture",
        method="IS 15279:2003",
        unit="%",
        inputs={"w1": "10.5", "w2": "9.5", "w": "5"},
        result_value="20",
        result_numeric=20.0,
    )


def test_moisture_layout_replaces_yellow_examples():
    row = _moisture_row()
    worked = placeholder_values("moisture", row, {})["WORKED"].split("\n")
    doc = Document()
    doc.add_paragraph("OBSERVATION TABLE :")
    apply_formula_layouts(
        doc,
        ["moisture"],
        {"moisture": row},
        {"moisture": _moisture_layout()},
        {},
    )
    table = doc.tables[0]
    assert table.rows[0].cells[1].text.strip() == "10.5"
    assert table.rows[1].cells[1].text.strip() == "5"
    assert table.rows[2].cells[1].text.strip() == "9.5"
    formula = table.rows[3].cells[1].text
    for line in worked:
        assert line in formula
    assert "(1 - 1)" not in formula
    assert not _has_yellow_highlight(doc.element.body)


def _custom_formula_layout() -> bytes:
    doc = Document()
    table = doc.add_table(rows=2, cols=2)
    table.rows[0].cells[0].text = "Weight of residue taken in gms"
    _yellow_cell(table.rows[0].cells[1], "1")
    formula = table.rows[1].cells[1]
    lead = formula.paragraphs[0]
    lead.add_run("Ash ratio = ")
    example = lead.add_run("1 * 1 = 99")
    _mark_yellow(example)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def test_custom_formula_layout_replaces_yellow_examples(monkeypatch):
    from services.custom_formulas import CustomFormula, CustomFormulaInput
    from services.protocols.test_catalog.types import InputField, LabTest

    record = CustomFormula(
        id=77,
        test_key="ash_ratio",
        name="Ash ratio",
        method="Lab",
        unit="%",
        category="food",
        package_type=None,
        formula_display="Ash ratio = A * 2",
        expression="A * 2",
        formula_kind="expression",
        version_label="v1",
        base_test_key="ash_ratio",
        use_dry_basis=False,
        moisture_input_key=None,
        is_active=True,
        is_validated=True,
        current_version_no=1,
        inputs=[CustomFormulaInput("a", "Weight of residue (A)", "g")],
    )
    lab = LabTest(
        key="ash_ratio",
        name="Ash ratio",
        method="Lab",
        unit="%",
        formula_display=record.formula_display,
        inputs=[InputField("a", "Weight of residue (A)", "g")],
        calculate=lambda inputs, ctx: ("8", 8.0),
    )
    monkeypatch.setattr("services.custom_formulas.get_formula", lambda formula_id: record)
    monkeypatch.setattr(
        "services.custom_formulas.resolve_lab_test",
        lambda test_key, formula_id: lab,
    )
    row = TestResultRow(
        test_key="ash_ratio",
        test_name="Ash ratio",
        method="Lab",
        unit="%",
        inputs={"a": "4"},
        result_value="8",
        result_numeric=8.0,
        formula_id=77,
    )
    worked = placeholder_values("ash_ratio", row, {})["WORKED"].split("\n")
    doc = Document()
    doc.add_paragraph("OBSERVATION TABLE :")
    apply_formula_layouts(
        doc,
        ["ash_ratio"],
        {"ash_ratio": row},
        {"ash_ratio": _custom_formula_layout()},
        {},
    )
    table = doc.tables[0]
    assert table.rows[0].cells[1].text.strip() == "4"
    formula = table.rows[1].cells[1].text
    for line in worked:
        assert line in formula
    assert "99" not in formula
    assert not _has_yellow_highlight(doc.element.body)


def _sugar_box(reading: str, caption: str) -> bytes:
    src = Document()
    table = src.add_table(rows=1, cols=1)
    table.rows[0].cells[0].text = reading
    src.add_paragraph(caption)
    out = io.BytesIO()
    src.save(out)
    return out.getvalue()


def _body_items(doc: Document) -> list[str]:
    items = []
    for child in doc.element.body:
        if child.tag.endswith("p"):
            items.append(Paragraph(child, doc).text)
        elif child.tag.endswith("tbl"):
            items.append(
                "TABLE:"
                + " ".join(node.text or "" for node in child.iter(qn("w:t")))
            )
    return items


def test_invert_and_reducing_layouts_are_separate_tests():
    from services.protocol_docx import (
        _apply_blank_line_after_observation_tests,
        _apply_observation_test_keep_together,
    )

    doc = Document()
    doc.add_paragraph("OBSERVATION TABLE :")
    doc.add_paragraph("Sugar:")
    old = doc.add_table(rows=1, cols=1)
    old.rows[0].cells[0].text = "old sugar"
    doc.add_paragraph("5. Sulphated ash:")
    doc.add_paragraph("ash stays")
    invert = TestResultRow(
        test_key="invert_sugar",
        test_name="Total sugar expressed as Invert sugar on dry weight basis",
        method="IS:15279 : 2003",
        unit="%",
        inputs={},
        result_value="81.69",
        result_numeric=81.69,
    )
    reducing = TestResultRow(
        test_key="reducing_sugar",
        test_name="Total sugar expressed as Reduced sugar (on dry basis)",
        method="IS:15279 : 2003",
        unit="%",
        inputs={},
        result_value="107.76",
        result_numeric=107.76,
    )
    apply_formula_layouts(
        doc,
        ["invert_sugar", "reducing_sugar"],
        {"invert_sugar": invert, "reducing_sugar": reducing},
        {
            "invert_sugar": _sugar_box(
                "invert reading",
                "Total Invert Sugar (On dry basis) % =",
            ),
            "reducing_sugar": _sugar_box(
                "reducing reading",
                "Total Reducing Sugar (On dry basis) % =",
            ),
        },
        {},
    )
    _apply_observation_test_keep_together(doc)
    _apply_blank_line_after_observation_tests(doc)

    items = _body_items(doc)
    text = "\n".join(items)
    assert "old sugar" not in text
    assert "ash stays" in text
    invert_at = next(i for i, line in enumerate(items) if line.startswith("1. Invert sugar:"))
    reducing_at = next(
        i for i, line in enumerate(items) if line.startswith("2. Reducing sugar:")
    )
    caption_at = items.index("Total Invert Sugar (On dry basis) % =")
    assert items[invert_at + 1].startswith("TABLE:")
    assert "invert reading" in items[invert_at + 1]
    assert invert_at < caption_at < reducing_at
    assert items[caption_at + 1] == ""
    assert items[reducing_at + 1].startswith("TABLE:")
    assert "reducing reading" in items[reducing_at + 1]
    assert items.index("5. Sulphated ash:") > reducing_at

    reducing_heading = next(
        p for p in doc.paragraphs if (p.text or "").startswith("2. Reducing sugar:")
    )
    p_pr = reducing_heading._element.pPr
    assert p_pr is not None and p_pr.find(qn("w:keepNext")) is not None
    assert p_pr.find(qn("w:pageBreakBefore")) is None
    blank = reducing_heading._element.getprevious()
    assert blank is not None and blank.tag.endswith("p")
    assert not (Paragraph(blank, doc).text or "").strip()
    blank_pr = blank.pPr
    assert blank_pr is None or blank_pr.find(qn("w:keepNext")) is None


def test_added_and_sucrose_layouts_are_their_own_sections():
    doc = Document()
    doc.add_paragraph("OBSERVATION TABLE :")
    doc.add_paragraph("Sugar:")
    old = doc.add_table(rows=1, cols=1)
    old.rows[0].cells[0].text = "shared sugar box"
    rows = {
        "added_sugar": TestResultRow(
            test_key="added_sugar",
            test_name="Added Sugar",
            method="IS 15279",
            unit="%",
            inputs={},
            result_value="12.00",
            result_numeric=12.0,
        ),
        "sucrose": TestResultRow(
            test_key="sucrose",
            test_name="Sucrose % on dry basis",
            method="IS:15279 : 2018",
            unit="%",
            inputs={},
            result_value="73.26",
            result_numeric=73.26,
        ),
    }
    apply_formula_layouts(
        doc,
        ["added_sugar", "sucrose"],
        rows,
        {
            "added_sugar": _sugar_box("added reading", "Added sugar % ="),
            "sucrose": _sugar_box("sucrose reading", "Sucrose % ="),
        },
        {},
    )
    items = _body_items(doc)
    text = "\n".join(items)
    assert "shared sugar box" not in text
    added_at = next(i for i, line in enumerate(items) if line.startswith("1. Added sugar:"))
    sucrose_at = next(i for i, line in enumerate(items) if line.startswith("2. Sucrose:"))
    assert added_at < sucrose_at
    assert "added reading" in items[added_at + 1]
    assert "sucrose reading" in items[sucrose_at + 1]
