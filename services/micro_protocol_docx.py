"""
services/micro_protocol_docx.py
-------------------------------
Fill reference/Micro Protocol_template.docx for Micro category analyst protocol.

Hybrid: template on disk for letterhead/body wording; value fill into fixed cells;
post-fill layout (width sync, keep-together, footer signatures) for stable PDFs.
"""

from __future__ import annotations

import io
from copy import deepcopy
from datetime import date
from typing import Optional

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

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
    from services.protocols.test_catalog import normalize_micro_result_text

    value = normalize_micro_result_text((result.result_value or "").strip())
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


def _footer_blob(table) -> str:
    return " ".join(
        (cell.text or "") for row in table.rows for cell in row.cells
    ).lower()


def _remove_blank_analyzed_by_table(footer) -> None:
    """Drop the empty Analyzed By / Checked By box. Keep Prepared & Issued by."""
    for table in list(footer.tables):
        blob = _footer_blob(table)
        if "prepared" in blob or "reviewed" in blob or "disclaimer" in blob:
            continue
        if "analyzed by" in blob or "analysed by" in blob:
            parent = table._tbl.getparent()
            if parent is not None:
                parent.remove(table._tbl)


def _analyzed_by_paragraph_block(footer) -> list:
    start = None
    for paragraph in footer.paragraphs:
        text = (paragraph.text or "").strip().lower()
        if text.startswith("analyzed by") or text.startswith("analysed by"):
            start = paragraph._p
            break
    if start is None:
        return []
    block = [start]
    nxt = start.getnext()
    while nxt is not None and nxt.tag == start.tag and len(block) < 3:
        text = "".join(
            (node.text or "") for node in nxt.iter() if node.tag.endswith("}t")
        ).strip().lower()
        if (
            text.startswith("name")
            or text.startswith("dated")
            or text.startswith("checked by")
            or "technical manager" in text
        ):
            block.append(nxt)
            nxt = nxt.getnext()
            continue
        break
    return block


def _prepared_table_element(footer):
    for table in footer.tables:
        blob = _footer_blob(table)
        if "prepared" in blob and ("issued" in blob or "reviewed" in blob):
            return table._tbl
    return None


def _place_analyzed_by_above_prepared(footer) -> None:
    """Filled Analyzed By lines sit above Prepared & Issued by, once."""
    _remove_blank_analyzed_by_table(footer)
    prepared = _prepared_table_element(footer)
    block = _analyzed_by_paragraph_block(footer)
    if prepared is None or not block:
        return
    for element in block:
        parent = element.getparent()
        if parent is not None:
            parent.remove(element)
        prepared.addprevious(element)


def _place_micro_analyzed_by_above_prepared(doc: Document) -> None:
    for section in doc.sections:
        _place_analyzed_by_above_prepared(section.footer)
        if section.different_first_page_header_footer:
            _place_analyzed_by_above_prepared(section.first_page_footer)


def _element_text(element) -> str:
    return "".join(
        (node.text or "") for node in element.iter() if node.tag == qn("w:t")
    ).strip()


def _blank_line_paragraph():
    """One single-spaced line, with no extra space above or below."""
    paragraph = OxmlElement("w:p")
    properties = OxmlElement("w:pPr")
    spacing = OxmlElement("w:spacing")
    spacing.set(qn("w:before"), "0")
    spacing.set(qn("w:after"), "0")
    spacing.set(qn("w:line"), "240")
    spacing.set(qn("w:lineRule"), "auto")
    properties.append(spacing)
    paragraph.append(properties)
    return paragraph


def _detach(element):
    parent = element.getparent()
    if parent is not None:
        parent.remove(element)
    return element


def _drop_blank_paragraphs_after(anchor) -> None:
    nxt = anchor.getnext()
    while nxt is not None and nxt.tag == qn("w:p") and not _element_text(nxt):
        following = nxt.getnext()
        _detach(nxt)
        nxt = following


def _footer_with_disclaimer(doc: Document):
    section = doc.sections[0]
    footers = [section.footer]
    if section.different_first_page_header_footer:
        footers.insert(0, section.first_page_footer)
    for footer in footers:
        for table in footer.tables:
            if "disclaimer" in _footer_blob(table):
                return footer
    return footers[0]


def _move_disclaimer_under_results(doc: Document) -> None:
    """One line between the results and the disclaimer. Signatures stay in the footer."""
    if not doc.tables:
        return
    source = _footer_with_disclaimer(doc)
    disclaimer = None
    for table in source.tables:
        if "disclaimer" in _footer_blob(table):
            disclaimer = table._tbl
            break
    if disclaimer is None:
        return
    _detach(disclaimer)
    results = doc.tables[0]._tbl
    _drop_blank_paragraphs_after(results)
    gap = _blank_line_paragraph()
    results.addnext(gap)
    gap.addnext(disclaimer)


