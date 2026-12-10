"""Yellow reference Word files keep their layout and receive calculated values."""

from __future__ import annotations

import io

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt

from services.protocol_reference_fill import (
    fill_reference_protocol_bytes,
    load_reference_docx,
)
from services.protocol_store import TestResultRow


def _result(key: str, name: str, result: str, inputs: dict | None = None, unit: str = "") -> TestResultRow:
    return TestResultRow(
        test_key=key,
        test_name=name,
        method="",
        unit=unit,
        inputs=inputs or {},
        result_value=result,
        result_numeric=None,
    )


def _yellow(run, size_pt: int = 10) -> None:
    run.font.name = "Cambria"
    run.font.size = Pt(size_pt)
    run.alignment = None
    highlight = OxmlElement("w:highlight")
    highlight.set(qn("w:val"), "yellow")
    run._element.get_or_add_rPr().append(highlight)


def _plain(run, size_pt: int = 12) -> None:
    run.font.name = "Cambria"
    run.font.size = Pt(size_pt)


def _exact_row_height(row, twips: str = "420") -> None:
    tr_pr = row._tr.get_or_add_trPr()
    height = OxmlElement("w:trHeight")
    height.set(qn("w:val"), twips)
    height.set(qn("w:hRule"), "exact")
    tr_pr.append(height)


def _add_value_row(table, sr_no: str, label: str, value: str) -> None:
    row = table.add_row()
    row.cells[0].text = sr_no
    row.cells[1].text = label
    reading = row.cells[2].paragraphs[0]
    reading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = reading.add_run(value)
    _yellow(run)
    _exact_row_height(row)


def _sample_docx() -> bytes:
    doc = Document()
    appearance = doc.add_paragraph()
    label = appearance.add_run("1. APPEARANCE: ")
    _plain(label, 12)
    marked = appearance.add_run("Clear Water")
    _yellow(marked, 10)

    summary = doc.add_table(rows=1, cols=3)
    summary.rows[0].cells[0].text = "Sr. No"
    summary.rows[0].cells[1].text = "Parameter"
    summary.rows[0].cells[2].text = "Reading"
    _add_value_row(summary, "1", "Odour", "Agreeable")
    _add_value_row(summary, "2", "Turbidity", "1 NTU")
    _add_value_row(summary, "3", "pH at 25°C", "6.85")
    _add_value_row(summary, "4", "Conductivity at 25°C", "93.12 µs/cm")
    _add_value_row(summary, "5", "Not a test", "Keep me")

    doc.add_paragraph("2. Total Dissolved Solids (TDS):")
    tds = doc.add_table(rows=0, cols=3)
    _add_value_row(tds, "1", "Volume of sample taken (W)", "100 mL")
    _add_value_row(tds, "2", "Weight of Empty Dish (W1)", "58.6088 g")
    _add_value_row(tds, "3", "Weight of Dissolved Solids + Dish (W2)", "58.6148 g")
    _add_value_row(
        tds,
        "4",
        "(W2 - W1) × 1000 × 1000 / W",
        "(58.6148-58.6088) × 1000 × 1000 / 100 = 60.00 mg/l",
    )

    doc.add_paragraph("3. Moisture")
    moisture = doc.add_table(rows=0, cols=3)
    _add_value_row(moisture, "1", "Weight of sample taken (W)", "2 g")
    _add_value_row(
        moisture,
        "2",
        "(W1 - W2) × 100 / W",
        "(10.50-9.50) × 100 / 2 = 50 %",
    )

    turbidity = summary.rows[2].cells[2]
    turbidity.text = ""
    paragraph = turbidity.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    value = paragraph.add_run("1 NTU")
    _yellow(value, 10)

    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def _results() -> list[TestResultRow]:
    return [
        _result("appearance", "Appearance", "Pale yellow", {"appearance_obs": "Pale yellow"}),
        _result("odor", "Odor", "Objectionable", {"odor_obs": "Objectionable"}),
        _result("turbidity", "Turbidity", "0.8", {"turbidity": "0.8"}, "NTU"),
        _result("ph", "pH (at 25°C)", "7.20", {"ph_value": "7.20"}),
        _result(
            "conductivity",
            "Conductivity at 25°C",
            "90.1",
            {"conductivity": "90.1"},
            "µs/cm",
        ),
        _result(
            "tds",
            "Total Dissolved Solids (TDS)",
            "1824.0",
            {"w": "50", "w1": "58.6088", "w2": "58.7000"},
            "mg/L",
        ),
        _result(
            "moisture",
            "Moisture",
            "35",
            {"w": "5", "w1": "11.25", "w2": "9.50"},
            "%",
        ),
    ]


