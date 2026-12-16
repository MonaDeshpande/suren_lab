"""Unit tests for food final report DOCX template fill."""

from __future__ import annotations

import json
from datetime import date
from io import BytesIO

from docx import Document
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

from services.protocol_store import ProtocolHeader, TestResultRow
from services.samples import SampleRecord
from services.docx_layout import load_template, read_table_grid_column_widths
from services.test_report_food_docx import (
    FOOD_REPORT_TEMPLATE_PATH,
    HEADER_ROW_COUNT,
    _fit_jaggery_method_column,
    _set_method_value_font_size,
    fill_food_test_report_docx_bytes,
    generate_food_test_report_pdf_bytes,
)


def _sample(**overrides) -> SampleRecord:
    base = dict(
        id=1,
        request_id=1,
        sample_code="SLS-260704-0001",
        sr_no=1,
        sample_name="Jaggery",
        batch_code="B-01",
        quantity="500 g",
        parameters="FSSAI",
        tests_to_perform="",
        status="completed",
        analyst_remarks="",
        created_at=None,
        expires_at=None,
        category="food",
        tests_json=json.dumps(["moisture", "total_ash"]),
        lab_code="SLS/26/306",
        customer_name="ABC Foods",
        customer_address="Pune",
        report_format="with_logo",
        tests_with_logo_json="",
        tests_without_logo_json="",
        sampling_by_lab=False,
        package_type="fssai",
    )
    base.update(overrides)
    return SampleRecord(**base)


def _header() -> ProtocolHeader:
    return ProtocolHeader(
        sample_id=1,
        protocol_no="P-001",
        issued_to="Analyst",
        issued_by="Reception",
        sample_received_on=date(2026, 7, 4),
        date_of_analysis=date(2026, 7, 9),
        appearance_text="Brown",
    )


def _results() -> list[TestResultRow]:
    return [
        TestResultRow(
            test_key="moisture",
            test_name="Moisture",
            method="IS 15279:2003",
            unit="%",
            inputs={},
            result_value="6.00",
            result_numeric=6.0,
        ),
    ]


def _all_text(doc: Document) -> str:
    parts = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                parts.append(cell.text)
    header = doc.sections[0].header
    for table in header.tables:
        for row in table.rows:
            for cell in row.cells:
                parts.append(cell.text)
    return "\n".join(parts)


def _body_text(doc: Document) -> str:
    return "\n".join(p.text for p in doc.paragraphs)


def _footer_text(doc: Document, section_index: int = 0) -> str:
    """All footer text including content-control page labels (no duplicate walks)."""
    footer = doc.sections[section_index].footer
    return "".join(
        (node.text or "")
        for node in footer._element.iter(qn("w:t"))
        if node.text
    )


def _date_report_no_paragraph(doc: Document) -> Paragraph | None:
    for para in doc.paragraphs:
        text = para.text or ""
        if "Date:" in text and "Report No:" in text:
            return para
    return None


def test_food_template_exists():
    assert FOOD_REPORT_TEMPLATE_PATH.exists()


def test_template_page_setup_matches_dk_reference():
    doc = Document(str(FOOD_REPORT_TEMPLATE_PATH))
    sec = doc.sections[0]
    assert round(sec.page_width.inches, 2) == 8.27
    assert round(sec.left_margin.inches, 1) == 1.0
    assert round(sec.top_margin.inches, 1) == 0.2
    header_text = _all_text(doc)
    assert "TEST REPORT" in header_text
    assert "QSF No -7.8.2" in header_text
    assert "Location of sampling" in _all_text(doc)
    assert "Mfg Date" not in _all_text(doc)


