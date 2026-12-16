def duplicate_table_row(table: Table, template_row_index: int) -> _Row:
    """Append a copy of an existing row (preserves trPr / cell widths)."""
    template_tr = table.rows[template_row_index]._tr
    new_tr = deepcopy(template_tr)
    table._tbl.append(new_tr)
    return table.rows[-1]
def insert_table_row_before(table: Table, before_index: int, template_row_index: int) -> _Row:
    """Insert a row copy before *before_index*."""
    template_tr = table.rows[template_row_index]._tr
    new_tr = deepcopy(template_tr)
    table.rows[before_index]._tr.addprevious(new_tr)
    return table.rows[before_index]
def ensure_table_rows(
    table: Table,
    *,
    first_data_row: int,
    needed_data_rows: int,
    template_data_row: int | None = None,
) -> None:
    """
    Grow *table* so rows [first_data_row .. first_data_row+needed-1] exist.

    Clones *template_data_row* (defaults to first_data_row) for new rows.
    """
    if needed_data_rows <= 0:
        return
    clone_from = template_data_row if template_data_row is not None else first_data_row
    last_needed = first_data_row + needed_data_rows - 1
    while len(table.rows) <= last_needed:
        duplicate_table_row(table, clone_from)
def delete_table_row(table: Table, row_index: int) -> None:
    """Remove a row from *table* by index."""
    tr = table.rows[row_index]._tr
    table._tbl.remove(tr)
def delete_table_rows_range(table: Table, start_index: int, end_index: int) -> None:
    """Remove rows [start_index, end_index) — delete from bottom up."""
    if start_index >= end_index:
        return
    for idx in range(end_index - 1, start_index - 1, -1):
        delete_table_row(table, idx)
def remove_table(table: Table) -> None:
    """Remove a table from the document body."""
    element = table._element
    parent = element.getparent()
    if parent is not None:
        parent.remove(element)
def read_table_grid_column_widths(table: Table) -> list[int]:
    """Return w:tblGrid column widths in twips, or [] if missing."""
    grid = table._tbl.find(qn("w:tblGrid"))
    if grid is None:
        return []
    widths: list[int] = []
    for col in grid.findall(qn("w:gridCol")):
        raw = col.get(qn("w:w"))
        if raw:
            widths.append(int(raw))
    return widths
def _ensure_table_tbl_pr(table: Table):
    tbl = table._tbl
    doc_tbl_pr = tbl.tblPr
    if doc_tbl_pr is None:
        doc_tbl_pr = OxmlElement("w:tblPr")
        tbl.insert(0, doc_tbl_pr)
    return doc_tbl_pr
def set_table_tbl_w(table: Table, width_twips: int) -> None:
    """Set w:tblW so Word/PDF use the same outer width as tblGrid."""
    doc_tbl_pr = _ensure_table_tbl_pr(table)
    old_tbl_w = doc_tbl_pr.find(qn("w:tblW"))
    if old_tbl_w is not None:
        doc_tbl_pr.remove(old_tbl_w)
    tbl_w = OxmlElement("w:tblW")
    tbl_w.set(qn("w:w"), str(width_twips))
    tbl_w.set(qn("w:type"), "dxa")
    doc_tbl_pr.append(tbl_w)
def replace_table_grid_columns(table: Table, col_widths: list[int]) -> None:
    """Replace tblGrid and per-cell tcW with explicit column widths (twips)."""
    if not col_widths:
        return
    target_twips = sum(col_widths)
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
    set_table_tbl_w(table, target_twips)


def _sync_tr_height_from_reference(target_row, ref_row) -> None:
    ref_tr_pr = ref_row._tr.find(qn("w:trPr"))
    if ref_tr_pr is None:
        return
    ref_height = ref_tr_pr.find(qn("w:trHeight"))
    if ref_height is None:
        return
    target_tr = target_row._tr
    target_tr_pr = target_tr.find(qn("w:trPr"))
    if target_tr_pr is None:
        target_tr_pr = OxmlElement("w:trPr")
        target_tr.insert(0, target_tr_pr)
    old = target_tr_pr.find(qn("w:trHeight"))
    if old is not None:
        target_tr_pr.remove(old)
    target_tr_pr.append(deepcopy(ref_height))


