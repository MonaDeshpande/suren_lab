"""Unit tests for Micro analyst protocol DOCX filler."""

from __future__ import annotations

import json
from datetime import date
from io import BytesIO

import pytest
from docx import Document

from services.micro_protocol_docx import (
    MICRO_PROTOCOL_TEMPLATE,
    fill_micro_protocol_docx_bytes,
    suggest_micro_protocol_filename,
)
from services.protocol_store import ProtocolHeader, TestResultRow
from services.protocols.test_catalog import MICRO_TEST_KEYS
from services.samples import SampleRecord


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
        status="in_progress",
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
        issued_to="Analyst User",
        issued_by="Reception",
        sample_received_on=date(2026, 7, 4),
        date_of_analysis=date(2026, 7, 9),
        appearance_text="",
    )


def _body_flow(doc: Document) -> list[tuple[str, str]]:
    items: list[tuple[str, str]] = []
    for child in doc.element.body:
        tag = child.tag.split("}")[-1]
        if tag not in {"p", "tbl"}:
            continue
        text = "".join(
            (node.text or "") for node in child.iter() if node.tag.endswith("}t")
        ).strip()
        items.append((tag, text.lower()))
    return items


def _part_flow(element) -> list[tuple[str, str]]:
    items: list[tuple[str, str]] = []
    for child in element:
        tag = child.tag.split("}")[-1]
        if tag not in {"p", "tbl"}:
            continue
        text = "".join(
            (node.text or "") for node in child.iter() if node.tag.endswith("}t")
        ).strip()
        items.append((tag, text.lower()))
    return items


def _assert_disclaimer_under_results(doc: Document) -> None:
    """One line under the results, then the disclaimer. Signatures stay in the footer."""
    items = _body_flow(doc)
    results_at = next(
        index
        for index, (kind, text) in enumerate(items)
        if kind == "tbl" and "name of test" in text
    )
    disclaimer_at = next(
        index
        for index, (kind, text) in enumerate(items)
        if kind == "tbl" and "disclaimer" in text
    )
    assert items[results_at + 1 : disclaimer_at] == [("p", "")]
    body_text = " ".join(text for _kind, text in items)
    assert "analyzed by" not in body_text
    assert "prepared" not in body_text


def _assert_signatures_at_footer_bottom(footer) -> None:
    """Analyzed By, one line, then Prepared & Issued by."""
    items = _part_flow(footer._element)
    analyzed_at = next(
        index
        for index, (kind, text) in enumerate(items)
        if kind == "p" and text.startswith("analyzed by")
    )
    prepared_at = next(
        index
        for index, (kind, text) in enumerate(items)
        if kind == "tbl" and "prepared" in text
    )
    between = items[analyzed_at + 1 : prepared_at]
    assert between[-1] == ("p", "")
    assert any(text.startswith("dated signature") for _kind, text in between)
    assert any(text.startswith("name") for _kind, text in between)
    assert "disclaimer" not in " ".join(text for _kind, text in items)


def _identity_values(part) -> tuple[str, str, str]:
    """Protocol no, issued-to, and issued-by from a header part."""
    for table in part.tables:
        if not table.rows or len(table.columns) < 6:
            continue
        row = table.rows[0]
        blob = " ".join(cell.text.lower() for cell in row.cells)
        if "protocol" in blob and "issued" in blob:
            return (
                row.cells[1].text.strip(),
                row.cells[3].text.strip(),
                row.cells[5].text.strip(),
            )
    return "", "", ""


def _table_grid_col_twips(table) -> list[int]:
    from docx.oxml.ns import qn

    grid = table._tbl.tblGrid
    if grid is None:
        return []
    return [
        int(col.get(qn("w:w")))
        for col in grid.findall(qn("w:gridCol"))
        if col.get(qn("w:w"))
    ]