def test_fill_food_report_from_template():
    docx_bytes = fill_food_test_report_docx_bytes(
        _sample(),
        _header(),
        _results(),
        generated_by="Reviewer",
        generated_at="09/09/2026 14:30",
        authorized_signatory="Dr. Surendra Nashikkar",
        checked_by="Amruta Kulkarni",
        location_of_sampling="Nashik",
        sampling_method="Customer",
    )
    doc = Document(BytesIO(docx_bytes))
    text = _all_text(doc)
    assert "CHEMICAL TEST REPORT" in text
    assert len(doc.tables) >= 2
    meta = doc.tables[0]
    assert meta.rows[8].cells[0].text.strip() == "Location of sampling"
    results_table = doc.tables[1]
    assert results_table.rows[2].cells[1].text == "Moisture"
    assert "6.00" in results_table.rows[2].cells[2].text
    assert "Nashik" in text
    assert "SLS-260704-0001" in text or "SLS/26/306" in text
    assert "Jaggery Chikki" not in text
    assert "84.41" not in text
    assert "Customer Name & Address" in text
    assert len(doc.tables) == 2
    for i in range(HEADER_ROW_COUNT, len(results_table.rows) - 1):
        assert results_table.rows[i].cells[1].text.strip()
    body = _body_text(doc)
    assert "Dr. Surendra Nashikkar" in body
    assert "Director" in body
    assert "Authorized signatory" in body
    assert "For, SLS" in body
    assert "Checked by: Amruta Kulkarni" in body
    assert body.count("Sample submitted by the customer") == 1
    assert "Analyst1" not in text


def test_without_logo_footer_keeps_reference_page_label():
    docx_bytes = fill_food_test_report_docx_bytes(
        _sample(report_format="without_logo"),
        _header(),
        _results(),
        with_logo=False,
    )
    doc = Document(BytesIO(docx_bytes))
    body = _body_text(doc)
    assert "ULR No" not in body
    assert "Sample submitted by the customer" in body
    assert "Generated by" not in _footer_text(doc)


def test_ulr_shown_with_logo():
    docx_bytes = fill_food_test_report_docx_bytes(
        _sample(report_format="with_logo"),
        _header(),
        _results(),
        ulr_no="TC1611826000030601F",
        with_logo=True,
    )
    doc = Document(BytesIO(docx_bytes))
    assert "TC1611826000030601F" in _body_text(doc)
    assert "ULR No" in _body_text(doc)


def test_food_report_header_overrides_in_metadata_and_date():
    docx_bytes = fill_food_test_report_docx_bytes(
        _sample(parameters="FSSAI", sample_name="Kesar Gud"),
        _header(),
        _results(),
        report_date=date(2026, 9, 15),
        ulr_no="TC1611826000030601F",
        customer_name_address="DK Brothers\nMumbai",
        customer_sample_id="Kesar Gud",
        batch_no="07 (July 2026)",
        lab_code="SLS/26/562/01",
        with_logo=True,
    )
    doc = Document(BytesIO(docx_bytes))
    body = _body_text(doc)
    text = _all_text(doc)
    date_line = _date_report_no_paragraph(doc)
    assert date_line is not None
    assert date_line.text.index("Date:") < date_line.text.index("Report No:")
    assert "SLS-260704-0001" in date_line.text
    assert "Date: 15/09/2026" in body
    assert "TC1611826000030601F" in body
    assert "DK Brothers" in text
    assert "Mumbai" in text
    assert "Kesar Gud" in text
    assert "07 (July 2026)" in text
    assert "SLS/26/562/01" in text


def test_food_default_customer_sample_id_uses_sample_name_not_parameters():
    from services.test_report_pdf import build_test_report_data

    data = build_test_report_data(
        _sample(parameters="FSSAI", sample_name="Jaggery"),
        _header(),
        _results(),
    )
    assert data.customer_sample_id == "Jaggery"
    assert data.lab_code == "SLS-260704-0001"


def test_ulr_hidden_without_logo():
    docx_bytes = fill_food_test_report_docx_bytes(
        _sample(report_format="without_logo"),
        _header(),
        _results(),
        ulr_no="TC1611826000030601F",
        with_logo=False,
    )
    doc = Document(BytesIO(docx_bytes))
    body = _body_text(doc)
    assert "TC1611826000030601F" not in body
    assert "ULR No" not in body


