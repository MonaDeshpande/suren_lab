"""Approval footer stays a copy of the reference, with or without a protein layout."""

from __future__ import annotations

import io
import json

from docx import Document
from docx.oxml.ns import qn

from services.protocol_docx import (
    _protocol_layout_reference_path,
    _scale_table_grid_to_width,
    fill_protocol_docx_bytes,
)
from services.protocol_store import TestResultRow
from tests.unit.protocol_flow.helpers_core import _header, _sample

_WP_EXTENT = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}extent"


def _reference_footer():
    ref = Document(str(_protocol_layout_reference_path()))
    return ref.sections[0].footer.tables[0]


def _tbl_w(table) -> tuple[str | None, str | None]:
    tbl_pr = table._tbl.tblPr
    tbl_w = None if tbl_pr is None else tbl_pr.find(qn("w:tblW"))
    if tbl_w is None:
        return (None, None)
    return (tbl_w.get(qn("w:w")), tbl_w.get(qn("w:type")))


def _approved_by_tc(table):
    for tc in table._tbl.iter(qn("w:tc")):
        text = "".join(node.text or "" for node in tc.iter(qn("w:t"))).lower()
        if "approved by" in text:
            return tc
    raise AssertionError("Approved By cell not found")


def _tc_width_and_span(tc) -> tuple[str | None, str | None]:
    tc_pr = tc.find(qn("w:tcPr"))
    tc_w = None if tc_pr is None else tc_pr.find(qn("w:tcW"))
    span = None if tc_pr is None else tc_pr.find(qn("w:gridSpan"))
    return (
        None if tc_w is None else tc_w.get(qn("w:w")),
        None if span is None else span.get(qn("w:val")),
    )


def _signature_extents(table) -> list[tuple[str | None, str | None]]:
    return [
        (node.get("cx"), node.get("cy"))
        for node in table._tbl.iter(_WP_EXTENT)
    ]


def _assert_footer_matches_reference(doc: Document) -> None:
    ref = _reference_footer()
    ref_tc = _approved_by_tc(ref)
    for section in doc.sections:
        footer = section.footer.tables[0]
        assert _tbl_w(footer) == _tbl_w(ref)
        assert _tc_width_and_span(_approved_by_tc(footer)) == _tc_width_and_span(ref_tc)
        assert _signature_extents(footer) == _signature_extents(ref)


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


def _layout_bytes() -> bytes:
    layout = Document()
    layout.add_paragraph("Total Protein:")
    table = layout.add_table(rows=2, cols=2)
    table.rows[0].cells[0].text = "Description"
    table.rows[0].cells[1].text = "Readings"
    table.rows[1].cells[0].text = "Wt. of sample taken (W)"
    table.rows[1].cells[1].text = "{{W}}"
    out = io.BytesIO()
    layout.save(out)
    return out.getvalue()


def _food_doc(monkeypatch, *, with_layout: bool) -> Document:
    if with_layout:
        payload = _layout_bytes()

        def _layouts(by_key):
            if "protein" in by_key:
                return {"protein": payload}
            return {}

        monkeypatch.setattr("services.formula_layouts.layouts_for_results", _layouts)
    sample = _sample(tests_json=json.dumps(["moisture", "protein"] if with_layout else ["moisture"]))
    results = [
        TestResultRow(
            test_key="moisture",
            test_name="Moisture",
            method="IS :7874",
            unit="%",
            inputs={"w1": "52.1675", "w2": "52.1006", "w": "5.0171"},
            result_value="1.33",
            result_numeric=1.33,
        )
    ]
    if with_layout:
        results.append(_protein_row())
    return Document(io.BytesIO(fill_protocol_docx_bytes(sample, _header(), results)))


def test_footer_matches_reference_without_protein_layout(monkeypatch):
    _assert_footer_matches_reference(_food_doc(monkeypatch, with_layout=False))


def test_footer_matches_reference_with_protein_layout(monkeypatch):
    _assert_footer_matches_reference(_food_doc(monkeypatch, with_layout=True))


def test_scale_sums_horizontally_merged_cell():
    doc = Document()
    table = doc.add_table(rows=1, cols=2)
    table.rows[0].cells[0].merge(table.rows[0].cells[1])
    _scale_table_grid_to_width(table, 4000)
    cell = table.rows[0].cells[0]
    tc_pr = cell._tc.tcPr
    span = tc_pr.find(qn("w:gridSpan"))
    tc_w = tc_pr.find(qn("w:tcW"))
    assert span is not None and span.get(qn("w:val")) == "2"
    assert tc_w is not None and tc_w.get(qn("w:w")) == "4000"
