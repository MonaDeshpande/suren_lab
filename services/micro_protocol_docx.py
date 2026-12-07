"""
services/micro_protocol_docx.py
-------------------------------
Fill reference/Micro Protocol_template.docx for Micro category analyst protocol.

Hybrid: template on disk for letterhead/body wording; value fill into fixed cells;
post-fill layout (width sync, keep-together, footer signatures) for stable PDFs.
"""

from __future__ import annotations

import io
from datetime import date
from typing import Optional

from docx import Document

from services.document_templates import (
    MICRO_PROTOCOL_LAYOUT_PATH,
    MICRO_PROTOCOL_PATH,
)
from services.protocol_docx import (
    _apply_table_borders,
    _apply_table_data_fonts,
    _apply_table_header_row_font,
    _chain_keep_with_next,
    _fill_water_footer_signature_blocks,
    _fill_water_header_identity_row,
    _make_table_inline,
    _paragraphs_in_table,
    _set_cell,
    _set_paragraph_keep_lines,
    _set_row_cant_split,
    _set_table_tbl_ind,
    _table_grid_col_twips,
    _table_tbl_ind_twips,
    _scale_table_grid_to_width,
)
from services.protocol_store import (
    ProtocolHeader,
    TestResultRow,
    format_protocol_disclaimer_paragraphs,
)
from services.protocols.test_catalog import MICRO_TEST_KEYS
from services.samples import SampleRecord

MICRO_PROTOCOL_TEMPLATE = MICRO_PROTOCOL_PATH

MICRO_REF_RESULTS_TABLE_INDEX = 0
MICRO_REF_FIRST_TEST_ROW_INDEX = 2


def _uses_micro_layout_template() -> bool:
    if not MICRO_PROTOCOL_LAYOUT_PATH.exists():
        return False
    try:
        return MICRO_PROTOCOL_PATH.resolve().samefile(
            MICRO_PROTOCOL_LAYOUT_PATH.resolve()
        )
    except OSError:
        return MICRO_PROTOCOL_PATH == MICRO_PROTOCOL_LAYOUT_PATH


def suggest_micro_protocol_filename(sample: SampleRecord) -> str:
    code = (sample.sample_code or "sample").replace("/", "-")
    return f"Micro_Protocol_{code}.docx"


def _fmt_date(d: Optional[date]) -> str:
    if d is None:
        return ""
    return d.strftime("%d/%m/%Y")


def _micro_header_sample_table(section) -> Optional[object]:
    headers = [section.header]
    if section.different_first_page_header_footer:
        headers.append(section.first_page_header)
    for hdr in headers:
        for table in hdr.tables:
            blob = " ".join(
                (cell.text or "") for row in table.rows for cell in row.cells
            ).lower()
            if "sample name" in blob and "lab code" in blob:
                return table
    return None


def _micro_letterhead_width_twips(doc: Document) -> int | None:
    section = doc.sections[0]
    hdr = (
        section.first_page_header
        if section.different_first_page_header_footer
        else section.header
    )
    if not hdr.tables:
        return None
    cols = _table_grid_col_twips(hdr.tables[0])
    total = sum(cols) if cols else 0
    return total if total > 0 else None


def _match_micro_tables_to_letterhead_width(doc: Document) -> None:
    target = _micro_letterhead_width_twips(doc)
    if not target:
        return
    section = doc.sections[0]
    hdr = (
        section.first_page_header
        if section.different_first_page_header_footer
        else section.header
    )
    header_ind = _table_tbl_ind_twips(hdr.tables[0]) if hdr.tables else None
    for table in doc.tables:
        _make_table_inline(table)
        cols = _table_grid_col_twips(table)
        if cols and sum(cols) != target:
            _scale_table_grid_to_width(table, target)
        if header_ind is not None:
            _set_table_tbl_ind(table, header_ind)


def _fill_micro_section_headers(
    doc: Document,
    sample: SampleRecord,
    header: ProtocolHeader,
) -> None:
    from services.protocol_docx import _protocol_micro_analyst

    issued_to = _protocol_micro_analyst(sample, header)
    for section in doc.sections:
        _fill_water_header_identity_row(
            section.header, header, issued_to=issued_to
        )
        if section.different_first_page_header_footer:
            _fill_water_header_identity_row(
                section.first_page_header,
                header,
                issued_to=issued_to,
            )


def _fill_micro_header_sample_values(
    doc: Document,
    sample: SampleRecord,
    header: ProtocolHeader,
) -> None:
    for section in doc.sections:
        table = _micro_header_sample_table(section)
        if table is None or len(table.rows) < 2 or len(table.columns) < 4:
            continue
        _set_cell(table.rows[0].cells[1], sample.sample_name or "")
        _set_cell(
            table.rows[0].cells[3],
            _fmt_date(header.sample_received_on or sample.created_at),
        )
        _set_cell(table.rows[1].cells[1], sample.sample_code or "")
        _set_cell(
            table.rows[1].cells[3],
            _fmt_date(header.date_of_analysis),
        )


