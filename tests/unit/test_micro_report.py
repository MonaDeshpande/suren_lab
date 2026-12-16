"""Unit tests for Micro category catalog and final report DOCX."""

from __future__ import annotations

import json
from datetime import date

from docx import Document
from docx.oxml.ns import qn

from services.micro_report_catalog import (
    MICRO_REPORT_SPECS,
    micro_report_keys_ordered,
    spec_for_key,
)
from services.protocol_store import ProtocolHeader, TestResultRow
from services.protocols.test_catalog import (
    CATEGORY_MICRO,
    MICRO_TEST_KEYS,
    SAMPLE_CATEGORIES,
    TEST_CATALOG,
    catalog_keys_for_category,
    default_test_keys_for_category,
    get_test,
    normalize_category,
)
from services.samples import SampleRecord
from services.document_templates import (
    MICRO_FINAL_REPORT_TEMPLATE_PATH,
    micro_final_report_template_path,
)
from services.docx_layout import read_table_grid_column_widths
from services.test_report_micro_docx import (
    MicroReportFillOptions,
    fill_micro_test_report_docx_bytes,
)
from services.test_report_pdf import generate_final_report


def _document_text(doc: Document) -> str:
    parts = [p.text for p in doc.paragraphs]
    for section in doc.sections:
        for part in (section.header, section.footer):
            parts.extend(p.text for p in part.paragraphs)
            for table in part.tables:
                for row in table.rows:
                    parts.extend(cell.text for cell in row.cells)
    for table in doc.tables:
        for row in table.rows:
            parts.extend(cell.text for cell in row.cells)
    return "\n".join(parts)


def _paragraph_spacing(paragraph, name: str) -> str | None:
    p_pr = paragraph._element.find(qn("w:pPr"))
    spacing = p_pr.find(qn("w:spacing")) if p_pr is not None else None
    if spacing is None:
        return None
    return spacing.get(qn(f"w:{name}"))


def _yellow_highlight_count(doc: Document) -> int:
    count = 0
    for highlight in doc.element.findall(".//" + qn("w:highlight")):
        val = (highlight.get(qn("w:val")) or highlight.get("val") or "").lower()
        if val == "yellow":
            count += 1
    return count


def test_micro_category_registered():
    assert CATEGORY_MICRO in SAMPLE_CATEGORIES
    assert SAMPLE_CATEGORIES[CATEGORY_MICRO] == "Micro"
    assert normalize_category("micro") == CATEGORY_MICRO


def test_micro_fixed_panel():
    assert len(MICRO_TEST_KEYS) == 6
    assert catalog_keys_for_category(CATEGORY_MICRO) == MICRO_TEST_KEYS
    assert default_test_keys_for_category(CATEGORY_MICRO) == MICRO_TEST_KEYS
    for key in MICRO_TEST_KEYS:
        test = get_test(key)
        assert CATEGORY_MICRO in test.categories
        assert test.key in TEST_CATALOG
        assert key in MICRO_REPORT_SPECS
        assert spec_for_key(key).limits
        assert spec_for_key(key).method


def test_micro_result_calculator():
    test = get_test("e_coli")
    display, numeric = test.calculate(
        {"result_value": "Absent", "result_unit": "cfu/25g"},
        {},
    )
    assert display == "Absent"
    assert numeric is None


def test_micro_report_keys_ordered():
    assert micro_report_keys_ordered(None) == MICRO_TEST_KEYS
    assert micro_report_keys_ordered({"e_coli", "salmonella"}) == [
        "e_coli",
        "salmonella",
    ]


def _sample(**overrides) -> SampleRecord:
    base = dict(
        id=1,
        request_id=1,
        sample_code="SLS-260704-0001",
        sr_no=1,
        sample_name="Cooked Food: Paneer Gravy",
        batch_code="",
        quantity="250 gm",
        parameters="Paneer Gravy",
        tests_to_perform="",
        status="completed",
        analyst_remarks="",
        created_at=None,
        expires_at=None,
        category="micro",
        tests_json=json.dumps(list(MICRO_TEST_KEYS)),
        lab_code="SLS/26/546/03",
        customer_name="Test Customer",
        customer_address="Pune",
        report_format="with_logo",
        tests_with_logo_json="",
        tests_without_logo_json="",
        sampling_by_lab=False,
    )
    base.update(overrides)
    return SampleRecord(**base)


def _header() -> ProtocolHeader:
    return ProtocolHeader(
        sample_id=1,
        protocol_no="P-MICRO-001",
        issued_to="Analyst",
        issued_by="Reception",
        sample_received_on=date(2026, 7, 4),
        date_of_analysis=date(2026, 7, 9),
        appearance_text="Reddish orange coloured Paneer gravy.",
    )