@pytest.mark.skipif(
    not MICRO_PROTOCOL_TEMPLATE.exists(),
    reason="reference/Micro Protocol_template.docx missing",
)
class TestMicroProtocolDocx:
    def test_suggest_filename(self):
        assert suggest_micro_protocol_filename(_sample()) == (
            "Micro_Protocol_SLS-260704-0001.docx"
        )

    def test_fill_scales_results_table_to_letterhead(self):
        doc = Document(
            BytesIO(fill_micro_protocol_docx_bytes(_sample(), _header(), []))
        )
        header_width = sum(
            _table_grid_col_twips(doc.sections[0].header.tables[0])
        )
        assert sum(_table_grid_col_twips(doc.tables[0])) == header_width

    def test_fill_header_and_results_table(self):
        results = [
            TestResultRow(
                test_key="total_plate_count",
                test_name="Total Plate Count",
                method="IS:5402:2018",
                unit="cfu/gm",
                inputs={"result_value": "3.0 * 10^3", "result_unit": "cfu/gm"},
                result_value="3.0 * 10^3",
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
                unit="cfu/25g",
                inputs={"result_value": "Absent", "result_unit": "cfu/25g"},
                result_value="Absent",
                result_numeric=None,
            ),
        ]
        docx_bytes = fill_micro_protocol_docx_bytes(
            _sample(), _header(), results, generated_by="Analyst"
        )
        assert docx_bytes[:2] == b"PK"
        doc = Document(BytesIO(docx_bytes))
        from services.micro_protocol_docx import _micro_header_sample_table

        from tests.unit.test_protocol_flow import _water_section_header_identity

        proto, issued_to, _issued_by = _water_section_header_identity(
            doc.sections[0]
        )
        assert proto == "P-MICRO-001"
        assert issued_to == "Analyst User"
        section = doc.sections[0]
        if section.different_first_page_header_footer:
            first_proto, first_to, first_by = _identity_values(
                section.first_page_header
            )
            assert first_proto == "P-MICRO-001"
            assert first_to == "Analyst User"
            assert first_by == "Reception"

        t_sample = _micro_header_sample_table(doc.sections[0])
        assert t_sample is not None
        t_results = doc.tables[0]

        assert "Paneer Gravy" in t_sample.rows[0].cells[1].text
        assert "04/07/2026" in t_sample.rows[0].cells[3].text
        assert "SLS-260704-0001" in t_sample.rows[1].cells[1].text
        assert "09/07/2026" in t_sample.rows[1].cells[3].text
        assert t_results.rows[2].cells[0].text.strip() == "1"
        assert "Total Plate Count" in t_results.rows[2].cells[1].text
        result_cell = t_results.rows[2].cells[2].text
        assert result_cell == "3.0 x 10³ cfu/gm"
        assert "*" not in result_cell and "^" not in result_cell
        coliform_cell = t_results.rows[3].cells[2].text
        assert coliform_cell == "<1.0 x 10¹ cfu/gm"
        assert "*" not in coliform_cell and "^" not in coliform_cell
        assert "Absent" not in result_cell
        assert "IS:5402:2018" in t_results.rows[2].cells[3].text
        assert "Absent cfu/25g" in t_results.rows[4].cells[2].text

    def test_disclaimer_renders_once_at_end_when_in_template(self):
        from services.protocol_store import default_protocol_disclaimer_text

        doc = Document(
            BytesIO(fill_micro_protocol_docx_bytes(_sample(), _header(), []))
        )
        disclaimer_tables = [
            t
            for t in doc.tables
            if "disclaimer"
            in " ".join(c.text for r in t.rows for c in r.cells).lower()
        ]
        assert len(disclaimer_tables) == 1
        disc_text = disclaimer_tables[0].rows[0].cells[0].text
        first_line = default_protocol_disclaimer_text().splitlines()[0].strip()
        assert first_line in disc_text
        _assert_disclaimer_under_results(doc)
        section = doc.sections[0]
        for footer in (section.footer, section.first_page_footer):
            _assert_signatures_at_footer_bottom(footer)

    def test_water_style_footer_with_director(self):
        from docx.oxml.ns import qn

        docx_bytes = fill_micro_protocol_docx_bytes(_sample(), _header(), [])
        doc = Document(BytesIO(docx_bytes))
        _assert_disclaimer_under_results(doc)
        section = doc.sections[0]
        for footer in (section.footer, section.first_page_footer):
            _assert_signatures_at_footer_bottom(footer)
        prepared = next(
            table
            for table in section.first_page_footer.tables
            if "prepared" in " ".join(
                cell.text for row in table.rows for cell in row.cells
            ).lower()
        )
        assert "Reviewed" in prepared.rows[1].cells[0].text
        assert "Surendra" in prepared.rows[1].cells[1].text
        director_cell = prepared.rows[1].cells[1]
        assert director_cell._element.findall(".//" + qn("a:blip"))
        extent = director_cell._tc.find(".//" + qn("wp:extent"))
        assert extent is not None
        cx = int(extent.get("cx") or 0)
        cy = int(extent.get("cy") or 0)
        grid = prepared._tbl.tblGrid
        cols = [
            int(col.get(qn("w:w")))
            for col in grid.findall(qn("w:gridCol"))
            if col.get(qn("w:w"))
        ]
        assert cx <= cols[1] * 635
        row_height = prepared.rows[1]._tr.find(qn("w:trPr")).find(qn("w:trHeight"))
        assert row_height.get(qn("w:hRule")) == "atLeast"
        assert int(row_height.get(qn("w:val"))) * 635 >= cy
        from tests.unit.test_protocol_flow import _water_section_header_identity

        sample = _sample(assigned_micro_analyst_name="Micro Assignee")
        header = _header()
        doc2 = Document(
            BytesIO(fill_micro_protocol_docx_bytes(sample, header, []))
        )
        proto, issued_to, issued_by = _water_section_header_identity(
            doc2.sections[0]
        )
        assert proto == (header.protocol_no or "")
        assert issued_to == "Micro Assignee"
        from services.protocol_docx import _protocol_issued_by_display

        assert issued_by == _protocol_issued_by_display(header.issued_by)

    def test_section_header_has_letterhead(self):
        doc = Document(
            BytesIO(fill_micro_protocol_docx_bytes(_sample(), _header(), []))
        )
        header_blob = ""
        for table in doc.sections[0].header.tables:
            for row in table.rows:
                for cell in row.cells:
                    header_blob += " " + (cell.text or "")
        assert "SURENDRA" in header_blob.upper()

    def test_issued_to_prefers_micro_assignee(self):
        from tests.unit.test_protocol_flow import _water_section_header_identity

        sample = _sample(assigned_micro_analyst_name="Micro Assignee")
        doc = Document(
            BytesIO(fill_micro_protocol_docx_bytes(sample, _header(), []))
        )
        _proto, issued_to, _ = _water_section_header_identity(doc.sections[0])
        assert issued_to == "Micro Assignee"

    def test_writes_smoke_preview_under_app_flow(self):
        """Always refresh Micro protocol under app_flow (runs in main pytest step)."""
        from pathlib import Path

        from services.docx_to_pdf import convert_docx_bytes_to_pdf

        docx_bytes = fill_micro_protocol_docx_bytes(_sample(), _header(), [])
        out_dir = (
            Path(__file__).resolve().parents[1]
            / "output_preview"
            / "app_flow"
            / "micro"
            / "protocol"
        )
        out_dir.mkdir(parents=True, exist_ok=True)
        docx_path = out_dir / "Micro_Protocol_smoke_latest.docx"
        docx_path.write_bytes(docx_bytes)
        assert docx_path.stat().st_size > 1000

        pdf_bytes, pdf_err = convert_docx_bytes_to_pdf(
            docx_bytes, rewrite_unicode_scripts=False
        )
        if pdf_bytes and pdf_bytes[:4] == b"%PDF":
            (out_dir / "Micro_Protocol_smoke_latest.pdf").write_bytes(pdf_bytes)
        else:
            pytest.skip(
                f"Word/LibreOffice PDF not available for smoke file: {pdf_err}"
            )
