"""Word table grid width, indent, and inline layout helpers for protocol DOCX."""

from __future__ import annotations

from copy import deepcopy

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches
from docx.table import Table

TARGET_PRINTABLE_WIDTH_TWIPS = int(Inches(6.5).twips)


def _table_grid_col_twips(table) -> list[int]:
    grid = table._tbl.find(qn("w:tblGrid"))
    if grid is None:
        return []
    return [int(col.get(qn("w:w"))) for col in grid.findall(qn("w:gridCol"))]


def _ensure_table_tbl_pr(table):
    tbl = table._tbl
    doc_tbl_pr = tbl.tblPr
    if doc_tbl_pr is None:
        doc_tbl_pr = OxmlElement("w:tblPr")
        tbl.insert(0, doc_tbl_pr)
    return doc_tbl_pr


def _set_table_tbl_w(table, width_twips: int) -> None:
    doc_tbl_pr = _ensure_table_tbl_pr(table)
    old_tbl_w = doc_tbl_pr.find(qn("w:tblW"))
    if old_tbl_w is not None:
        doc_tbl_pr.remove(old_tbl_w)
    tbl_w = OxmlElement("w:tblW")
    tbl_w.set(qn("w:w"), str(width_twips))
    tbl_w.set(qn("w:type"), "dxa")
    doc_tbl_pr.append(tbl_w)


def _table_tbl_ind_twips(table) -> int | None:
    tbl_pr = table._tbl.tblPr
    if tbl_pr is None:
        return None
    ind = tbl_pr.find(qn("w:tblInd"))
    if ind is None or ind.get(qn("w:type")) != "dxa":
        return None
    return int(ind.get(qn("w:w")))


def _set_table_tbl_ind(table, ind_twips: int) -> None:
    doc_tbl_pr = _ensure_table_tbl_pr(table)
    old_ind = doc_tbl_pr.find(qn("w:tblInd"))
    if old_ind is not None:
        doc_tbl_pr.remove(old_ind)
    tbl_ind = OxmlElement("w:tblInd")
    tbl_ind.set(qn("w:w"), str(ind_twips))
    tbl_ind.set(qn("w:type"), "dxa")
    doc_tbl_pr.append(tbl_ind)


def _apply_row_cell_widths_from_grid(row, ref_cols: list[int]) -> None:
    seen: set[int] = set()
    col = 0
    for cell in row.cells:
        tc_id = id(cell._tc)
        if tc_id in seen:
            continue
        seen.add(tc_id)
        if col >= len(ref_cols):
            break
        tc_pr = cell._tc.get_or_add_tcPr()
        grid_span = tc_pr.find(qn("w:gridSpan"))
        span = int(grid_span.get(qn("w:val"))) if grid_span is not None else 1
        width = sum(ref_cols[col : min(col + span, len(ref_cols))])
        tc_w = tc_pr.find(qn("w:tcW"))
        if tc_w is None:
            tc_w = OxmlElement("w:tcW")
            tc_pr.append(tc_w)
        tc_w.set(qn("w:w"), str(width))
        tc_w.set(qn("w:type"), "dxa")
        col += span


def _replace_table_grid_columns(
    table, col_widths: list[int], *, enforce_printable_cap: bool = True
) -> None:
    if not col_widths:
        return

    total_w = sum(col_widths)
    if enforce_printable_cap and total_w > TARGET_PRINTABLE_WIDTH_TWIPS:
        scale = TARGET_PRINTABLE_WIDTH_TWIPS / total_w
        col_widths = [int(w * scale) for w in col_widths]
        target_twips = TARGET_PRINTABLE_WIDTH_TWIPS
    else:
        target_twips = total_w

    tbl = table._tbl
    old_grid = tbl.find(qn("w:tblGrid"))
    if old_grid is not None:
        tbl.remove(old_grid)
    new_grid = OxmlElement("w:tblGrid")
    for width in col_widths:
        col = OxmlElement("w:gridCol")
        col.set(qn("w:w"), str(width))
        new_grid.append(col)

    tbl_pr = tbl.tblPr
    if tbl_pr is not None:
        tbl_pr.addnext(new_grid)
    else:
        tbl.insert(0, new_grid)

    for row in table.rows:
        for col_idx, cell in enumerate(row.cells):
            if col_idx >= len(col_widths):
                break
            tc_pr = cell._tc.get_or_add_tcPr()
            tc_w = tc_pr.find(qn("w:tcW"))
            if tc_w is None:
                tc_w = OxmlElement("w:tcW")
                tc_pr.append(tc_w)
            tc_w.set(qn("w:w"), str(col_widths[col_idx]))
            tc_w.set(qn("w:type"), "dxa")

    _set_table_tbl_w(table, target_twips)


def _set_table_equal_column_widths(
    table, target_total_width: int = None, *, enforce_printable_cap: bool = True
) -> None:
    cols = _table_grid_col_twips(table)
    count = (
        len(table.columns)
        if hasattr(table, "columns") and len(table.columns) > 0
        else len(cols)
    )
    if count == 0:
        return

    total = target_total_width if target_total_width else sum(cols)
    if total == 0:
        return

    base = total // count
    remainder = total % count
    widths = [base + (1 if i < remainder else 0) for i in range(count)]
    _replace_table_grid_columns(
        table, widths, enforce_printable_cap=enforce_printable_cap
    )