def _sync_cell_tc_height_from_reference(target_cell, ref_cell) -> None:
    ref_tc_pr = ref_cell._tc.find(qn("w:tcPr"))
    if ref_tc_pr is None:
        return
    ref_h = ref_tc_pr.find(qn("w:tcH"))
    if ref_h is None:
        return
    target_tc_pr = target_cell._tc.get_or_add_tcPr()
    old = target_tc_pr.find(qn("w:tcH"))
    if old is not None:
        target_tc_pr.remove(old)
    target_tc_pr.append(deepcopy(ref_h))


def lock_table_layout_from_reference(target_table: Table, ref_table: Table) -> None:
    """Restore column grid, table width/indent, and row heights from reference."""
    ref_widths = read_table_grid_column_widths(ref_table)
    if ref_widths:
        replace_table_grid_columns(target_table, ref_widths)

    ref_tbl_pr = ref_table._tbl.tblPr
    if ref_tbl_pr is not None:
        ref_ind = ref_tbl_pr.find(qn("w:tblInd"))
        if ref_ind is not None:
            tgt_pr = _ensure_table_tbl_pr(target_table)
            old_ind = tgt_pr.find(qn("w:tblInd"))
            if old_ind is not None:
                tgt_pr.remove(old_ind)
            tgt_pr.append(deepcopy(ref_ind))

    if len(target_table.rows) != len(ref_table.rows):
        return
    for t_row, r_row in zip(target_table.rows, ref_table.rows):
        _sync_tr_height_from_reference(t_row, r_row)
        if len(t_row.cells) == len(r_row.cells):
            for t_cell, r_cell in zip(t_row.cells, r_row.cells):
                _sync_cell_tc_height_from_reference(t_cell, r_cell)


class CellBlock(TypedDict, total=False):
    text: str
    bold: bool
    align: WD_ALIGN_PARAGRAPH
    size_pt: float
    space_after_pt: float
    font_name: str
    color_hex: str
def apply_subtle_table_borders(
    table: Table,
    *,
    color: str = "D0D0D0",
    sz: int = 2,
) -> None:
    """Light single-line borders on all table edges (executive grid style)."""
    tbl = table._tbl
    tbl_pr = tbl.tblPr
    if tbl_pr is None:
        tbl_pr = OxmlElement("w:tblPr")
        tbl.insert(0, tbl_pr)
    existing = tbl_pr.find(qn("w:tblBorders"))
    if existing is not None:
        tbl_pr.remove(existing)
    borders = OxmlElement("w:tblBorders")
    color = (color or "D0D0D0").lstrip("#").upper()
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        element = OxmlElement(f"w:{edge}")
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), str(sz))
        element.set(qn("w:space"), "0")
        element.set(qn("w:color"), color)
        borders.append(element)
    tbl_pr.append(borders)
def apply_cell_shading(cell, fill_hex: str) -> None:
    """Set w:shd fill on a table cell (hex without #)."""
    fill = (fill_hex or "").lstrip("#").upper()
    if not fill:
        return
    tc_pr = cell._tc.get_or_add_tcPr()
    old = tc_pr.find(qn("w:shd"))
    if old is not None:
        tc_pr.remove(old)
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)
def set_cell_paragraph_alignment(cell, alignment: WD_ALIGN_PARAGRAPH) -> None:
    """Align all paragraphs in a cell."""
    for para in cell.paragraphs:
        para.alignment = alignment