def test_both_logo_report_combines_two_pages():
    sample = _sample(
        report_format="both",
        tests_with_logo_json=json.dumps(["moisture"]),
        tests_without_logo_json=json.dumps(["total_ash"]),
        tests_json=json.dumps(["moisture", "total_ash"]),
    )
    results = _results() + [
        TestResultRow(
            test_key="total_ash",
            test_name="Total Ash",
            method="IS 1288:1959",
            unit="%",
            inputs={},
            result_value="2.10",
            result_numeric=2.1,
        ),
    ]
    docx_bytes, _ = generate_food_test_report_pdf_bytes(
        sample,
        _header(),
        results,
        authorized_signatory="Dr. Surendra Nashikkar",
    )
    doc = Document(BytesIO(docx_bytes))
    text = _all_text(doc)
    assert "Moisture" in text
    assert "Total ash" in text or "/02" in text
    assert text.count("CHEMICAL TEST REPORT") >= 2
    assert len(doc.tables) == 4
    assert len(doc.sections) == 2
    assert _body_text(doc).count("ULR No") == 1
    assert "Dr. Surendra Nashikkar" in _body_text(doc)
    assert "Director" in _body_text(doc)
    assert "Generated by" not in _footer_text(doc, 0)
    date_lines = [
        p
        for p in doc.paragraphs
        if "Date:" in (p.text or "") and "Report No:" in (p.text or "")
    ]
    assert len(date_lines) >= 2
    for para in date_lines[:2]:
        assert para.text.index("Date:") < para.text.index("Report No:")


def test_unified_food_results_table_grid_stable_with_few_tests():
    ref = Document(str(FOOD_REPORT_TEMPLATE_PATH))
    ref_widths = read_table_grid_column_widths(ref.tables[1])
    docx_bytes = fill_food_test_report_docx_bytes(_sample(), _header(), _results())
    doc = Document(BytesIO(docx_bytes))
    assert read_table_grid_column_widths(doc.tables[1]) == ref_widths


def test_unified_food_reviewer_spec_and_remark_overrides():
    docx_bytes = fill_food_test_report_docx_bytes(
        _sample(),
        _header(),
        _results(),
        specification_by_test_name={"Moisture": "Custom spec line for QA"},
        remark_text="Custom remark from reviewer",
    )
    doc = Document(BytesIO(docx_bytes))
    text = _all_text(doc)
    assert "Custom spec line for QA" in text
    assert "Custom remark from reviewer" in text


def test_without_logo_only_single_block_in_output():
    docx_bytes = fill_food_test_report_docx_bytes(
        _sample(report_format="without_logo"),
        _header(),
        _results(),
    )
    doc = Document(BytesIO(docx_bytes))
    assert len(doc.tables) == 2
    assert "Moisture" in _all_text(doc)
    body = _body_text(doc)
    assert "ULR No" not in body or body.strip().startswith("Date:")


def test_food_report_date_line_right_tab_with_logo_default_fill():
    docx_bytes = fill_food_test_report_docx_bytes(
        _sample(),
        _header(),
        _results(),
    )
    doc = Document(BytesIO(docx_bytes))
    date_line = _date_report_no_paragraph(doc)
    assert date_line is not None
    assert "SLS-260704-0001" in date_line.text
    assert "Date:" in date_line.text and "Report No:" in date_line.text


def test_food_fill_keeps_jaggery_letterhead_and_body_disclaimer():
    ref = load_template(FOOD_REPORT_TEMPLATE_PATH)
    docx_bytes = fill_food_test_report_docx_bytes(
        _sample(),
        _header(),
        _results(),
        generated_by="HF Test",
        authorized_signatory="Dr. Surendra Nashikkar",
        checked_by="Amruta Kulkarni",
    )
    doc = Document(BytesIO(docx_bytes))
    assert len(doc.sections[0].header.tables) == len(ref.sections[0].header.tables)
    header_text = _all_text(doc)
    assert "TEST REPORT" in header_text
    assert "QSF No -7.8.2" in header_text
    body = _body_text(doc)
    assert "HF Test" not in body
    assert "Generated by" not in _footer_text(doc)
    assert "Dr. Surendra Nashikkar" in body
    assert "Director" in body
    assert "Authorized signatory" in body
    assert "For, SLS" in body
    assert "Checked by: Amruta Kulkarni" in body
    assert body.count("Sample submitted by the customer") == 1