def _pin_signatures_to_footer_bottom(footer) -> None:
    """Analyzed By, one line, then Prepared & Issued by, with no extra blanks."""
    _remove_blank_analyzed_by_table(footer)
    for table in list(footer.tables):
        if "disclaimer" in _footer_blob(table):
            _detach(table._tbl)
    analyzed = list(_analyzed_by_paragraph_block(footer))
    prepared = _prepared_table_element(footer)
    if not analyzed or prepared is None:
        return
    for paragraph in analyzed:
        _detach(paragraph)
    _detach(prepared)
    for child in list(footer._element):
        if child.tag in {qn("w:p"), qn("w:tbl")}:
            _detach(child)
    for paragraph in analyzed:
        footer._element.append(paragraph)
    footer._element.append(_blank_line_paragraph())
    footer._element.append(prepared)


def _pin_micro_signatures_to_footer(doc: Document) -> None:
    for section in doc.sections:
        _pin_signatures_to_footer_bottom(section.footer)
        if section.different_first_page_header_footer:
            _pin_signatures_to_footer_bottom(section.first_page_footer)


def _fit_micro_director_signature(doc: Document) -> None:
    """Grow the approval row to the picture, and shrink the picture to the cell."""
    from services.protocol_docx import _contain_water_director_signature

    tables = list(doc.tables)
    for section in doc.sections:
        tables.extend(section.footer.tables)
        if section.different_first_page_header_footer:
            tables.extend(section.first_page_footer.tables)
    for table in tables:
        if "prepared" not in _footer_blob(table):
            continue
        if len(table.rows) < 2 or len(table.rows[1].cells) < 2:
            continue
        cell = table.rows[1].cells[1]
        cols = _table_grid_col_twips(table)
        col_twips = cols[1] if len(cols) > 1 else (cols[0] if cols else 0)
        extents = cell._tc.findall(".//" + qn("wp:extent"))
        if extents and col_twips > 0:
            try:
                cx = int(extents[0].get("cx") or 0)
                cy = int(extents[0].get("cy") or 0)
            except (TypeError, ValueError):
                cx = cy = 0
            # 1 twip = 635 EMU. Leave a small inset inside the cell border.
            max_cx = max(col_twips - 200, 1) * 635
            if cx > max_cx > 0 and cy > 0:
                scale = max_cx / cx
                new_cx = str(int(cx * scale))
                new_cy = str(int(cy * scale))
                for extent in extents:
                    extent.set("cx", new_cx)
                    extent.set("cy", new_cy)
                for extent in cell._tc.findall(".//" + qn("a:ext")):
                    if extent.get("cx"):
                        extent.set("cx", new_cx)
                        extent.set("cy", new_cy)
        _contain_water_director_signature(cell)


def _normalize_micro_protocol_tables(doc: Document) -> None:
    """Borders/fonts on body tables only (header/footer unchanged)."""
    for table in doc.tables:
        _apply_table_header_row_font(table)
        _apply_table_data_fonts(table)
        _apply_table_borders(table)


def _copy_default_footer_signatures_to_first_page(doc: Document) -> None:
    """First-page footer keeps Prepared/Reviewed; Analyzed By lives on the default footer."""
    for section in doc.sections:
        if not section.different_first_page_header_footer:
            continue
        source = []
        for para in section.footer.paragraphs:
            text = (para.text or "").strip().lower()
            if text.startswith("analyzed by") or text.startswith("analysed by"):
                source = [para._p]
                nxt = para._p.getnext()
                while nxt is not None and nxt.tag == qn("w:p") and len(source) < 3:
                    source.append(nxt)
                    nxt = nxt.getnext()
                break
        if len(source) < 3:
            continue
        first = section.first_page_footer
        if any(
            (para.text or "").strip().lower().startswith("analyzed by")
            or (para.text or "").strip().lower().startswith("analysed by")
            for para in first.paragraphs
        ):
            continue
        for para_xml in source:
            first._element.append(deepcopy(para_xml))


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
    _normalize_micro_protocol_tables(doc)

    from services.protocol_docx import _protocol_micro_analyst

    analyst = (generated_by or "").strip() or _protocol_micro_analyst(
        sample, header
    )
    _copy_default_footer_signatures_to_first_page(doc)
    _fill_water_footer_signature_blocks(doc, analyst=analyst)
    _place_micro_analyzed_by_above_prepared(doc)
    _move_disclaimer_under_results(doc)
    _pin_micro_signatures_to_footer(doc)
    _fill_micro_disclaimer_inplace(doc, header)
    _match_micro_tables_to_letterhead_width(doc)
    _fit_micro_director_signature(doc)
    _apply_micro_protocol_keep_together(doc)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