def _cell_text(table, row_index: int, col: int) -> str:
    return table.rows[row_index].cells[col].text.strip()


def _row_height(table, row_index: int) -> str | None:
    tr_pr = table.rows[row_index]._tr.trPr
    if tr_pr is None:
        return None
    height = tr_pr.find(qn("w:trHeight"))
    if height is None:
        return None
    return height.get(qn("w:val"))


def test_reference_file_keeps_layout_and_replaces_yellow_values():
    filled = fill_reference_protocol_bytes(
        _sample_docx(),
        _results(),
        appearance_text="Ignored when the appearance result is saved",
    )
    doc = Document(io.BytesIO(filled.docx_bytes))

    appearance = doc.paragraphs[0]
    assert appearance.runs[0].text == "1. APPEARANCE: "
    assert appearance.runs[0].font.size == Pt(12)
    assert appearance.runs[1].text == "Pale yellow"
    assert appearance.runs[1].font.size == Pt(10)
    assert appearance.runs[1].font.name == "Cambria"
    highlight = appearance.runs[1]._element.find(qn("w:rPr")).find(qn("w:highlight"))
    assert highlight is None

    summary = doc.tables[0]
    assert _cell_text(summary, 1, 1) == "Odour"
    assert _cell_text(summary, 1, 2) == "Objectionable"
    assert _cell_text(summary, 2, 1) == "Turbidity"
    turbidity = summary.rows[2].cells[2].paragraphs[0]
    yellow = next(run for run in turbidity.runs if (run.text or "").strip())
    assert yellow.text == "0.8 NTU"
    assert yellow.font.size == Pt(10)
    assert turbidity.alignment == WD_ALIGN_PARAGRAPH.RIGHT
    assert _cell_text(summary, 3, 2) == "7.20"
    assert _cell_text(summary, 4, 2) == "90.1 µs/cm"
    assert _cell_text(summary, 5, 2) == "Keep me"
    kept = summary.rows[5].cells[2].paragraphs[0].runs[0]
    kept_mark = kept._element.find(qn("w:rPr")).find(qn("w:highlight"))
    assert kept_mark is not None
    assert kept_mark.get(qn("w:val")) == "yellow"
    assert any("Not a test" in item for item in filled.unmatched)

    tds = doc.tables[1]
    assert _cell_text(tds, 0, 1) == "Volume of sample taken (W)"
    assert _cell_text(tds, 0, 2) == "50 mL"
    assert _row_height(tds, 0) == "420"
    assert tds.rows[0].cells[2].paragraphs[0].alignment == WD_ALIGN_PARAGRAPH.CENTER
    assert tds.rows[0].cells[2].paragraphs[0].runs[0].font.size == Pt(10)
    assert _cell_text(tds, 1, 2) == "58.6088 g"
    assert _cell_text(tds, 2, 2) == "58.7000 g"
    assert _cell_text(tds, 3, 1) == "(W2 - W1) × 1000 × 1000 / W"
    assert _cell_text(tds, 3, 2) == (
        "(58.7000-58.6088) × 1000 × 1000 / 50 = 1824.0 mg/l"
    )

    moisture = doc.tables[2]
    assert _cell_text(moisture, 0, 2) == "5 g"
    assert _cell_text(moisture, 1, 1) == "(W1 - W2) × 100 / W"
    assert _cell_text(moisture, 1, 2) == "(11.25-9.50) × 100 / 5 = 35 %"
    assert filled.filled >= 8


def test_standards_file_is_used_before_the_database_copy(tmp_path, monkeypatch):
    import services.document_templates as templates

    monkeypatch.setattr(templates, "STANDARDS_DIR", tmp_path)
    saved = templates.write_standards_reference("layout.docx", b"edited-in-word")
    assert saved == tmp_path / "layout.docx"
    assert saved.read_bytes() == b"edited-in-word"

    loaded = load_reference_docx(
        stored_name="layout.docx",
        stored_bytes=b"database-copy",
    )
    assert loaded.data == b"edited-in-word"
    assert loaded.is_new is False