def _line_spacing(paragraph) -> tuple[str | None, str | None]:
    p_pr = paragraph._element.find(qn("w:pPr"))
    if p_pr is None:
        return None, None
    spacing = p_pr.find(qn("w:spacing"))
    if spacing is None:
        return None, None
    return spacing.get(qn("w:line")), spacing.get(qn("w:lineRule"))


def _text_run_sizes(paragraph) -> list[float]:
    sizes = []
    for run in paragraph.runs:
        if not (run.text or "").strip() or run.font.size is None:
            continue
        sizes.append(run.font.size.pt)
    return sizes


def test_method_value_font_size_skips_heading_other_columns_and_remark():
    doc = load_template(FOOD_REPORT_TEMPLATE_PATH)
    table = doc.tables[1]
    before = [row.cells[4].text for row in table.rows]
    _set_method_value_font_size(table, 9)

    assert [row.cells[4].text for row in table.rows] == before
    for row in table.rows[:HEADER_ROW_COUNT]:
        assert _text_run_sizes(row.cells[4].paragraphs[0]) == [10]
        assert _line_spacing(row.cells[4].paragraphs[0]) == ("240", "auto")
        assert "Method of Analysis" in row.cells[4].text
    for row in table.rows[HEADER_ROW_COUNT:-1]:
        method_sizes = _text_run_sizes(row.cells[4].paragraphs[0])
        assert method_sizes and set(method_sizes) == {9}
        assert _line_spacing(row.cells[4].paragraphs[0]) == ("240", "auto")
        assert set(_text_run_sizes(row.cells[1].paragraphs[0])) == {10}
        assert set(_text_run_sizes(row.cells[3].paragraphs[0])) == {10}
    remark = table.rows[-1].cells[0].paragraphs[0]
    assert 9 not in _text_run_sizes(remark)
    assert _line_spacing(remark) != ("180", "exact")


def test_fitter_shrinks_method_font_once_then_stops(monkeypatch):
    doc = load_template(FOOD_REPORT_TEMPLATE_PATH)
    counts = iter([2, 1])

    def _pages(_doc):
        return next(counts)

    monkeypatch.setattr(
        "services.test_report_food_docx._docx_pdf_page_count",
        _pages,
    )
    _fit_jaggery_method_column(doc)

    table = doc.tables[1]
    value = table.rows[HEADER_ROW_COUNT].cells[4].paragraphs[0]
    assert _text_run_sizes(table.rows[0].cells[4].paragraphs[0]) == [10]
    assert _line_spacing(table.rows[0].cells[4].paragraphs[0]) == ("240", "auto")
    assert set(_text_run_sizes(value)) == {9}
    assert _line_spacing(value) == ("240", "auto")
    assert _text_run_sizes(table.rows[HEADER_ROW_COUNT].cells[1].paragraphs[0]) == [10]
    try:
        next(counts)
    except StopIteration:
        pass
    else:
        raise AssertionError("fitter counted pages after the report already fit")


def _both_logo_sample() -> tuple[SampleRecord, list[TestResultRow]]:
    sample = _sample(
        report_format="both",
        tests_with_logo_json=json.dumps(["moisture"]),
        tests_without_logo_json=json.dumps(["total_ash"]),
        tests_json=json.dumps(["moisture", "total_ash"]),
    )
    results = _results() + [
        TestResultRow(
            test_key="total_ash",
            test_name="Total Ash",
            method="IS 1288:1959",
            unit="%",
            inputs={},
            result_value="2.10",
            result_numeric=2.1,
        ),
    ]
    return sample, results


