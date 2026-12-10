"""Filled Review of Request: yellow sample data, blank red cells, one row per test."""

from __future__ import annotations

from datetime import date
from io import BytesIO

from docx import Document
from docx.oxml.ns import qn
from docx.shared import Pt

from services.customers import Customer
from services.requests import SampleRow, TestRequestData
from services.review_request_docx import (
    fill_review_request_bytes,
    yes_no_checkbox_line,
)


def _request(samples: list[SampleRow]) -> TestRequestData:
    return TestRequestData(
        customer=Customer(
            customer_name="ABC Foods",
            address="1 Lab Road",
            contact_person="Ravi",
            contact_number="9876543210",
            email="ravi@example.com",
            gst_number="27AAAAA0000A1Z5",
        ),
        request_date=date(2026, 7, 30),
        lab_code="LAB/CTR/26/001",
        sampling_by_lab=True,
        samples=samples,
    )


def _sample(**overrides) -> SampleRow:
    base = dict(
        sr_no=1,
        sample_name="sauce",
        batch_code="B1",
        quantity="100 g",
        category="food",
        test_keys=["moisture", "protein"],
        chosen_parameters={"protein": "Crude protein"},
        chosen_methods={"moisture": "Oven"},
        appearance="Clear liquid",
        mfg_date=date(2026, 1, 2),
        best_before=date(2026, 12, 1),
        sampling_date=date(2026, 7, 1),
        sampling_location="Plant gate",
        sampling_method="Grab",
        sample_drawn_by="Ravi",
        sampling_by_lab=True,
        verify_review_date=date(2026, 7, 17),
        verify_sample_condition="Ambient",
        verify_qty_checked=True,
        verify_chemical_available=False,
        verify_methods_available=None,
        verify_methods_informed=True,
        verify_tat_informed=False,
        verify_ready_to_issue=None,
    )
    base.update(overrides)
    return SampleRow(**base)


def _open(data: TestRequestData) -> Document:
    return Document(BytesIO(fill_review_request_bytes(data)))


def _table_containing(doc: Document, needle: str):
    for table in doc.tables:
        blob = " ".join(cell.text for row in table.rows for cell in row.cells)
        if needle in blob:
            return table
    raise AssertionError(f"missing table {needle}")


def _highlights(doc: Document) -> list[str]:
    found: list[str] = []
    for table in doc.tables:
        seen: set[int] = set()
        for row in table.rows:
            for cell in row.cells:
                if id(cell._tc) in seen:
                    continue
                seen.add(id(cell._tc))
                for paragraph in cell.paragraphs:
                    for run in paragraph.runs:
                        r_pr = run._r.find(qn("w:rPr"))
                        if r_pr is None:
                            continue
                        highlight = r_pr.find(qn("w:highlight"))
                        if highlight is not None:
                            found.append(f"{highlight.get(qn('w:val'))}:{run.text}")
    return found


def _test_data_rows(doc: Document) -> list:
    table = _table_containing(doc, "Department Name")
    header = None
    for index, row in enumerate(table.rows):
        if row.cells[0].text.strip().startswith("Sr"):
            header = index
            break
    assert header is not None
    return list(table.rows[header + 1 :])


def test_yellow_fields_filled_and_red_fields_blank():
    doc = _open(_request([_sample()]))
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "REVIEW FOR SAUCE" in text
    title = next(p for p in doc.paragraphs if p.text.startswith("REVIEW FOR"))
    assert title.runs[0].bold is True
    assert title.runs[0].font.size == Pt(13)
    assert "jj" not in text

    sample_table = _table_containing(doc, "Sample Name")
    blob = "\n".join(cell.text for row in sample_table.rows for cell in row.cells)
    assert "sauce" in blob
    assert "LAB/CTR/26/001" in blob
    assert "30-07-2026" in blob
    assert "B1" in blob
    assert "ABC Foods" in blob
    assert "1 Lab Road" in blob
    assert "Ambient" in blob
    assert "17-07-2026" in blob
    assert "100 g" in blob
    assert "Ravi" in blob
    assert "02-01-2026" in blob
    assert "01-12-2026" in blob
    assert "Clear liquid" in blob
    assert "01-07-2026" in blob
    assert "Yes" in blob
    assert "Plant gate" in blob
    assert "Grab" in blob

    rows = _test_data_rows(doc)
    assert len(rows) == 2
    assert rows[0].cells[0].text == "1"
    assert rows[0].cells[1].text == "Moisture"
    assert rows[0].cells[2].text == "Oven"
    assert rows[0].cells[3].text.strip() == ""
    assert rows[1].cells[1].text == "Protein"
    assert rows[1].cells[2].text == "IS 7219"
    assert rows[1].cells[3].text.strip() == ""
    assert "Department Name: Instrument Section-1" in "\n".join(
        cell.text for cell in _table_containing(doc, "Department Name").rows[0].cells
    )

    checks = _table_containing(doc, "Checked for the sample quantity")
    answers = [row.cells[1].text for row in checks.rows]
    assert answers[0] == yes_no_checkbox_line(True)
    assert answers[1] == yes_no_checkbox_line(False)
    assert answers[2] == yes_no_checkbox_line(None)
    assert answers[3] == yes_no_checkbox_line(True)
    assert answers[4] == yes_no_checkbox_line(False)
    assert answers[5] == yes_no_checkbox_line(None)
    assert _highlights(doc) == []


