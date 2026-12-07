"""
Unit tests for analyst protocol flow validation (template routing, page-1
methods, result fill, offline signature blocks).

Maps to manual TC-ANL-020…025 and the Analyst Flow Validation plan.
"""

from __future__ import annotations

import io
import json
import re
from datetime import date
from pathlib import Path

import pytest
from docx import Document
from docx.oxml.ns import qn
from docx.shared import Inches
from docx.text.paragraph import Paragraph

from services.protocol_docx import (
    NUTRITION_TEMPLATE_PATH,
    OBSERVATION_TABLE_HEADING,
    SUMMARY_HEADER_LABELS,
    WATER_TEMPLATE_PATH,
    _template_path,
    fill_protocol_docx_bytes,
    unsaved_selected_test_names,
)
from services.document_templates import (
    JAGGERY_PROTOCOL_PATH,
    PROTOCOL_HEADER_FOOTER_PATH,
)
from services.protocol_store import (
    ProtocolHeader,
    TestResultRow,
    default_protocol_disclaimer_text,
)
from services.protocols.test_catalog import (
    CATEGORY_WATER,
    TEST_CATALOG,
    WATER_MICRO_TEST_KEYS,
    WATER_TEST_KEYS,
    default_test_keys_for_category,
)
from services.samples import SampleRecord

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def _sample(**overrides) -> SampleRecord:
    base = dict(
        id=1,
        request_id=1,
        sample_code="SLS-260721-0001",
        sr_no=1,
        sample_name="Test Sample",
        batch_code="",
        quantity="",
        parameters="",
        tests_to_perform="",
        status="pending",
        analyst_remarks="",
        created_at=None,
        expires_at=None,
        category="food",
        tests_json="[]",
        lab_code="LAB/CTR/26/001",
        package_type="",
    )
    base.update(overrides)
    return SampleRecord(**base)


def _header() -> ProtocolHeader:
    return ProtocolHeader(
        sample_id=1,
        protocol_no="P-001",
        issued_to="Analyst A",
        issued_by="Reception",
        sample_received_on=date(2026, 7, 21),
        date_of_analysis=date(2026, 7, 21),
        appearance_text="Normal",
    )


def _cell_text(cell) -> str:
    return "\n".join(p.text for p in cell.paragraphs).strip()


def _cell_has_tc_mar(cell) -> bool:
    tc_pr = cell._tc.tcPr
    return tc_pr is not None and tc_pr.find(qn("w:tcMar")) is not None


def _table_has_borders(table) -> bool:
    tbl_pr = table._tbl.tblPr
    if tbl_pr is None:
        return False
    return tbl_pr.find(qn("w:tblBorders")) is not None


def _table_border_top_color_sz(table) -> tuple[str | None, str | None]:
    tbl_pr = table._tbl.tblPr
    if tbl_pr is None:
        return None, None
    borders = tbl_pr.find(qn("w:tblBorders"))
    if borders is None:
        return None, None
    top = borders.find(qn("w:top"))
    if top is None:
        return None, None
    return top.get(qn("w:color")), top.get(qn("w:sz"))


def _cell_shading_fill(cell) -> str | None:
    tc_pr = cell._tc.tcPr
    if tc_pr is None:
        return None
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        return None
    return shd.get(qn("w:fill"))


def _paragraph_alignment_val(paragraph: Paragraph) -> str | None:
    p_pr = paragraph._element.pPr
    if p_pr is None:
        return None
    jc = p_pr.find(qn("w:jc"))
    if jc is None:
        return None
    return jc.get(qn("w:val"))


def _find_summary_table(doc: Document):
    for table in doc.tables:
        if not table.rows:
            continue
        hdr = " ".join(_cell_text(cell) for cell in table.rows[0].cells).lower()
        if "sr" in hdr and "result" in hdr and (
            "parameter" in hdr or "name of test" in hdr
        ):
            return table
    return None


_DOUBLE_SECTION_NUM_RE = re.compile(r"\d+\.\s+\d+\.")


def _assert_no_double_section_numbers(doc: Document) -> None:
    for para in doc.paragraphs:
        text = para.text or ""
        if _DOUBLE_SECTION_NUM_RE.search(text):
            pytest.fail(f"Double section number in paragraph: {text!r}")
    for table in doc.tables:
        if len(table.rows) == 1 and len(table.rows[0].cells) == 1:
            text = _cell_text(table.rows[0].cells[0])
            if _DOUBLE_SECTION_NUM_RE.search(text):
                pytest.fail(f"Double section number in table cell: {text!r}")


def _summary_table_index(doc: Document) -> int | None:
    for idx, table in enumerate(doc.tables):
        if not table.rows:
            continue
        hdr = " ".join(_cell_text(cell) for cell in table.rows[0].cells).lower()
        if "sr" in hdr and "result" in hdr and (
            "parameter" in hdr or "name of test" in hdr
        ):
            return idx
    return None


def _summary_result_by_name(
    doc: Document,
    test_name: str,
    table_idx: int | None = None,
) -> str:
    if table_idx is None:
        table_idx = _summary_table_index(doc)
    if table_idx is None:
        return ""
    table = doc.tables[table_idx]
    for row in table.rows[1:]:
        if test_name.lower() in _cell_text(row.cells[1]).lower():
            return _cell_text(row.cells[3])
    return ""


def _summary_method_by_name(
    doc: Document,
    test_name: str,
    table_idx: int | None = None,
) -> str:
    if table_idx is None:
        table_idx = _summary_table_index(doc)
    if table_idx is None:
        return ""
    table = doc.tables[table_idx]
    for row in table.rows[1:]:
        if test_name.lower() in _cell_text(row.cells[1]).lower():
            return _cell_text(row.cells[2])
    return ""


def _worksheet_table_with_text(doc: Document, needle: str) -> object | None:
    """Find a worksheet table (skip page-1 header and summary tables)."""
    summary_idx = _summary_table_index(doc)
    start = (summary_idx + 1) if summary_idx is not None else 0
    for table in doc.tables[start:]:
        if (
            len(table.rows) == 1
            and len(table.rows[0].cells) == 1
            and "appearance" in _cell_text(table.rows[0].cells[0]).lower()
        ):
            continue
        for row in table.rows:
            for cell in row.cells:
                if needle in _cell_text(cell):
                    return table
    return None


def _template_method_before_fill(template_path: Path, table_idx: int, row_idx: int) -> str:
    doc = Document(str(template_path))
    return _cell_text(doc.tables[table_idx].rows[row_idx].cells[2])