def _second_page_method_paragraph(doc: Document) -> Paragraph:
    table = doc.tables[3]
    return table.rows[HEADER_ROW_COUNT].cells[4].paragraphs[0]


def _fill_both_pages(monkeypatch, fit):
    def _pages(_doc):
        raise AssertionError("second page must not be measured")

    monkeypatch.setattr(
        "services.test_report_food_docx._fit_jaggery_method_column",
        fit,
    )
    monkeypatch.setattr(
        "services.test_report_food_docx._docx_pdf_page_count",
        _pages,
    )
    sample, results = _both_logo_sample()
    docx_bytes = fill_food_test_report_docx_bytes(sample, _header(), results)
    return Document(BytesIO(docx_bytes))


def test_second_page_copies_first_method_size_without_measuring(monkeypatch):
    calls = []

    def _fit(doc):
        calls.append(doc)
        _set_method_value_font_size(doc.tables[1], 8)

    doc = _fill_both_pages(monkeypatch, _fit)
    value = _second_page_method_paragraph(doc)
    assert len(calls) == 1
    assert set(_text_run_sizes(value)) == {8}
    assert _line_spacing(value) == ("240", "auto")
    assert _text_run_sizes(doc.tables[3].rows[0].cells[4].paragraphs[0]) == [10]
    assert "IS 1288:1959" in value.text


def _value_beside(doc: Document, label: str) -> str:
    want = " ".join(label.split()).casefold().rstrip(".")
    for row in doc.tables[0].rows:
        cells = row.cells
        if len(cells) < 2:
            continue
        text = " ".join((cells[0].text or "").split()).casefold().rstrip(".")
        if text == want and cells[1]._tc is not cells[0]._tc:
            return (cells[1].text or "").strip()
        if len(cells) >= 4:
            text = " ".join((cells[2].text or "").split()).casefold().rstrip(".")
            if text == want and cells[3]._tc is not cells[2]._tc:
                return (cells[3].text or "").strip()
    raise AssertionError(label)


def _row_after(doc: Document, label: str) -> str:
    want = " ".join(label.split()).casefold()
    rows = doc.tables[0].rows
    for index, row in enumerate(rows):
        text = " ".join((row.cells[0].text or "").split()).casefold()
        if text == want and index + 1 < len(rows):
            return " ".join((rows[index + 1].cells[0].text or "").split()).casefold()
    raise AssertionError(label)


def test_food_sampling_and_tests_processed_cell():
    docx_bytes = fill_food_test_report_docx_bytes(
        _sample(sample_drawn_by="Customer", sampling_by_lab=True),
        _header(),
        _results(),
    )
    doc = Document(BytesIO(docx_bytes))
    assert _value_beside(doc, "Sample Drawn By") == "Customer"
    assert _value_beside(doc, "Sampling Done by") == "Laboratory Representative"
    assert _value_beside(doc, "Tests processed") == "As per customer request"
    assert _row_after(doc, "Tests processed") == "appearance"

    docx_bytes = fill_food_test_report_docx_bytes(
        _sample(),
        _header(),
        _results(),
        tests_processed="As per FSSAI",
    )
    doc = Document(BytesIO(docx_bytes))
    assert _value_beside(doc, "Tests processed") == "As per FSSAI"
    assert _row_after(doc, "Tests processed") == "appearance"
    assert _value_beside(doc, "Sample Drawn By") == "Customer"
    assert _value_beside(doc, "Sampling Done by") == "--"


def test_second_page_matches_first_when_first_page_fits(monkeypatch):
    calls = []

    def _fit(doc):
        calls.append(doc)

    doc = _fill_both_pages(monkeypatch, _fit)
    value = _second_page_method_paragraph(doc)
    first = doc.tables[1].rows[HEADER_ROW_COUNT].cells[4].paragraphs[0]
    assert len(calls) == 1
    assert set(_text_run_sizes(first)) == {9}
    assert set(_text_run_sizes(value)) == set(_text_run_sizes(first))
    assert _line_spacing(value) == ("240", "auto")