def _result_display(result: Optional[TestResultRow]) -> str:
    if result is None:
        return ""
    value = (result.result_value or "").strip()
    unit = (result.unit or "").strip()
    if value and unit and unit.lower() not in value.lower():
        return f"{value} {unit}".strip()
    return value


def _micro_protocol_disclaimer_table(doc: Document):
    for table in reversed(doc.tables):
        blob = " ".join(
            (cell.text or "")
            for row in table.rows
            for cell in row.cells
        ).lower()
        if "disclaimer" in blob:
            return table
    return None


def _fill_micro_disclaimer_inplace(doc: Document, header: ProtocolHeader) -> None:
    table = _micro_protocol_disclaimer_table(doc)
    if table is None or not table.rows:
        return
    lines = format_protocol_disclaimer_paragraphs(header.protocol_disclaimer_text)
    if not lines:
        return
    _set_cell(table.rows[0].cells[0], "\n".join(lines))
    if len(table.rows) > 1 and table.rows[1].cells:
        _set_cell(table.rows[1].cells[0], "End of Report")


def _fill_micro_results_inplace(
    doc: Document,
    by_key: dict[str, TestResultRow],
) -> None:
    if len(doc.tables) <= MICRO_REF_RESULTS_TABLE_INDEX:
        return
    results_table = doc.tables[MICRO_REF_RESULTS_TABLE_INDEX]
    for index, key in enumerate(MICRO_TEST_KEYS):
        row_idx = MICRO_REF_FIRST_TEST_ROW_INDEX + index
        if row_idx >= len(results_table.rows):
            break
        saved = by_key.get(key)
        if not saved:
            continue
        row = results_table.rows[row_idx]
        if len(row.cells) > 2:
            _set_cell(row.cells[2], _result_display(saved))


def _apply_micro_protocol_keep_together(doc: Document) -> None:
    """Keep results (+ disclaimer) on one page when Word allows."""
    if not doc.tables:
        return
    results = doc.tables[MICRO_REF_RESULTS_TABLE_INDEX]
    disclaimer = _micro_protocol_disclaimer_table(doc)
    tables = [results]
    if disclaimer is not None:
        tables.append(disclaimer)
    for table in tables:
        for row in table.rows:
            _set_row_cant_split(row)
        _make_table_inline(table)
    chain = []
    for table in tables:
        chain.extend(_paragraphs_in_table(table))
    if chain:
        _chain_keep_with_next(chain)
        _set_paragraph_keep_lines(chain[-1])


def _normalize_micro_protocol_tables(doc: Document) -> None:
    """Borders/fonts on body tables only (header/footer unchanged)."""
    for table in doc.tables:
        _apply_table_header_row_font(table)
        _apply_table_data_fonts(table)
        _apply_table_borders(table)


def fill_micro_protocol_docx_bytes(
    sample: SampleRecord,
    header: ProtocolHeader,
    results: list[TestResultRow],
    *,
    generated_by: str = "",
    generated_at: str = "",
) -> bytes:
    """
    Micro protocol from reference/Micro Protocol_template.docx: template values +
    layout finalize for client-site PDF alignment.
    """
    del generated_at
    if not MICRO_PROTOCOL_TEMPLATE.exists():
        raise FileNotFoundError(
            f"Micro protocol template missing: {MICRO_PROTOCOL_TEMPLATE}"
        )
    if not _uses_micro_layout_template():
        raise FileNotFoundError(
            "Micro protocol requires reference/Micro Protocol_template.docx "
            f"(current path: {MICRO_PROTOCOL_TEMPLATE})."
        )

    doc = Document(io.BytesIO(MICRO_PROTOCOL_TEMPLATE.read_bytes()))
    if len(doc.tables) < 1:
        raise ValueError(
            "Micro Protocol_template.docx must contain the results table in the body."
        )

    by_key = {r.test_key: r for r in results}
    _fill_micro_section_headers(doc, sample, header)
    _fill_micro_header_sample_values(doc, sample, header)
    _fill_micro_results_inplace(doc, by_key)
    _fill_micro_disclaimer_inplace(doc, header)

    _match_micro_tables_to_letterhead_width(doc)
    _apply_micro_protocol_keep_together(doc)
    _normalize_micro_protocol_tables(doc)

    from services.protocol_docx import _protocol_micro_analyst

    analyst = (generated_by or "").strip() or _protocol_micro_analyst(
        sample, header
    )
    _fill_water_footer_signature_blocks(doc, analyst=analyst)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