def test_client_sampling_prints_dashes():
    doc = _open(
        _request(
            [
                _sample(
                    sampling_by_lab=False,
                    sampling_date=date(2026, 7, 1),
                    sampling_location="Plant gate",
                    sampling_method="Grab",
                )
            ]
        )
    )
    sample_table = _table_containing(doc, "Sample Name")
    values: dict[str, str] = {}
    for row in sample_table.rows:
        cells = row.cells
        values[cells[0].text.strip()] = cells[1].text.strip()
        if len(cells) > 3:
            values[cells[2].text.strip()] = cells[3].text.strip()
    assert values["Date Sampling"] == "--"
    assert values["Location of Sampling"] == "--"
    assert values["Sampling Method"] == "--"
    assert values["Sampling Done by Laboratory"] == "No"


def test_test_table_row_count_matches_tests():
    keys = ["moisture", "protein", "total_fat", "total_ash_wet", "crude_fibre"]
    doc = _open(_request([_sample(test_keys=keys, chosen_parameters={}, chosen_methods={})]))
    assert len(_test_data_rows(doc)) == 5
    assert [row.cells[0].text for row in _test_data_rows(doc)] == ["1", "2", "3", "4", "5"]
    assert all(row.cells[3].text.strip() == "" for row in _test_data_rows(doc))


def test_review_includes_with_logo_tests_only():
    doc = _open(
        _request(
            [
                _sample(
                    test_keys=["moisture", "protein"],
                    tests_with_logo=["moisture"],
                    tests_without_logo=["protein"],
                    chosen_parameters={},
                    chosen_methods={},
                )
            ]
        )
    )
    rows = _test_data_rows(doc)
    assert [row.cells[1].text for row in rows] == ["Moisture"]


def test_remark_prints_only_when_reception_entered_one():
    doc = _open(
        _request(
            [
                _sample(
                    chosen_remarks={"moisture": "Slightly sticky"},
                    named_pending_tests=[
                        {"name": "Custom sugar", "method": "HPLC", "remark": "Check colour"},
                    ],
                )
            ]
        )
    )
    rows = _test_data_rows(doc)
    assert len(rows) == 3
    assert rows[0].cells[1].text == "Moisture"
    assert rows[0].cells[3].text == "Slightly sticky"
    assert rows[1].cells[1].text == "Protein"
    assert rows[1].cells[3].text.strip() == ""
    assert rows[2].cells[1].text == "Custom sugar"
    assert rows[2].cells[2].text == "HPLC"
    assert rows[2].cells[3].text == "Check colour"


def test_water_form_keeps_thirteen_tests_without_a_trailing_blank_page():
    from services.protocols.test_catalog import CATEGORY_WATER, default_test_keys_for_category

    doc = _open(
        _request(
            [
                _sample(
                    sample_name="Drinking Water",
                    category=CATEGORY_WATER,
                    test_keys=default_test_keys_for_category(CATEGORY_WATER),
                    chosen_parameters={},
                    chosen_methods={},
                )
            ]
        )
    )
    rows = _test_data_rows(doc)
    assert len(rows) == 13
    assert rows[0].cells[1].text.startswith("pH")
    assert rows[-1].cells[1].text == "E. coli"
    body = doc.element.body
    sect = body.find(qn("w:sectPr"))
    last = sect.getprevious() if sect is not None else body[-1]
    last_text = "".join((node.text or "") for node in last.iter(qn("w:t"))).strip()
    assert last_text
    hard_breaks = 0
    for paragraph in body.iter(qn("w:p")):
        for br in paragraph.findall(".//" + qn("w:br")):
            if br.get(qn("w:type")) == "page":
                hard_breaks += 1
    assert hard_breaks == 0
    height = rows[0]._tr.find(qn("w:trPr")).find(qn("w:trHeight"))
    assert height.get(qn("w:val")) == "240"
    assert height.get(qn("w:hRule")) == "exact"
    signature = _table_containing(doc, "Prepared by")
    approved = signature.rows[-1]._tr.find(qn("w:trPr")).find(qn("w:trHeight"))
    assert approved.get(qn("w:val")) == "240"
    assert approved.get(qn("w:hRule")) == "exact"
    assert "Reviewed & Issued by:" in signature.rows[1].cells[0].text
    assert "Approved by:" in signature.rows[2].cells[0].text

    short = _open(_request([_sample()]))
    short_height = _test_data_rows(short)[0]._tr.find(qn("w:trPr")).find(qn("w:trHeight"))
    assert short_height.get(qn("w:val")) == "320"


def test_one_form_per_sample():
    second = _sample(sr_no=2, sample_name="pickle", test_keys=["moisture"])
    doc = _open(_request([_sample(), second]))
    titles = [p.text for p in doc.paragraphs if p.text.startswith("REVIEW FOR")]
    assert titles == ["REVIEW FOR SAUCE", "REVIEW FOR PICKLE"]
    hard_breaks = 0
    page_before = 0
    for paragraph in doc.element.body.iter(qn("w:p")):
        for br in paragraph.findall(".//" + qn("w:br")):
            if br.get(qn("w:type")) == "page":
                hard_breaks += 1
        properties = paragraph.find(qn("w:pPr"))
        if properties is not None and properties.find(qn("w:pageBreakBefore")) is not None:
            page_before += 1
    assert hard_breaks == 0
    assert page_before == 1