def test_micro_final_report_template_path():
    assert MICRO_FINAL_REPORT_TEMPLATE_PATH.exists()
    assert micro_final_report_template_path() == MICRO_FINAL_REPORT_TEMPLATE_PATH


def test_fill_micro_report_docx():
    results = [
        TestResultRow(
            test_key="total_plate_count",
            test_name="Total Plate Count",
            method="IS:5402:2018",
            unit="",
            inputs={"result_obs": "3.0 x 10³ cfu/gm"},
            result_value="3.0 x 10³ cfu/gm",
            result_numeric=None,
        ),
        TestResultRow(
            test_key="t_coliform",
            test_name="T.coliform",
            method="IS 5401(Part-2):2018",
            unit="cfu/gm",
            inputs={"result_value": "<1. 0*10^1", "result_unit": "cfu/gm"},
            result_value="<1. 0*10^1",
            result_numeric=None,
        ),
        TestResultRow(
            test_key="e_coli",
            test_name="E. Coli",
            method="IS 5887 (Part - 1 ) : 1976 RA 2018",
            unit="",
            inputs={"result_obs": "Absent"},
            result_value="Absent",
            result_numeric=None,
        ),
    ]
    opts = MicroReportFillOptions(
        report_no="SLS/26/546/03/01",
        report_date=date(2026, 7, 9),
        condition_of_sample="Company packing",
        customer_sample_id="Paneer Gravy",
        generated_by="Reviewer",
    )
    docx_bytes = fill_micro_test_report_docx_bytes(
        _sample(), _header(), results, opts=opts
    )
    assert docx_bytes[:2] == b"PK"
    doc = Document(__import__("io").BytesIO(docx_bytes))
    full_text = _document_text(doc)
    assert "TEST REPORT" in full_text
    assert "7.8.2" in full_text
    assert "SLS/26/546/03/01" in full_text
    assert "Test Customer" in full_text
    assert "Pune" in full_text
    assert "04/07/2026" in full_text
    assert "Cooked Food: Paneer Gravy" in full_text
    assert "250 gm" in full_text
    assert "Company packing" in full_text
    assert "Om Enterprises" not in full_text
    assert "552" not in full_text
    assert _yellow_highlight_count(doc) == 0
    assert len(doc.tables) == 2
    results_table = doc.tables[1]
    assert len(results_table.rows) == 2 + len(MICRO_TEST_KEYS)
    cell_texts = [
        results_table.rows[i].cells[1].text.strip()
        for i in range(2, len(results_table.rows))
    ]
    assert "Total Plate Count" in cell_texts
    assert "E. Coli" in cell_texts
    e_coli_row = next(
        i
        for i in range(2, len(results_table.rows))
        if "E. Coli" in results_table.rows[i].cells[1].text
    )
    assert "Shall be Absent" in results_table.rows[e_coli_row].cells[3].text
    tpc_row = next(
        i
        for i in range(2, len(results_table.rows))
        if "Total Plate Count" in results_table.rows[i].cells[1].text
    )
    result_cell = results_table.rows[tpc_row].cells[2].text
    assert "3.0 x 10³ cfu/gm" in result_cell or "3.0 x 10" in result_cell
    coliform_row = next(
        i
        for i in range(2, len(results_table.rows))
        if "T.coliform" in results_table.rows[i].cells[1].text
        or "T. coliform" in results_table.rows[i].cells[1].text
    )
    coliform_cell = results_table.rows[coliform_row].cells[2].text
    assert "<1.0 x 10" in coliform_cell and "cfu/gm" in coliform_cell
    assert "*" not in coliform_cell and "^" not in coliform_cell
    superscript = "".join(
        run.text
        for paragraph in results_table.rows[coliform_row].cells[2].paragraphs
        for run in paragraph.runs
        if run.font.superscript
    )
    assert superscript == "1" or "10¹" in coliform_cell
    assert "Sample submitted by the customer" in full_text
    body_text = "\n".join(p.text for p in doc.paragraphs)
    assert "Dr. Surendra Nashikkar" in body_text
    assert "Generated by" not in body_text
    assert "Date / time" not in body_text
    _assert_compact_spacing(doc)
    _assert_customer_results_table_gap(doc)
    _assert_signature_gap(doc)


def _row_after_label(doc: Document, label: str) -> str:
    target = " ".join(label.split()).casefold().rstrip(".")
    rows = doc.tables[0].rows
    for index, row in enumerate(rows):
        text = " ".join((row.cells[0].text or "").split()).casefold().rstrip(".")
        if text == target and index + 1 < len(rows):
            return (rows[index + 1].cells[0].text or "").strip()
    raise AssertionError(f"row after label not found: {label}")