def _replace_table_grid_from_reference(table, ref_table) -> None:
    ref_grid = ref_table._tbl.find(qn("w:tblGrid"))
    if ref_grid is None:
        return
    ref_cols = [int(c.get(qn("w:w"))) for c in ref_grid.findall(qn("w:gridCol"))]
    if not ref_cols:
        return
    ncol = len(table.columns)
    if ncol != len(ref_cols):
        return

    tbl = table._tbl
    old_grid = tbl.find(qn("w:tblGrid"))
    if old_grid is not None:
        tbl.remove(old_grid)

    new_grid = deepcopy(ref_grid)
    tbl_pr = tbl.tblPr
    if tbl_pr is not None:
        tbl_pr.addnext(new_grid)
    else:
        tbl.insert(0, new_grid)

    ref_tbl_pr = ref_table._tbl.tblPr
    if ref_tbl_pr is not None:
        ref_tbl_w = ref_tbl_pr.find(qn("w:tblW"))
        if ref_tbl_w is not None:
            doc_tbl_pr = tbl.tblPr
            if doc_tbl_pr is None:
                doc_tbl_pr = OxmlElement("w:tblPr")
                tbl.insert(0, doc_tbl_pr)
            old_tbl_w = doc_tbl_pr.find(qn("w:tblW"))
            if old_tbl_w is not None:
                doc_tbl_pr.remove(old_tbl_w)
            doc_tbl_pr.append(deepcopy(ref_tbl_w))

    for row in table.rows:
        _apply_row_cell_widths_from_grid(row, ref_cols)


def _set_table_single_column_width(table, width_twips: int) -> None:
    tbl = table._tbl
    old_grid = tbl.find(qn("w:tblGrid"))
    if old_grid is not None:
        tbl.remove(old_grid)
    new_grid = OxmlElement("w:tblGrid")
    col = OxmlElement("w:gridCol")
    col.set(qn("w:w"), str(width_twips))
    new_grid.append(col)
    tbl_pr = tbl.tblPr
    if tbl_pr is not None:
        tbl_pr.addnext(new_grid)
    else:
        tbl.insert(0, new_grid)
    for row in table.rows:
        if not row.cells:
            continue
        tc_pr = row.cells[0]._tc.get_or_add_tcPr()
        tc_w = tc_pr.find(qn("w:tcW"))
        if tc_w is None:
            tc_w = OxmlElement("w:tcW")
            tc_pr.append(tc_w)
        tc_w.set(qn("w:w"), str(width_twips))
        tc_w.set(qn("w:type"), "dxa")
    _set_table_tbl_w(table, width_twips)


def _scale_table_grid_to_width(table, target_twips: int) -> None:
    cols = _table_grid_col_twips(table)
    if not cols or target_twips <= 0:
        return
    if len(cols) == 1:
        _set_table_single_column_width(table, target_twips)
        return

    current = sum(cols)
    if current <= 0:
        return

    scaled: list[int] = []
    remaining = target_twips
    for idx, width in enumerate(cols):
        if idx == len(cols) - 1:
            scaled.append(max(1, remaining))
            continue
        new_width = max(1, round(width * target_twips / current))
        scaled.append(new_width)
        remaining -= new_width

    drift = target_twips - sum(scaled)
    if drift:
        scaled[-1] = max(1, scaled[-1] + drift)

    tbl = table._tbl
    old_grid = tbl.find(qn("w:tblGrid"))
    if old_grid is not None:
        tbl.remove(old_grid)
    new_grid = OxmlElement("w:tblGrid")
    for width in scaled:
        col = OxmlElement("w:gridCol")
        col.set(qn("w:w"), str(width))
        new_grid.append(col)
    tbl_pr = tbl.tblPr
    if tbl_pr is not None:
        tbl_pr.addnext(new_grid)
    else:
        tbl.insert(0, new_grid)

    for row in table.rows:
        seen: set[int] = set()
        col = 0
        for cell in row.cells:
            tc_id = id(cell._tc)
            if tc_id in seen:
                continue
            seen.add(tc_id)
            if col >= len(scaled):
                break
            tc_pr = cell._tc.get_or_add_tcPr()
            grid_span = tc_pr.find(qn("w:gridSpan"))
            span = int(grid_span.get(qn("w:val"))) if grid_span is not None else 1
            width = sum(scaled[col : min(col + span, len(scaled))])
            tc_w = tc_pr.find(qn("w:tcW"))
            if tc_w is None:
                tc_w = OxmlElement("w:tcW")
                tc_pr.append(tc_w)
            tc_w.set(qn("w:w"), str(width))
            tc_w.set(qn("w:type"), "dxa")
            col += span

    _set_table_tbl_w(table, target_twips)


def _table_grid_width_inches(table) -> float:
    twips = _table_grid_col_twips(table)
    return sum(twips) / 1440 if twips else 0.0


def _usable_page_width_inches(section) -> float:
    return (
        section.page_width.inches
        - section.left_margin.inches
        - section.right_margin.inches
    )


def _make_table_inline(table) -> None:
    tbl_pr = table._tbl.tblPr
    if tbl_pr is None:
        return
    floating = tbl_pr.find(qn("w:tblpPr"))
    if floating is not None:
        tbl_pr.remove(floating)


def _prune_table_to_column_count(table: Table, ncol: int) -> bool:
    current = len(table.columns)
    if current <= ncol:
        return False
    widths = _table_grid_col_twips(table)
    if len(widths) < current:
        return False
    new_widths = widths[:ncol]
    tbl = table._tbl
    for tr in tbl.findall(qn("w:tr")):
        tcs = tr.findall(qn("w:tc"))
        if len(tcs) != current:
            return False
        for tc in tcs[ncol:]:
            tr.remove(tc)
    _replace_table_grid_columns(table, new_widths)
    for row in table.rows:
        _apply_row_cell_widths_from_grid(row, new_widths)
    return True
