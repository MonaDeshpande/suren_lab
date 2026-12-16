"""Unit tests for water final report DOCX generation."""

from __future__ import annotations

import io
import json
import zipfile
from datetime import date
from pathlib import Path

import pytest
from docx import Document

from docx.oxml.ns import qn

from services.document_templates import (
    WATER_FINAL_REPORT_TEMPLATE_PATH,
    water_final_report_template_path,
)
from services.docx_layout import read_table_grid_column_widths
from services.protocol_store import ProtocolHeader, TestResultRow
from services.samples import SampleRecord, water_report_keys
from services.test_report_water_docx import (
    WATER_REPORT_TEMPLATE_PATH,
    WaterReportFillOptions,
    fill_water_test_report_docx_bytes,
)
from services.water_report_catalog import (
    WATER_REPORT_LIMITS,
    WaterReportLimits,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def _sample(**overrides) -> SampleRecord:
    base = dict(
        id=1,
        request_id=1,
        sample_code="SLS-260721-0002",
        sr_no=1,
        sample_name="Potable Water",
        batch_code="---",
        quantity="1 lit",
        parameters="Drinking Water",
        tests_to_perform="",
        status="pending",
        analyst_remarks="",
        created_at=None,
        expires_at=None,
        category="water",
        tests_json=json.dumps(
            [
                "ph",
                "tds",
                "chlorides",
                "total_alkalinity",
                "conductivity",
                "total_hardness",
                "calcium_ca",
                "calcium_caco3",
                "magnesium",
                "odor",
                "turbidity",
            ]
        ),
        lab_code="SLS/26/638/01",
        customer_name="Test Customer",
        customer_address="Pune",
        report_format="with_logo",
        tests_with_logo_json="",
        tests_without_logo_json="",
    )
    base.update(overrides)
    return SampleRecord(**base)


def _header() -> ProtocolHeader:
    return ProtocolHeader(
        sample_id=1,
        protocol_no="P-001",
        issued_to="Analyst",
        issued_by="Reception",
        sample_received_on=date(2026, 7, 27),
        date_of_analysis=date(2026, 7, 30),
        appearance_text="Colorless transparent liquid",
    )


def _cell_text(cell) -> str:
    return "\n".join(p.text for p in cell.paragraphs).strip()


def _values_beside_label(doc: Document, label: str) -> list[str]:
    want = " ".join(label.split()).casefold()
    found: list[str] = []
    for table in doc.tables:
        for row in table.rows:
            cells = []
            seen: set[int] = set()
            for cell in row.cells:
                marker = id(cell._tc)
                if marker in seen:
                    continue
                seen.add(marker)
                cells.append(cell)
            for index, cell in enumerate(cells[:-1]):
                text = " ".join((cell.text or "").split()).casefold()
                if text == want:
                    found.append(_cell_text(cells[index + 1]))
    return found


def _row_tr_height_twips(row) -> str | None:
    tr_pr = row._tr.find(qn("w:trPr"))
    if tr_pr is None:
        return None
    tr_h = tr_pr.find(qn("w:trHeight"))
    if tr_h is None:
        return None
    return tr_h.get(qn("w:val")) or tr_h.get(qn("w:h"))


def _footer_all_text(doc: Document, section_index: int = 0) -> str:
    footer = doc.sections[section_index].footer
    parts = [p.text for p in footer.paragraphs]
    for table in footer.tables:
        for row in table.rows:
            for cell in row.cells:
                parts.append(cell.text)
    return "\n".join(parts)


def test_water_final_report_template_path():
    assert WATER_FINAL_REPORT_TEMPLATE_PATH.exists()
    assert water_final_report_template_path() == WATER_FINAL_REPORT_TEMPLATE_PATH


def _uses_unified_water_template() -> bool:
    return (
        WATER_REPORT_TEMPLATE_PATH.resolve()
        == WATER_FINAL_REPORT_TEMPLATE_PATH.resolve()
    )


@pytest.mark.skipif(
    not WATER_REPORT_TEMPLATE_PATH.exists(),
    reason="Water test report template missing",
)
class TestWaterReportDocx:
    def test_calcium_caco3_excluded_from_report_keys(self):
        keys = water_report_keys(_sample())
        assert "calcium_caco3" not in keys
        assert "calcium_ca" in keys

    def test_generates_docx_with_chemical_result(self):
        ref = Document(str(WATER_FINAL_REPORT_TEMPLATE_PATH))
        template_method = _cell_text(ref.tables[1].rows[3].cells[5])
        results = [
            TestResultRow(
                test_key="ph",
                test_name="pH",
                method="IS 3025 : Part 11",
                unit="",
                inputs={},
                result_value="7.320",
                result_numeric=7.32,
            )
        ]
        out = fill_water_test_report_docx_bytes(_sample(), _header(), results)
        doc = Document(io.BytesIO(out))
        chem_table = doc.tables[1]
        assert "07.32" in _cell_text(chem_table.rows[3].cells[2])
        assert 'w:val="yellow"' not in chem_table.rows[3].cells[2]._tc.xml
        assert WATER_REPORT_LIMITS["ph"].desirable in _cell_text(
            chem_table.rows[3].cells[3]
        )
        if _uses_unified_water_template():
            assert template_method.strip() in _cell_text(chem_table.rows[3].cells[5])
            assert "IS 3025 : Part 11" not in _cell_text(chem_table.rows[3].cells[5])

    def test_limit_overrides_update_desirable_permissible_only(self):
        if not _uses_unified_water_template():
            pytest.skip("Unified water template only")
        ref = Document(str(WATER_FINAL_REPORT_TEMPLATE_PATH))
        template_desirable = _cell_text(ref.tables[1].rows[4].cells[3])
        results = [
            TestResultRow(
                test_key="tds",
                test_name="TDS",
                method="",
                unit="mg/l",
                inputs={},
                result_value="120",
                result_numeric=120.0,
            )
        ]
        opts = WaterReportFillOptions(
            limit_overrides={
                "tds": WaterReportLimits(
                    desirable="Custom desirable",
                    permissible="Custom permissible",
                )
            }
        )
        out = fill_water_test_report_docx_bytes(
            _sample(), _header(), results, opts=opts
        )
        doc = Document(io.BytesIO(out))
        row = doc.tables[1].rows[4]
        assert "Custom desirable" in _cell_text(row.cells[3])
        assert "Custom permissible" in _cell_text(row.cells[4])
        assert template_desirable.strip() not in _cell_text(row.cells[3])

    def test_micro_rows_filled_from_protocol(self):
        ref_name = ""
        if _uses_unified_water_template():
            ref = Document(str(WATER_FINAL_REPORT_TEMPLATE_PATH))
            ref_name = _cell_text(ref.tables[4].rows[2].cells[1])
        results = [
            TestResultRow(
                test_key="water_total_coliform",
                test_name="Total Coliform",
                method="",
                unit="",
                inputs={"result_obs": "absent"},
                result_value="absent",
                result_numeric=None,
            ),
            TestResultRow(
                test_key="water_e_coli",
                test_name="E. coli",
                method="",
                unit="",
                inputs={"result_obs": "present"},
                result_value="present",
                result_numeric=None,
            ),
        ]
        out = fill_water_test_report_docx_bytes(_sample(), _header(), results)
        doc = Document(io.BytesIO(out))
        micro_table = doc.tables[4]
        assert _cell_text(micro_table.rows[2].cells[2]) == "Absent"
        assert _cell_text(micro_table.rows[3].cells[2]) == "Present"
        if _uses_unified_water_template() and ref_name:
            assert _cell_text(micro_table.rows[2].cells[1]) == ref_name.strip()

    def test_footer_static_one_of_one(self):
        out = fill_water_test_report_docx_bytes(_sample(), _header(), [])
        doc = Document(io.BytesIO(out))
        body = "\n".join(p.text for p in doc.paragraphs)
        assert "1 of 2" not in body
        assert "2 of 2" not in body
        assert "Page 1 of 1" not in body
        assert "generated by" not in _footer_all_text(doc).lower()
        assert not doc.sections[0].footer._element.findall(".//" + qn("w:instrText"))

    def test_ulr_hidden_without_logo(self):
        opts = WaterReportFillOptions(ulr_no="TC1611826000063801F")
        out = fill_water_test_report_docx_bytes(
            _sample(), _header(), [], opts=opts, with_logo=False
        )
        doc = Document(io.BytesIO(out))
        first = doc.paragraphs[0].text
        assert "TC1611826000063801F" not in first
        assert "ULR No" not in first

    def test_ulr_shown_with_logo(self):
        opts = WaterReportFillOptions(ulr_no="TC1611826000063801F")
        out = fill_water_test_report_docx_bytes(
            _sample(), _header(), [], opts=opts, with_logo=True
        )
        doc = Document(io.BytesIO(out))
        assert "TC1611826000063801F" in doc.paragraphs[0].text

    def test_two_sections_after_fill(self):
        out = fill_water_test_report_docx_bytes(_sample(), _header(), [])
        doc = Document(io.BytesIO(out))
        assert len(doc.sections) == 1

    def test_water_body_tables_match_reference_row_heights(self):
        ref = Document(str(WATER_FINAL_REPORT_TEMPLATE_PATH))
        results = [
            TestResultRow(
                test_key="ph",
                test_name="pH",
                method="IS 3025",
                unit="",
                inputs={},
                result_value="7.0",
                result_numeric=7.0,
            ),
            TestResultRow(
                test_key="tds",
                test_name="TDS",
                method="",
                unit="mg/l",
                inputs={},
                result_value="120",
                result_numeric=120.0,
            ),
        ]
        out = fill_water_test_report_docx_bytes(_sample(), _header(), results)
        doc = Document(io.BytesIO(out))
        for table_idx in range(min(5, len(ref.tables), len(doc.tables))):
            ref_table = ref.tables[table_idx]
            out_table = doc.tables[table_idx]
            customer = "customer name" in (out_table.rows[0].cells[0].text or "").lower()
            extra = 1 if customer else 0
            assert len(out_table.rows) == len(ref_table.rows) + extra
            pairs = (
                [(i, i) for i in range(5)]
                + [(i + extra, i) for i in range(5, len(ref_table.rows))]
                if extra
                else [(i, i) for i in range(len(ref_table.rows))]
            )
            for out_i, ref_i in pairs:
                assert _row_tr_height_twips(out_table.rows[out_i]) == _row_tr_height_twips(
                    ref_table.rows[ref_i]
                ), f"table {table_idx} row {out_i} height mismatch"

    def test_water_body_tables_unchanged_label_cells(self):
        ref = Document(str(WATER_FINAL_REPORT_TEMPLATE_PATH))
        ref_chem = ref.tables[1]
        template_name = _cell_text(ref_chem.rows[3].cells[1])
        template_method = _cell_text(ref_chem.rows[3].cells[5])
        results = [
            TestResultRow(
                test_key="ph",
                test_name="pH",
                method="IS 3025 : Part 11",
                unit="",
                inputs={},
                result_value="7.320",
                result_numeric=7.32,
            )
        ]
        out = fill_water_test_report_docx_bytes(_sample(), _header(), results)
        doc = Document(io.BytesIO(out))
        chem = doc.tables[1]
        assert _cell_text(chem.rows[3].cells[1]) == template_name
        assert _cell_text(chem.rows[3].cells[5]) == template_method
        assert "IS 3025 : Part 11" not in _cell_text(chem.rows[3].cells[5])

    def test_water_footer_not_cleared(self):
        out = fill_water_test_report_docx_bytes(
            _sample(),
            _header(),
            [],
            opts=WaterReportFillOptions(generated_by="Layout Test"),
        )
        doc = Document(io.BytesIO(out))
        body = "\n".join(p.text for p in doc.paragraphs)
        assert "CHEMICAL TEST REPORT" in body
        assert "Checked by:" in body
        assert "Layout Test" not in _footer_all_text(doc)
        assert "generated by" not in _footer_all_text(doc).lower()

    def test_report_number_stays_on_date_line(self):
        number = "SLS/26/1008/01/01"
        out = fill_water_test_report_docx_bytes(
            _sample(),
            _header(),
            [],
            opts=WaterReportFillOptions(
                report_no_chemical=number,
                report_no_micro=number,
            ),
        )
        doc = Document(io.BytesIO(out))
        headers = [
            paragraph
            for paragraph in doc.paragraphs
            if "Date:" in (paragraph.text or "") and "Report No" in (paragraph.text or "")
        ]
        assert len(headers) == 2
        for paragraph in headers:
            text = paragraph.text or ""
            assert "30/07/2026" in text
            assert number in text
            assert text.count("\t") == 1
            assert "          " not in text
            tabs = paragraph._element.find(qn("w:pPr")).find(qn("w:tabs"))
            assert tabs is not None
            tab = tabs.find(qn("w:tab"))
            assert tab is not None
            assert (tab.get(qn("w:val")) or "") == "right"

    def test_disclaimer_highlight_removed(self):
        out = fill_water_test_report_docx_bytes(_sample(), _header(), [])
        xml_parts: list[str] = []
        with zipfile.ZipFile(io.BytesIO(out)) as package:
            for name in package.namelist():
                if name.endswith(".xml"):
                    xml_parts.append(package.read(name).decode("utf-8"))
        blob = "\n".join(xml_parts)
        assert "Sample submitted by the customer in their own container." in blob
        assert (
            "Above analysis result is valid only for specific sample as stated above"
            in blob
        )
        assert 'w:val="yellow"' not in blob

    @pytest.mark.parametrize(
        ("sampling_by_lab", "drawn_by", "done_by_lab"),
        [
            (True, "--", "Laboratory Representative"),
            (False, "Customer", "--"),
            (None, "--", "--"),
        ],
    )
    def test_sampling_fields_follow_reception(
        self, sampling_by_lab, drawn_by, done_by_lab
    ):
        out = fill_water_test_report_docx_bytes(
            _sample(sampling_by_lab=sampling_by_lab),
            _header(),
            [],
        )
        doc = Document(io.BytesIO(out))
        drawn = _values_beside_label(doc, "Sample Drawn By")
        done = _values_beside_label(doc, "Sampling Done Lab")
        assert drawn == [drawn_by, drawn_by]
        assert done == [done_by_lab, done_by_lab]

    def test_appearance_and_customer_info_filled(self):
        opts = WaterReportFillOptions(
            condition_of_sample="Packed in plastic container",
            customer_sample_id="Drinking Water",
        )
        out = fill_water_test_report_docx_bytes(
            _sample(), _header(), [], opts=opts
        )
        doc = Document(io.BytesIO(out))
        info = doc.tables[0]
        assert "Test Customer, Pune" in _cell_text(info.rows[0].cells[1])
        assert "Drinking Water" in _cell_text(info.rows[1].cells[1])
        assert "27/07/2026" in _cell_text(info.rows[2].cells[3])
        assert "Packed in plastic container" in _cell_text(info.rows[4].cells[1])
        assert "30/07/2026" in _cell_text(info.rows[4].cells[3])
        assert "Colorless transparent liquid" in _cell_text(info.rows[6].cells[1])
        assert _values_beside_label(doc, "Tests processed") == [
            "As per customer request",
            "As per customer request",
        ]
        assert _cell_text(info.rows[5].cells[0]) == "Tests processed"

    def test_tests_processed_override_stays_in_the_same_row(self):
        opts = WaterReportFillOptions(
            tests_processed="IS 10500",
            customer_request="As per IS 10500",
        )
        out = fill_water_test_report_docx_bytes(_sample(), _header(), [], opts=opts)
        doc = Document(io.BytesIO(out))
        assert _values_beside_label(doc, "Tests processed") == ["IS 10500", "IS 10500"]
        assert _cell_text(doc.tables[0].rows[6].cells[0]) != "As per IS 10500"

    def test_physical_section_fills_odor(self):
        results = [
            TestResultRow(
                test_key="odor",
                test_name="Odor",
                method="IS 3025 : Part 5",
                unit="",
                inputs={},
                result_value="Agreeable",
                result_numeric=None,
            )
        ]
        out = fill_water_test_report_docx_bytes(_sample(), _header(), results)
        doc = Document(io.BytesIO(out))
        physical = doc.tables[3]
        assert "Agreeable" in _cell_text(physical.rows[3].cells[2])

    def test_chem_and_micro_report_no_match_sample_code(self):
        out = fill_water_test_report_docx_bytes(_sample(), _header(), [])
        doc = Document(io.BytesIO(out))
        joined = "\n".join(p.text for p in doc.paragraphs)
        expected = _sample().sample_code
        assert expected in joined
        assert f"{_sample().lab_code}/02" not in joined

    def test_chemical_table_grid_locked_after_fill(self):
        if not _uses_unified_water_template():
            pytest.skip("Unified water template only")
        ref = Document(str(WATER_FINAL_REPORT_TEMPLATE_PATH))
        ref_widths = read_table_grid_column_widths(ref.tables[1])
        results = [
            TestResultRow(
                test_key="ph",
                test_name="pH",
                method="",
                unit="",
                inputs={},
                result_value="7.0",
                result_numeric=7.0,
            )
        ]
        out = fill_water_test_report_docx_bytes(_sample(), _header(), results)
        doc = Document(io.BytesIO(out))
        assert read_table_grid_column_widths(doc.tables[1]) == ref_widths

    def test_filled_report_matches_reference_layout(self):
        ref = Document(str(WATER_FINAL_REPORT_TEMPLATE_PATH))
        results = [
            TestResultRow(
                test_key="ph",
                test_name="pH",
                method="",
                unit="",
                inputs={},
                result_value="7.32",
                result_numeric=7.32,
            )
        ]
        out = fill_water_test_report_docx_bytes(
            _sample(),
            _header(),
            results,
            opts=WaterReportFillOptions(
                authorized_signatory="Analyst1 Analyst1",
                generated_by="Layout Test",
            ),
        )
        doc = Document(io.BytesIO(out))
        body = "\n".join(p.text for p in doc.paragraphs)
        assert "CHEMICAL TEST REPORT" in body
        assert "Analyst1 Analyst1" in body
        assert "Checked by:" in body
        assert "7.320" not in _cell_text(doc.tables[1].rows[4].cells[2])
        assert read_table_grid_column_widths(doc.tables[1]) == (
            read_table_grid_column_widths(ref.tables[1])
        )
        ph_row = doc.tables[1].rows[3]
        ref_ph = ref.tables[1].rows[3]
        assert _row_tr_height_twips(ph_row) == _row_tr_height_twips(ref_ph)
        height = ph_row._tr.find(qn("w:trPr")).find(qn("w:trHeight"))
        assert height.get(qn("w:hRule")) == "atLeast"
        assert "1 of 2" not in body
        assert "2 of 2" not in body
        assert "Page 1 of 1" not in body
        result_run = ph_row.cells[2].paragraphs[0].runs[0]
        sz = result_run._r.find(qn("w:rPr")).find(qn("w:sz"))
        assert sz.get(qn("w:val")) == "20"
        assert "generated by" not in _footer_all_text(doc).lower()

    def test_physical_banner_does_not_receive_ph_values(self):
        results = [
            TestResultRow(
                test_key="ph",
                test_name="pH",
                method="",
                unit="",
                inputs={},
                result_value="6.85",
                result_numeric=6.85,
            )
        ]
        doc = Document(
            io.BytesIO(
                fill_water_test_report_docx_bytes(_sample(), _header(), results)
            )
        )
        physical = doc.tables[3].rows[2]
        banner = " ".join(_cell_text(cell) for cell in physical.cells)
        assert "Physical Test" in banner
        assert "6.85" not in banner
        assert "6.5" not in banner
        ph_row = " ".join(_cell_text(cell) for cell in doc.tables[1].rows[3].cells)
        assert "6.85" in ph_row
        assert "6.5 - 8.5" in ph_row