def _metadata_value(doc: Document, label: str) -> str:
    target = " ".join(label.split()).casefold().rstrip(".")
    for row in doc.tables[0].rows:
        cells = row.cells
        pairs = [(0, 1)]
        if len(cells) >= 4:
            pairs.append((2, 3))
        for label_index, value_index in pairs:
            if value_index >= len(cells):
                continue
            text = " ".join((cells[label_index].text or "").split()).casefold().rstrip(".")
            if text == target and cells[value_index]._tc is not cells[label_index]._tc:
                return cells[value_index].text.strip()
    raise AssertionError(f"metadata label not found: {label}")


def test_micro_resolve_keeps_reception_parameters():
    from services.requests import SampleRow, _resolve_sample_tests

    sample = SampleRow(
        sr_no=1,
        sample_name="Paneer Gravy",
        category="micro",
        parameters="FSSAI + Sugar",
        test_keys=list(MICRO_TEST_KEYS),
    )
    keys, parameters_display, tests_to_perform, *_rest = _resolve_sample_tests(
        sample, "micro"
    )
    assert keys
    assert parameters_display == "FSSAI + Sugar"
    assert "Total Plate Count" in tests_to_perform
    assert parameters_display != tests_to_perform


def test_micro_tests_processed_uses_customer_request_or_reviewer_text():
    sample = _sample(sample_name="Paneer Gravy", parameters="FSSAI + Sugar")
    docx_bytes = fill_micro_test_report_docx_bytes(sample, _header(), [])
    doc = Document(__import__("io").BytesIO(docx_bytes))
    assert _metadata_value(doc, "Tests processed") == "As per customer request"
    assert _metadata_value(doc, "Customer Sample ID") == "Paneer Gravy"
    assert _row_after_label(doc, "Tests processed").casefold().startswith("appearance")

    opts = MicroReportFillOptions(tests_processed="Custom panel")
    docx_bytes = fill_micro_test_report_docx_bytes(sample, _header(), [], opts=opts)
    doc = Document(__import__("io").BytesIO(docx_bytes))
    assert _metadata_value(doc, "Tests processed") == "Custom panel"
    assert _metadata_value(doc, "Customer Sample ID") == "Paneer Gravy"
    assert _row_after_label(doc, "Tests processed").casefold().startswith("appearance")
    assert _metadata_value(doc, "Sample Drawn By") == "Customer"
    assert _metadata_value(doc, "Sampling Done by") == "--"

    opts = MicroReportFillOptions(
        tests_processed="Custom panel",
        customer_request="As per FSSAI",
    )
    docx_bytes = fill_micro_test_report_docx_bytes(sample, _header(), [], opts=opts)
    doc = Document(__import__("io").BytesIO(docx_bytes))
    assert _metadata_value(doc, "Tests processed") == "Custom panel"
    assert _row_after_label(doc, "Tests processed").casefold() != "as per fssai"


def test_micro_customer_sample_id_is_sample_name_not_test_list():
    test_list = (
        "Total Plate Count, T.coliform, E. Coli, Salmonella, "
        "Staphylococcus aureus, Yeast and Mould"
    )
    sample = _sample(
        sample_name="Paneer Gravy",
        parameters=test_list,
    )
    docx_bytes = fill_micro_test_report_docx_bytes(sample, _header(), [])
    doc = Document(__import__("io").BytesIO(docx_bytes))
    assert _metadata_value(doc, "Customer Sample ID") == "Paneer Gravy"
    assert _metadata_value(doc, "Tests processed") == "As per customer request"
    assert "Total Plate Count" not in _metadata_value(doc, "Tests processed")
    assert _metadata_value(doc, "Customer Sample ID") != _metadata_value(
        doc, "Tests processed"
    )


def _assert_compact_spacing(doc: Document) -> None:
    paragraphs = list(doc.paragraphs)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                paragraphs.extend(cell.paragraphs)
    assert paragraphs
    for paragraph in paragraphs:
        assert _paragraph_spacing(paragraph, "before") == "0"
        assert _paragraph_spacing(paragraph, "after") == "0"


def _paragraphs_between_customer_and_results(doc: Document) -> list:
    """Body paragraphs that sit between the customer-details and results tables."""
    elements = []
    seen_tables = 0
    for child in doc.element.body:
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "tbl":
            seen_tables += 1
            if seen_tables > 1:
                break
            continue
        if tag == "p" and seen_tables == 1:
            elements.append(child)
    by_element = {id(paragraph._element): paragraph for paragraph in doc.paragraphs}
    return [by_element[id(element)] for element in elements]


def _assert_customer_results_table_gap(doc: Document) -> None:
    gap = _paragraphs_between_customer_and_results(doc)
    assert gap
    total = sum(int(_paragraph_spacing(paragraph, "line") or "0") for paragraph in gap)
    assert total >= 240