def _apply_run_font_ooxml(
    run,
    *,
    name: str | None = None,
    size_pt: float | None = None,
    bold: bool | None = None,
    color_hex: str | None = None,
) -> None:
    r_pr = run._element.get_or_add_rPr()
    if name:
        r_fonts = r_pr.find(qn("w:rFonts"))
        if r_fonts is None:
            r_fonts = OxmlElement("w:rFonts")
            r_pr.insert(0, r_fonts)
        for attr in (qn("w:ascii"), qn("w:hAnsi"), qn("w:cs")):
            r_fonts.set(attr, name)
    if size_pt is not None:
        half = str(int(round(size_pt * 2)))
        for tag_name in ("w:sz", "w:szCs"):
            sz_el = r_pr.find(qn(tag_name))
            if sz_el is None:
                sz_el = OxmlElement(tag_name)
                r_pr.append(sz_el)
            sz_el.set(qn("w:val"), half)
    if bold is not None:
        b_el = r_pr.find(qn("w:b"))
        if bold:
            if b_el is None:
                r_pr.append(OxmlElement("w:b"))
        elif b_el is not None:
            r_pr.remove(b_el)
    if color_hex:
        color = color_hex.lstrip("#").upper()
        color_el = r_pr.find(qn("w:color"))
        if color_el is None:
            color_el = OxmlElement("w:color")
            r_pr.append(color_el)
        color_el.set(qn("w:val"), color)
def set_cell_multiblock(cell, blocks: list[CellBlock]) -> None:
    """Replace cell content with one paragraph per block (readable formula layout)."""
    filtered = [b for b in blocks if (b.get("text") or "").strip()]
    if not filtered:
        set_cell_text(cell, "")
        return
    while len(cell.paragraphs) > 1:
        p = cell.paragraphs[-1]._element
        p.getparent().remove(p)
    for idx, block in enumerate(filtered):
        text = (block.get("text") or "").strip()
        if idx == 0:
            para = cell.paragraphs[0] if cell.paragraphs else cell.add_paragraph()
            set_paragraph_text(para, "")
        else:
            para = cell.add_paragraph()
        align = block.get("align")
        if align is not None:
            para.alignment = align
        run = para.add_run(text)
        _apply_run_font_ooxml(
            run,
            name=block.get("font_name"),
            size_pt=block.get("size_pt"),
            bold=block.get("bold"),
            color_hex=block.get("color_hex"),
        )
        after = block.get("space_after_pt")
        if after is not None:
            para.paragraph_format.space_after = Pt(after)


def _norm_row_label(text: str) -> str:
    return " ".join((text or "").replace("\n", " ").split()).casefold().rstrip(".")


def find_table_row(table: Table, label: str) -> int | None:
    """Index of the row whose first cell matches *label*."""
    want = _norm_row_label(label)
    for index, row in enumerate(table.rows):
        if not row.cells:
            continue
        if _norm_row_label(row.cells[0].text) == want:
            return index
    return None


def _distinct_row_cells(row) -> list:
    cells = []
    seen: list = []
    for cell in row.cells:
        if any(cell._tc is previous for previous in seen):
            continue
        seen.append(cell._tc)
        cells.append(cell)
    return cells


def set_row_span_text(row, text: str) -> None:
    """Merge the row into one cell and set its text."""
    cells = row.cells
    if not cells:
        return
    master = cells[0]
    for cell in cells[1:]:
        if cell._tc is not master._tc:
            try:
                master.merge(cell)
            except ValueError:
                pass
    set_cell_text(master, text)


def insert_label_row_before(
    table: Table, before_label: str, label: str, value: str
) -> None:
    """Insert a label/value row before *before_label* when *label* is missing."""
    if find_table_row(table, label) is not None:
        return
    anchor = find_table_row(table, before_label)
    if anchor is None:
        return
    row = insert_table_row_before(table, anchor, anchor)
    cells = _distinct_row_cells(row)
    if cells:
        set_cell_text(cells[0], label)
    if len(cells) > 1:
        set_cell_text(cells[1], value)
    for extra in cells[2:]:
        set_cell_text(extra, "")


def insert_span_row_after_label(table: Table, label: str, text: str) -> None:
    """Insert a full-width row of *text* immediately under *label*."""
    index = find_table_row(table, label)
    if index is None:
        return
    note = (text or "").strip()
    if not note:
        return
    nxt = index + 1
    if nxt < len(table.rows) and _norm_row_label(table.rows[nxt].cells[0].text) == _norm_row_label(note):
        return
    if nxt >= len(table.rows):
        new_row = duplicate_table_row(table, index)
    else:
        new_row = insert_table_row_before(table, nxt, index)
    set_row_span_text(new_row, note)