def test_reference_source_prefers_path_then_upload_then_stored(tmp_path):
    chosen = tmp_path / "reference_format.docx"
    chosen.write_bytes(b"path-bytes")
    from_path = load_reference_docx(
        upload_name="chosen.docx",
        upload_bytes=b"upload-bytes",
        path=str(chosen),
        stored_name="saved.docx",
        stored_bytes=b"stored-bytes",
    )
    assert from_path.data == b"path-bytes"
    assert from_path.filename == "reference_format.docx"
    assert from_path.is_new is True

    upload = load_reference_docx(
        upload_name="chosen.docx",
        upload_bytes=b"upload-bytes",
        stored_bytes=b"stored-bytes",
    )
    assert upload.data == b"upload-bytes"
    assert upload.filename == "chosen.docx"

    stored = load_reference_docx(stored_name="saved.docx", stored_bytes=b"stored-bytes")
    assert stored.data == b"stored-bytes"
    assert stored.is_new is False


def test_final_report_reference_fills_yellow_result_and_report_number():
    doc = Document()
    table = doc.add_table(rows=2, cols=2)
    table.rows[0].cells[0].text = "Report No"
    report_run = table.rows[0].cells[1].paragraphs[0].add_run("OLD/NO")
    _yellow(report_run, 11)
    table.rows[1].cells[0].text = "Turbidity"
    result_run = table.rows[1].cells[1].paragraphs[0].add_run("1 NTU")
    _yellow(result_run, 11)
    raw = io.BytesIO()
    doc.save(raw)

    filled = fill_reference_protocol_bytes(
        raw.getvalue(),
        [_result("turbidity", "Turbidity", "0.8", {"turbidity": "0.8"}, "NTU")],
        field_values={"Report No": "SLS/26/900"},
    )
    out = Document(io.BytesIO(filled.docx_bytes))
    assert out.tables[0].rows[0].cells[1].text.strip() == "SLS/26/900"
    assert out.tables[0].rows[1].cells[1].text.strip() == "0.8 NTU"
    assert out.tables[0].rows[0].cells[1].paragraphs[0].runs[0].font.size == Pt(11)
    assert filled.filled == 2


def test_blank_chart_cell_receives_sugar_concentration():
    from services.protocol_reference_fill import fill_known_test_yellow

    doc = Document()
    table = doc.add_table(rows=1, cols=4)
    header = table.rows[0].cells
    header[0].text = "Sr. No."
    header[1].text = "Parameter"
    header[2].text = "Reading"
    header[3].text = "Unit"
    row = table.add_row().cells
    row[0].text = "4"
    row[1].text = "Concentration of Sugar in mg (From Chart)"
    row[2].text = ""
    row[3].text = "ml"
    saved = _result(
        "invert_sugar",
        "Total sugar expressed as Invert sugar on dry weight basis",
        "84.41",
        {"sugar_conc": "0.075", "sample_wt": "1.0201", "br_invert": "22.5"},
        "%",
    )
    fill_known_test_yellow(doc, saved)
    written = table.rows[1]
    assert written.cells[2].text.strip() == "0.075"
    assert written.cells[3].text.strip() == "ml"
    assert "Concentration of Sugar" in written.cells[1].text


def test_sugar_dry_basis_lines_omit_dwt():
    from services.protocol_docx import worked_formula_lines

    invert = worked_formula_lines(
        "invert_sugar",
        {
            "sugar_conc": "0.075",
            "sample_wt": "1.0201",
            "br_invert": "22.5",
            "moisture_pct": "3.22",
        },
        {},
        "84.41",
    )
    reducing = worked_formula_lines(
        "reducing_sugar",
        {
            "sugar_conc": "0.5",
            "sample_wt": "1.0201",
            "br_reducing": "23.5",
            "moisture_pct": "3.22",
        },
        {},
        "53.88",
    )
    assert any("100 - 3.22" in line and line.endswith("%") for line in invert)
    assert any("100 - 3.22" in line and line.endswith("%") for line in reducing)
    assert all("Dwt" not in line for line in invert + reducing)


def test_reference_source_rejects_a_missing_path():
    try:
        load_reference_docx(path=r"E:\missing-reference.docx")
    except FileNotFoundError as exc:
        assert "missing-reference.docx" in str(exc)
    else:
        raise AssertionError("missing path should fail")