def _paragraphs_between_results_and_signature(doc: Document) -> list:
    """Empty body paragraphs between the results table and the signature line."""
    elements = []
    seen_tables = 0
    collecting = False
    for child in doc.element.body:
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "tbl":
            seen_tables += 1
            collecting = seen_tables >= 2
            continue
        if not collecting or tag != "p":
            continue
        texts = "".join(node.text or "" for node in child.findall(".//" + qn("w:t")))
        if texts.strip():
            break
        elements.append(child)
    by_element = {id(paragraph._element): paragraph for paragraph in doc.paragraphs}
    return [by_element[id(element)] for element in elements]


def _assert_signature_gap(doc: Document) -> None:
    gap = _paragraphs_between_results_and_signature(doc)
    assert len(gap) >= 1
    for paragraph in gap:
        assert _paragraph_spacing(paragraph, "line") == "240"
        assert (_paragraph_spacing(paragraph, "lineRule") or "auto") == "auto"


def test_micro_report_keeps_all_template_rows_and_grid():
    ref = Document(str(MICRO_FINAL_REPORT_TEMPLATE_PATH))
    ref_widths = read_table_grid_column_widths(ref.tables[1])
    results = [
        TestResultRow(
            test_key="total_plate_count",
            test_name="Total Plate Count",
            method="IS:5402:2018",
            unit="",
            inputs={"result_obs": "10 cfu/g"},
            result_value="10 cfu/g",
            result_numeric=None,
        ),
    ]
    sample = _sample(tests_json=json.dumps(["total_plate_count"]))
    docx_bytes = fill_micro_test_report_docx_bytes(sample, _header(), results)
    doc = Document(__import__("io").BytesIO(docx_bytes))
    results_table = doc.tables[1]
    assert len(results_table.rows) == 8
    salmonella_row = next(
        r
        for r in results_table.rows
        if "Salmonella" in r.cells[1].text
    )
    assert not (salmonella_row.cells[2].text or "").strip()
    assert read_table_grid_column_widths(results_table) == ref_widths


def test_micro_report_reviewer_limits_and_method_overrides():
    results = [
        TestResultRow(
            test_key="e_coli",
            test_name="E. Coli",
            method="IS 5887 (Part - 1 ) : 1976 RA 2018",
            unit="",
            inputs={"result_obs": "Absent"},
            result_value="Absent",
            result_numeric=None,
        ),
    ]
    sample = _sample(tests_json=json.dumps(["e_coli"]))
    opts = MicroReportFillOptions(
        limits_by_test_key={"e_coli": "Reviewer custom limit"},
        method_by_test_key={"e_coli": "Reviewer custom method"},
    )
    docx_bytes = fill_micro_test_report_docx_bytes(sample, _header(), results, opts=opts)
    doc = Document(__import__("io").BytesIO(docx_bytes))
    results_table = doc.tables[1]
    row = next(
        results_table.rows[i]
        for i in range(2, len(results_table.rows))
        if "E. Coli" in results_table.rows[i].cells[1].text
    )
    assert row.cells[3].text.strip() == "Reviewer custom limit"
    assert row.cells[4].text.strip() == "Reviewer custom method"
    assert row.cells[1].text.strip() == "E. Coli"


def test_micro_default_report_no_is_sample_code():
    sample = _sample(sample_code="SLS/26/546/03")
    docx_bytes = fill_micro_test_report_docx_bytes(sample, _header(), [])
    doc = Document(__import__("io").BytesIO(docx_bytes))
    full_text = "\n".join(p.text for p in doc.paragraphs)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                full_text += "\n" + cell.text
    assert "SLS/26/546/03" in full_text
    assert "SLS/26/546/03/01" not in full_text


def test_generate_final_report_routes_micro(monkeypatch):
    """Route Micro → DOCX filler; skip Word→PDF in unit tests (COM hangs on CI)."""
    from services import test_report_micro_docx as micro_mod

    monkeypatch.setattr(
        micro_mod,
        "try_convert_docx_to_pdf",
        lambda _b: None,
    )
    results = [
        TestResultRow(
            test_key="salmonella",
            test_name="Salmonella",
            method=spec_for_key("salmonella").method,
            unit="",
            inputs={"result_obs": "Absent"},
            result_value="Absent",
            result_numeric=None,
        )
    ]
    output = generate_final_report(
        _sample(),
        _header(),
        results,
        generated_by="Reviewer",
        micro_opts=MicroReportFillOptions(condition_of_sample="Sealed"),
    )
    assert output.is_micro is True
    assert output.is_water is False
    assert output.docx_bytes
    assert output.docx_filename.endswith(".docx")
    assert output.pdf_bytes is None
