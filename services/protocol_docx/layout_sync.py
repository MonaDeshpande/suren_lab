"""Protocol DOCX part 4 (defs only; loaded into shared namespace)."""

def _apply_reference_page_margins(doc: Document) -> None:
    """Normalize section margins to match the protocol header/footer reference."""
    ref_path = _protocol_layout_reference_path()
    if not ref_path.exists():
        return
    ref_sec = Document(str(ref_path)).sections[0]
    for section in doc.sections:
        section.left_margin = ref_sec.left_margin
        section.right_margin = ref_sec.right_margin
        section.top_margin = ref_sec.top_margin
        section.bottom_margin = ref_sec.bottom_margin
        section.header_distance = ref_sec.header_distance
        section.footer_distance = ref_sec.footer_distance
def _nutrition_reference_tables() -> tuple[Document, Any, Any, Any, Any | None]:
    """Load Basic Nutrition template tables used for width normalization."""
    ref = Document(str(NUTRITION_TEMPLATE_PATH))
    header_ref = None
    if len(ref.sections) > 0 and ref.sections[0].header.tables:
        header_ref = ref.sections[0].header.tables[0]
    # Sample info, page-1 summary, and the first worksheet grid.
    required = (0, 1, 3)
    count = len(ref.tables)
    missing = next((index for index in required if index >= count), None)
    if missing is not None:
        raise IndexError(
            f"{NUTRITION_TEMPLATE_PATH.name} has {count} body table(s); "
            f"protocol layout needs table index {missing}."
        )
    return ref, ref.tables[0], ref.tables[1], ref.tables[3], header_ref
def _worksheet_third_column_header(table) -> str:
    """Return Unit or Readings for the third worksheet header cell."""
    if len(table.rows) < 2 or len(table.rows[0].cells) < 3:
        return "Readings"
    hdr_third = (table.rows[0].cells[2].text or "").strip().lower()
    if hdr_third == "unit":
        return "Unit"
    for row in table.rows[1:4]:
        if len(row.cells) < 3:
            continue
        c1 = (row.cells[1].text or "").strip().lower()
        c2 = (row.cells[2].text or "").strip().lower()
        if c2 in BARE_UNIT_PLACEHOLDERS and not c1.endswith(c2):
            return "Unit"
    return "Readings"
def _right_align_food_worksheet_readings(doc: Document) -> None:
    """Right-align filled food worksheet Readings cells. Water stays centered."""
    from services.docx_layout import set_cell_paragraph_alignment

    for table in doc.tables:
        if not _is_worksheet_table(table) or not table.rows:
            continue
        if _is_result_only_worksheet_table(table):
            continue
        hdr0 = (table.rows[0].cells[0].text or "").strip().lower()
        ncol = len(table.rows[0].cells)
        if "description" in hdr0 and ncol >= 2:
            reading_cols = [1] + ([2] if ncol >= 3 else [])
        elif hdr0.startswith("sr") and ncol >= 3:
            reading_cols = [2]
        else:
            continue
        for row in table.rows[1:]:
            if not row.cells:
                continue
            description_tc = row.cells[0]._tc
            for col in reading_cols:
                if col >= len(row.cells):
                    continue
                cell = row.cells[col]
                if cell._tc is description_tc:
                    continue
                if not (cell.text or "").strip():
                    continue
                set_cell_paragraph_alignment(cell, WD_ALIGN_PARAGRAPH.RIGHT)
def _normalize_food_worksheet_headers(doc: Document, sample: SampleRecord) -> None:
    """Label worksheet header rows (Description | Readings | Readings/Unit)."""
    if normalize_category(sample.category) == CATEGORY_WATER:
        return
    for table in doc.tables:
        if not _is_worksheet_table(table):
            continue
        if _is_result_only_worksheet_table(table):
            continue
        if len(table.rows) < 1:
            continue
        hdr0 = (table.rows[0].cells[0].text or "").strip().lower()
        cells = table.rows[0].cells
        if "description" in hdr0 and len(cells) >= 3:
            _set_cell(cells[0], "Description")
            _set_cell(cells[1], "Readings")
            _set_cell(cells[2], _worksheet_third_column_header(table))
        elif ("sr. no" in hdr0 or "sr no" in hdr0) and len(cells) >= 3:
            _set_cell(cells[0], "Sr. No.")
            _set_cell(cells[1], "Parameter")
            _set_cell(cells[2], "Reading")
def _normalize_food_protocol_table_widths(doc: Document) -> None:
    """
    Fit food-protocol tables to Basic Nutrition reference widths so PDF does not
    clip the Unit column after 1\" margins are applied.
    """
    if not NUTRITION_TEMPLATE_PATH.exists():
        return
    _, sample_ref, summary_ref, worksheet_ref, header_ref = _nutrition_reference_tables()
    sample_width = sum(_table_grid_col_twips(sample_ref))

    for table in doc.tables:
        if _is_uploaded_formula_layout_table(table):
            continue
        if _is_appearance_only_table(table):
            if sample_width:
                _set_table_single_column_width(table, sample_width)
        elif _is_sample_info_table(table):
            _replace_table_grid_from_reference(table, sample_ref)
        elif _is_summary_table(table):
            _replace_table_grid_from_reference(table, summary_ref)
        elif _is_worksheet_table(table):
            if len(table.columns) == len(worksheet_ref.columns):
                _replace_table_grid_from_reference(table, worksheet_ref)

    if header_ref is not None:
        for section in doc.sections:
            for table in section.header.tables:
                if table.rows and len(table.rows[0].cells) >= 6:
                    _replace_table_grid_from_reference(table, header_ref)
def _is_food_protocol_outer_box_table(table) -> bool:
    return (
        _is_appearance_only_table(table)
        or _is_sample_info_table(table)
        or _is_summary_table(table)
        or _is_worksheet_table(table)
    )
def _canonical_food_protocol_outer_frame() -> tuple[int, int]:
    """Return worksheet-reference outer width and left indent (twips)."""
    if not NUTRITION_TEMPLATE_PATH.exists():
        return 9990, -162
    _, _, _, worksheet_ref, _ = _nutrition_reference_tables()
    target_width = sum(_table_grid_col_twips(worksheet_ref)) or 9990
    target_ind = _table_tbl_ind_twips(worksheet_ref)
    if target_ind is None:
        target_ind = -162
    return target_width, target_ind
def _apply_food_protocol_outer_frame(
    table,
    target_width: int,
    target_ind: int,
) -> None:
    _scale_table_grid_to_width(table, target_width)
    _set_table_tbl_ind(table, target_ind)
    _make_table_inline(table)
def _unify_food_protocol_outer_boxes(doc: Document) -> None:
    """Force food-protocol tables to share one left edge and outer width."""
    if not NUTRITION_TEMPLATE_PATH.exists():
        return
    target_width, target_ind = _canonical_food_protocol_outer_frame()

    for table in doc.tables:
        if _is_uploaded_formula_layout_table(table):
            continue
        if _is_food_protocol_outer_box_table(table):
            _apply_food_protocol_outer_frame(table, target_width, target_ind)

    for section in doc.sections:
        for table in section.header.tables:
            if table.rows and len(table.rows[0].cells) >= 6:
                _apply_food_protocol_outer_frame(table, target_width, target_ind)
def _normalize_food_protocol_footer_layout(doc: Document) -> None:
    """Keep the copied reference footer. Body and header boxes still share one width."""
    _unify_food_protocol_outer_boxes(doc)
def _copy_table_layout_from_reference(table, ref_table) -> None:
    """Copy tblInd from Basic Nutrition reference; keep tables inline for PDF export."""
    ref_tbl_pr = ref_table._tbl.tblPr
    tbl = table._tbl
    doc_tbl_pr = tbl.tblPr
    if doc_tbl_pr is None:
        doc_tbl_pr = OxmlElement("w:tblPr")
        tbl.insert(0, doc_tbl_pr)

    old_ind = doc_tbl_pr.find(qn("w:tblInd"))
    if old_ind is not None:
        doc_tbl_pr.remove(old_ind)

    if ref_tbl_pr is not None:
        ref_ind = ref_tbl_pr.find(qn("w:tblInd"))
        if ref_ind is not None:
            doc_tbl_pr.append(deepcopy(ref_ind))

    _make_table_inline(table)
def _normalize_food_protocol_table_alignment(doc: Document) -> None:
    """Align food-protocol table left edges to Basic Nutrition reference."""
    if not NUTRITION_TEMPLATE_PATH.exists():
        return
    _, sample_ref, summary_ref, worksheet_ref, header_ref = _nutrition_reference_tables()

    for table in doc.tables:
        if _is_appearance_only_table(table):
            _copy_table_layout_from_reference(table, sample_ref)
        elif _is_sample_info_table(table):
            _copy_table_layout_from_reference(table, sample_ref)
        elif _is_summary_table(table):
            _copy_table_layout_from_reference(table, summary_ref)
        elif _is_worksheet_table(table):
            _copy_table_layout_from_reference(table, worksheet_ref)

    if header_ref is not None:
        for section in doc.sections:
            for table in section.header.tables:
                if table.rows and len(table.rows[0].cells) >= 6:
                    _copy_table_layout_from_reference(table, header_ref)
def _paragraph_is_empty(paragraph: Paragraph) -> bool:
    return not (paragraph.text or "").strip()
def _clear_paragraph_spacing(paragraph: Paragraph) -> None:
    p_pr = paragraph._element.get_or_add_pPr()
    spacing = p_pr.find(qn("w:spacing"))
    if spacing is not None:
        p_pr.remove(spacing)
def _strip_leading_body_spacers(doc: Document) -> None:
    """Drop empty leading body paragraphs left by the Jaggery template."""
    body = doc.element.body
    for child in list(body):
        if child.tag.endswith("tbl"):
            break
        if not child.tag.endswith("p"):
            break
        para = Paragraph(child, doc)
        if _paragraph_is_empty(para):
            _delete_paragraph(para)
        else:
            break
def _strip_paragraphs_between_summary_and_observation(doc: Document) -> None:
    """Remove Jaggery spacer paragraphs between the summary table and page 2."""
    summary = _find_summary_table(doc)
    if summary is None:
        return

    next_el = summary._tbl.getnext()
    while next_el is not None:
        if next_el.tag.endswith("p"):
            para = Paragraph(next_el, doc)
            text = (para.text or "").strip()
            if _is_observation_heading(text):
                break
            if text == "Result Table:":
                next_el = next_el.getnext()
                continue
            if not text:
                if _paragraph_has_page_break(next_el):
                    _clear_paragraph_spacing(para)
                    next_el = next_el.getnext()
                    continue
                to_remove = next_el
                next_el = next_el.getnext()
                parent = to_remove.getparent()
                if parent is not None:
                    parent.remove(to_remove)
                continue
            break
        if next_el.tag.endswith("tbl"):
            break
        next_el = next_el.getnext()
def _strip_empty_paragraphs_before_table(doc: Document, table) -> None:
    """Collapse blank spacer paragraphs immediately above a table."""
    prev = table._tbl.getprevious()
    while prev is not None:
        if prev.tag.endswith("tbl"):
            break
        if not prev.tag.endswith("p"):
            break
        para = Paragraph(prev, doc)
        if not _paragraph_is_empty(para):
            break
        to_remove = prev
        prev = prev.getprevious()
        parent = to_remove.getparent()
        if parent is not None:
            parent.remove(to_remove)
def _strip_worksheet_title_spacers(doc: Document) -> None:
    """Remove empty spacer paragraphs between section titles and worksheet tables."""
    seen_observation = False
    for child in doc.element.body:
        if child.tag.endswith("p"):
            text = (Paragraph(child, doc).text or "").strip()
            if _is_observation_heading(text):
                seen_observation = True
        elif child.tag.endswith("tbl") and seen_observation:
            table = Table(child, doc)
            if _is_worksheet_table(table):
                _strip_empty_paragraphs_before_table(doc, table)
def _drop_empty_paragraphs_before(doc: Document, element) -> None:
    """Remove blank lines directly above a section title. Keep a page break."""
    prev = element.getprevious()
    while prev is not None and prev.tag.endswith("p"):
        if _paragraph_is_page_break_only(prev):
            break
        if (Paragraph(prev, doc).text or "").strip():
            break
        to_remove = prev
        prev = prev.getprevious()
        parent = to_remove.getparent()
        if parent is not None:
            parent.remove(to_remove)
def _set_section_title_tight_spacing(paragraph: Paragraph) -> None:
    """Single spacing, no space above, a short gap before the worksheet."""
    _set_paragraph_single_line_spacing(paragraph, before=0, after=80)
    p_pr = paragraph._element.get_or_add_pPr()
    spacing = p_pr.find(qn("w:spacing"))
    if spacing is None:
        return
    for attr in ("w:beforeAutospacing", "w:beforeLines"):
        key = qn(attr)
        if key in spacing.attrib:
            del spacing.attrib[key]
def _tighten_food_observation_section_titles(doc: Document) -> None:
    """Put each test name on the first line of its page, under the header."""
    seen_observation = False
    for child in list(doc.element.body):
        if not child.tag.endswith("p"):
            continue
        para = Paragraph(child, doc)
        text = (para.text or "").strip()
        if _is_observation_heading(text):
            seen_observation = True
            continue
        if not seen_observation or not text or text == "Result Table:":
            continue
        first_line = text.split("\n", 1)[0].strip()
        if not _is_observation_section_title_line(first_line):
            continue
        _drop_empty_paragraphs_before(doc, child)
        _set_section_title_tight_spacing(para)
def _enable_suppress_spacing_at_top_of_page(doc: Document) -> None:
    """Do not draw paragraph spacing-before on the first line of a page."""
    settings = doc.settings.element
    compat = settings.find(qn("w:compat"))
    if compat is None:
        compat = OxmlElement("w:compat")
        settings.append(compat)
    flag = compat.find(qn("w:suppressSpacingAtTopOfPage"))
    if flag is None:
        flag = OxmlElement("w:suppressSpacingAtTopOfPage")
        compat.append(flag)
    flag.set(qn("w:val"), "true")
def _tighten_food_protocol_page1_spacing(doc: Document) -> None:
    """Reduce leftover vertical spacing on page-1 labels and tables."""
    summary = _find_summary_table(doc)
    for paragraph in doc.paragraphs:
        text = (paragraph.text or "").strip()
        if text == "Result Table:":
            _clear_paragraph_spacing(paragraph)
    if summary is not None:
        prev = summary._tbl.getprevious()
        if prev is not None and prev.tag.endswith("p"):
            para = Paragraph(prev, doc)
            if (para.text or "").strip() == "Result Table:":
                _clear_paragraph_spacing(para)
def _normalize_food_protocol_visual_layout(doc: Document) -> None:
    """Align tables and remove spacer paragraphs for Nutrition house style."""
    _normalize_food_protocol_table_alignment(doc)
    _strip_leading_body_spacers(doc)
    _tighten_food_protocol_page1_spacing(doc)
    _strip_paragraphs_between_summary_and_observation(doc)
    _strip_worksheet_title_spacers(doc)
def _normalize_jaggery_summary_headers(doc: Document, sample: SampleRecord) -> None:
    if normalize_category(sample.category) == CATEGORY_WATER or _is_food_protocol(
        sample
    ):
        return
    table = _find_summary_table(doc)
    if table is None or not table.rows:
        return
    cells = table.rows[0].cells
    for idx, label in enumerate(SUMMARY_HEADER_LABELS):
        if idx < len(cells):
            _set_cell(cells[idx], label)
BARE_UNIT_PLACEHOLDERS = frozenset(
    {"g", "ml", "%", "ppm", "—", "-", "ntu", "μs/cm", "us/cm"}
)
SECTION_TITLE_NUM_RE = re.compile(r"^\d+\.?\s*")
_OBSERVATION_SECTION_KEYWORDS = (
    "appearance",
    "moisture",
    "total ash",
    "total fat",
    "protein",
    "carbohydrate",
    "energy",
    "calories",
    "crude fibre",
    "crude fiber",
    "fibre",
    "fiber",
    "sugar",
    "sulphated",
    "acid insoluble",
    "extraneous",
    "invert",
    "reducing",
    "sucrose",
    "added color",
    "color",
)
def _is_observation_section_title_line(first_line: str) -> bool:
    """True for worksheet section headings (not calculation body paragraphs)."""
    raw = (first_line or "").strip()
    if not raw or _is_body_signature_paragraph(raw):
        return False
    lower = raw.lower()
    if lower.startswith("disclaimer") or lower == "result table:":
        return False
    if "0.014" in raw or "moisture + ash" in lower or "x 4" in lower:
        return False
    if len(raw) > 80 and ("=" in raw or "×" in raw or " x " in lower):
        return False
    # A worked line is part of the box. "6. Carbohydrate =" stays a title.
    if not SECTION_TITLE_NUM_RE.match(raw) and _is_unnumbered_calculation(raw):
        return False
    base = _strip_section_title_number(raw).strip().rstrip(":=").strip()
    if not base:
        return False
    head = base.lower()
    if raw.endswith(":") or (raw.endswith("=") and len(raw) <= 48):
        if any(head.startswith(k) or k in head for k in _OBSERVATION_SECTION_KEYWORDS):
            return True
        return len(raw) <= 40
    return any(head.startswith(k) for k in _OBSERVATION_SECTION_KEYWORDS)


def _is_unnumbered_calculation(raw: str) -> bool:
    """True for a formula caption or a worked line, not a test name."""
    lower = raw.lower()
    if "×" in raw or "÷" in raw or " x " in lower or " / " in raw:
        return True
    return "%" in raw and "=" in raw


def _water_template_summary_column_widths() -> list[int]:
    if not WATER_TEMPLATE_PATH.exists():
        return []
    ref = Document(str(WATER_TEMPLATE_PATH))
    if len(ref.tables) < 2:
        return []
    return _table_grid_col_twips(ref.tables[1])
def _water_template_footer_table():
    if not WATER_TEMPLATE_PATH.exists():
        return None
    ref = Document(str(WATER_TEMPLATE_PATH))
    if not ref.sections[0].footer.tables:
        return None
    return ref.sections[0].footer.tables[0]
def _water_template_worksheet_reference_table():
    """Canonical 3-column chemical worksheet grid (TDS table in water template)."""
    if not WATER_TEMPLATE_PATH.exists():
        return None
    ref = Document(str(WATER_TEMPLATE_PATH))
    if len(ref.tables) <= WATER_REF_TABLE_TDS:
        return None
    return ref.tables[WATER_REF_TABLE_TDS]
def _water_micro_appendix_reference_document() -> Document | None:
    if not WATER_POTABILITY_MICRO_APPENDIX_PATH.exists():
        return None
    return Document(str(WATER_POTABILITY_MICRO_APPENDIX_PATH))
def _water_micro_observation_reference_table():
    ref = _water_micro_appendix_reference_document()
    if ref is None:
        return None
    for table in ref.tables:
        if _is_water_micro_observation_table(table):
            return table
    return None
def _water_reference_document() -> Document | None:
    if not WATER_TEMPLATE_PATH.exists():
        return None
    return Document(str(WATER_TEMPLATE_PATH))
def _copy_table_borders_from_reference(table: Table, ref_table: Table) -> None:
    """Copy w:tblBorders from reference when present (template-preserving grid)."""
    ref_pr = ref_table._tbl.tblPr
    if ref_pr is None:
        return
    ref_borders = ref_pr.find(qn("w:tblBorders"))
    if ref_borders is None:
        return
    tbl = table._tbl
    tbl_pr = tbl.tblPr
    if tbl_pr is None:
        tbl_pr = OxmlElement("w:tblPr")
        tbl.insert(0, tbl_pr)
    existing = tbl_pr.find(qn("w:tblBorders"))
    if existing is not None:
        tbl_pr.remove(existing)
    tbl_pr.append(deepcopy(ref_borders))
def _sync_water_table_from_reference(table: Table, ref_table: Table) -> None:
    """Copy tblGrid, tblW, tblInd, and tblBorders from a reference water template table."""
    if len(table.columns) != len(ref_table.columns):
        return
    _replace_table_grid_from_reference(table, ref_table)
    _copy_table_layout_from_reference(table, ref_table)
    _copy_table_borders_from_reference(table, ref_table)
def _water_worksheet_reading_col(row) -> int:
    """Readings column index on 3-column Sr / Description / Readings worksheets."""
    return 2 if len(row.cells) >= 3 else 1
def _water_worksheet_ref_table_for_doc_table(
    doc: Document,
    table: Table,
) -> Table | None:
    """Pick the matching reference worksheet table by section title or shape."""
    ref = _water_reference_document()
    if ref is None:
        return None
    if (
        _is_worksheet_table(table)
        and len(table.columns) == 4
        and WATER_REF_PHYSICAL_TABLE_INDEX < len(ref.tables)
    ):
        return ref.tables[WATER_REF_PHYSICAL_TABLE_INDEX]

    title_para = _section_title_paragraph_for_table(doc, table)
    title_text = (title_para.text or "").upper() if title_para else ""
    if not title_text:
        hdr = table_text(table).upper()
        title_text = hdr

    for patterns, ref_idx in WATER_SECTION_TITLE_REF_TABLE:
        if any(p in title_text for p in patterns):
            if ref_idx < len(ref.tables):
                return ref.tables[ref_idx]

    if _is_worksheet_table(table) and len(table.columns) == 3:
        for ref_idx in WATER_REF_WORKSHEET_3COL_INDICES:
            if ref_idx < len(ref.tables) and len(ref.tables[ref_idx].columns) == 3:
                return ref.tables[ref_idx]
    return None
def _sync_water_body_tables_from_reference(doc: Document) -> None:
    """Align water body tables with reference/Water protocol 2025.docx (grids/indents only)."""
    ref = _water_reference_document()
    if ref is None:
        return

    if doc.tables and ref.tables:
        if len(doc.tables[0].columns) == len(ref.tables[0].columns):
            _sync_water_table_from_reference(doc.tables[0], ref.tables[0])

    if len(doc.tables) >= 2 and len(ref.tables) >= 2:
        summary = doc.tables[1]
        if len(summary.columns) == len(ref.tables[1].columns):
            _sync_water_table_from_reference(summary, ref.tables[1])

    repeat_iter = iter(WATER_REF_REPEAT_HEADER_INDICES)
    for table in doc.tables:
        if table is doc.tables[0] or (len(doc.tables) >= 2 and table is doc.tables[1]):
            continue
        if _is_water_micro_cca_table(table):
            continue
        if _is_water_micro_observation_table(table):
            micro_obs_ref = _water_micro_observation_reference_table()
            if micro_obs_ref is not None and len(table.columns) == len(
                micro_obs_ref.columns
            ):
                _sync_water_table_from_reference(table, micro_obs_ref)
            continue
        if _is_repeat_protocol_header_table(table):
            ref_idx = next(repeat_iter, None)
            if ref_idx is not None and ref_idx < len(ref.tables):
                if len(table.columns) == len(ref.tables[ref_idx].columns):
                    _sync_water_table_from_reference(table, ref.tables[ref_idx])
            continue
        ref_ws = _water_worksheet_ref_table_for_doc_table(doc, table)
        if ref_ws is not None:
            _sync_water_table_from_reference(table, ref_ws)
def _normalize_water_protocol_table_widths(doc: Document) -> None:
    """Deprecated uniform widths — use reference sync instead."""
    _sync_water_body_tables_from_reference(doc)
def _style_water_page1_metadata(table) -> None:
    from services.docx_layout import apply_cell_shading, apply_subtle_table_borders

    apply_subtle_table_borders(table, color=WATER_BORDER_COLOR, sz=2)
    _apply_worksheet_cell_padding(table)
    label_cols = (0, 2, 4)
    for row in table.rows:
        for col_idx, cell in enumerate(row.cells):
            if col_idx in label_cols:
                apply_cell_shading(cell, WATER_ZEBRA_FILL)
    if table.rows:
        for col_idx, cell in enumerate(table.rows[0].cells):
            if col_idx in (0, 2, 4):
                _apply_cell_font(
                    cell, WATER_TABLE_HEADER_FONT[0], WATER_TABLE_HEADER_FONT[1], bold=True
                )
            elif col_idx in (1, 3, 5):
                _apply_cell_font(
                    cell, WATER_TABLE_DATA_FONT[0], WATER_TABLE_DATA_FONT[1]
                )
                _set_cell_no_wrap(cell)
def _apply_water_header_band_row(table, row_index: int = 0) -> None:
    from services.docx_layout import apply_cell_shading, set_cell_paragraph_alignment

    if row_index >= len(table.rows):
        return
    name, size = WATER_TABLE_HEADER_FONT
    for cell in table.rows[row_index].cells:
        apply_cell_shading(cell, WATER_HEADER_FILL)
        set_cell_paragraph_alignment(cell, WD_ALIGN_PARAGRAPH.CENTER)
        for para in cell.paragraphs:
            for run in para.runs:
                _apply_run_font(run, name, size, bold=True)
                _apply_run_color(run, WATER_HEADER_TEXT_COLOR)
def _style_water_summary_table(table) -> None:
    from services.docx_layout import apply_subtle_table_borders, set_cell_paragraph_alignment

    apply_subtle_table_borders(table, color=WATER_BORDER_COLOR, sz=2)
    _apply_worksheet_cell_padding(table)
    _apply_water_header_band_row(table, 0)
    if len(table.rows) < 2:
        return
    align_by_col = {
        0: WD_ALIGN_PARAGRAPH.CENTER,
        1: WD_ALIGN_PARAGRAPH.LEFT,
        2: WD_ALIGN_PARAGRAPH.CENTER,
        3: WD_ALIGN_PARAGRAPH.RIGHT,
        4: WD_ALIGN_PARAGRAPH.CENTER,
    }
    for row in table.rows[1:]:
        for col_idx, cell in enumerate(row.cells):
            align = align_by_col.get(col_idx, WD_ALIGN_PARAGRAPH.LEFT)
            set_cell_paragraph_alignment(cell, align)
def _style_water_worksheet_table(table) -> None:
    from services.docx_layout import apply_subtle_table_borders, set_cell_paragraph_alignment

    apply_subtle_table_borders(table, color=WATER_BORDER_COLOR, sz=2)
    _apply_worksheet_cell_padding(table)
    if table.rows:
        _apply_water_header_band_row(table, 0)
    for row in table.rows[1:]:
        if not row.cells:
            continue
        set_cell_paragraph_alignment(row.cells[0], WD_ALIGN_PARAGRAPH.CENTER)
        if len(row.cells) > 1:
            set_cell_paragraph_alignment(row.cells[1], WD_ALIGN_PARAGRAPH.LEFT)
        if len(row.cells) > 2:
            set_cell_paragraph_alignment(row.cells[2], WD_ALIGN_PARAGRAPH.CENTER)
def _is_water_micro_observation_table(table) -> bool:
    if not table.rows:
        return False
    hdr = " ".join((c.text or "").strip() for c in table.rows[0].cells).lower()
    return "procedure" in hdr and "result" in hdr
def _is_water_micro_cca_table(table) -> bool:
    """MICRO(Water).docx body tables — keep their drawn grids."""
    blob = table_text(table).lower()
    return (
        "fssai" in blob
        or "ref. method" in blob
        or "sample preparation" in blob
        or "cca plate" in blob
    )
def _is_water_micro_metadata_table(table) -> bool:
    if not table.rows:
        return False
    hdr = " ".join((c.text or "").strip() for c in table.rows[0].cells).lower()
    return "sample name" in hdr and "procedure" not in hdr
def _style_water_observation_table(table) -> None:
    from services.docx_layout import apply_subtle_table_borders, set_cell_paragraph_alignment

    apply_subtle_table_borders(table, color=WATER_BORDER_COLOR, sz=2)
    _apply_worksheet_cell_padding(table)
    _apply_water_header_band_row(table, 0)
    align_by_col = {
        0: WD_ALIGN_PARAGRAPH.CENTER,
        1: WD_ALIGN_PARAGRAPH.LEFT,
        2: WD_ALIGN_PARAGRAPH.CENTER,
        3: WD_ALIGN_PARAGRAPH.RIGHT,
    }
    for row in table.rows[1:]:
        for col_idx, cell in enumerate(row.cells):
            set_cell_paragraph_alignment(
                cell, align_by_col.get(col_idx, WD_ALIGN_PARAGRAPH.LEFT)
            )
def _apply_water_protocol_visual_design(doc: Document) -> None:
    """Preserve template body styling — sync table geometry from reference only."""
    _sync_water_body_tables_from_reference(doc)
def _copy_water_footer_layout_from_reference(table, ref_table) -> None:
    """Copy footer tblInd and page-anchored tblpPr from the water reference."""
    ref_tbl_pr = ref_table._tbl.tblPr
    tbl = table._tbl
    doc_tbl_pr = tbl.tblPr
    if doc_tbl_pr is None:
        doc_tbl_pr = OxmlElement("w:tblPr")
        tbl.insert(0, doc_tbl_pr)

    for tag in ("w:tblInd", "w:tblpPr"):
        old = doc_tbl_pr.find(qn(tag))
        if old is not None:
            doc_tbl_pr.remove(old)

    if ref_tbl_pr is not None:
        ref_ind = ref_tbl_pr.find(qn("w:tblInd"))
        if ref_ind is not None:
            doc_tbl_pr.append(deepcopy(ref_ind))
        ref_float = ref_tbl_pr.find(qn("w:tblpPr"))
        if ref_float is not None:
            doc_tbl_pr.append(deepcopy(ref_float))
def _style_water_footer_tables(doc: Document) -> None:
    """Sync footer table column geometry from water template (no font/border overrides)."""
    footer_ref = _water_template_footer_table()
    if footer_ref is None:
        return
    for section in doc.sections:
        footers = [section.footer]
        if section.different_first_page_header_footer:
            footers.append(section.first_page_footer)
        for footer in footers:
            for table in footer.tables:
                if len(table.columns) == len(footer_ref.columns):
                    _replace_table_grid_from_reference(table, footer_ref)
                    _copy_water_footer_layout_from_reference(table, footer_ref)
def _is_water_protocol_footer_table(table: Table) -> bool:
    if len(table.rows) < 2 or len(table.columns) != 2:
        return False
    left = _cell_text(table.rows[1].cells[0]).lower()
    return "reviewed" in left and "approved" in left
def _contain_water_director_signature(cell) -> None:
    """Keep the inline director signature inside the lower approval cell.

    The picture is taller than a single text line. Single spacing lets Word
    draw it upward through the row border. atLeast line spacing (twips) makes
    the line box at least as tall as the image, and the row grows with it.
    """
    extents = cell._tc.findall(".//" + qn("wp:extent"))
    if not extents:
        return
    try:
        cy = int(extents[0].get("cy") or 0)
    except (TypeError, ValueError):
        return
    if cy <= 0:
        return
    # 1 twip = 635 EMU. Extra slack so the JPEG is not flush with the rule.
    line_twips = (cy + 634) // 635 + 80
    signature_para = None
    for para in cell.paragraphs:
        if para._p.findall(".//" + qn("w:drawing")):
            signature_para = para
            break
    if signature_para is None:
        return
    p_pr = signature_para._p.get_or_add_pPr()
    spacing = p_pr.find(qn("w:spacing"))
    if spacing is None:
        spacing = OxmlElement("w:spacing")
        p_pr.append(spacing)
    spacing.set(qn("w:before"), "0")
    spacing.set(qn("w:line"), str(line_twips))
    spacing.set(qn("w:lineRule"), "atLeast")

    tr = cell._tc.getparent()
    if tr is None:
        return
    tr_pr = tr.find(qn("w:trPr"))
    if tr_pr is None:
        tr_pr = OxmlElement("w:trPr")
        tr.insert(0, tr_pr)
    for old in list(tr_pr.findall(qn("w:trHeight"))):
        tr_pr.remove(old)
    # Director title stays on the single-spaced line under the signature.
    tr_height = OxmlElement("w:trHeight")
    tr_height.set(qn("w:val"), str(line_twips + 240))
    tr_height.set(qn("w:hRule"), "atLeast")
    tr_pr.append(tr_height)
def _restore_water_footer_director_approval(doc: Document) -> None:
    """Restore Reviewed & Approved director name, title, and signature from water template."""
    footer_ref = _water_template_footer_table()
    ref_doc = _water_reference_document()
    if footer_ref is None or ref_doc is None or len(footer_ref.rows) < 2:
        return
    ref_cell = footer_ref.rows[1].cells[1]
    ref_footer_part = ref_doc.sections[0].footer.part

    def _apply_to_footer(footer) -> None:
        footer_part = footer.part
        for table in footer.tables:
            if not _is_water_protocol_footer_table(table):
                continue
            _set_cell(table.rows[1].cells[0], "Reviewed & Approved by:")
            target_cell = table.rows[1].cells[1]
            _replace_table_cell_body_from_reference(target_cell, ref_cell)
            _remap_embedded_images(ref_footer_part, footer_part, target_cell._tc)
            _contain_water_director_signature(target_cell)

    for section in doc.sections:
        _apply_to_footer(section.footer)
        if section.different_first_page_header_footer:
            _apply_to_footer(section.first_page_footer)
def apply_water_template_header_footer(doc: Document) -> None:
    """Clone water template section header/footer (director footer + layout)."""
    ref = _water_reference_document()
    if ref is None:
        return
    ref_sec = ref.sections[0]
    ref_hdr_part = ref_sec.header.part
    ref_ftr_part = ref_sec.footer.part
    for section in doc.sections:
        section.header.is_linked_to_previous = False
        section.footer.is_linked_to_previous = False
        _copy_section_margins_from_reference(section, ref_sec)
        section.header_distance = ref_sec.header_distance
        section.footer_distance = ref_sec.footer_distance
        hdr_el = section.header._element
        for child in list(hdr_el):
            hdr_el.remove(child)
        hdr_map: dict[str, str] = {}
        for child in ref_sec.header._element:
            new_child = deepcopy(child)
            _remap_embedded_images(
                ref_hdr_part, section.header.part, new_child, hdr_map
            )
            hdr_el.append(new_child)
        ftr_el = section.footer._element
        for child in list(ftr_el):
            ftr_el.remove(child)
        ftr_map: dict[str, str] = {}
        for child in ref_sec.footer._element:
            new_child = deepcopy(child)
            _remap_embedded_images(
                ref_ftr_part, section.footer.part, new_child, ftr_map
            )
            ftr_el.append(new_child)
    _style_water_footer_tables(doc)
    _restore_water_footer_director_approval(doc)
def _apply_water_protocol_letterhead_and_footer(
    doc: Document,
    sample: SampleRecord,
    header: ProtocolHeader,
    *,
    micro_standalone: bool = False,
) -> None:
    """Water letterhead header/footer, director PNG, and header identity slots."""
    apply_water_template_header_footer(doc)
    _ensure_water_protocol_footers(doc)
    _ensure_water_protocol_section_headers(
        doc,
        sample,
        header,
        has_micro=False,
        micro_standalone=micro_standalone,
    )
def _split_worked_formula_line(worked_line: str) -> tuple[str, str]:
    line = (worked_line or "").strip()
    if not line or "=" not in line:
        return line, ""
    lhs, rhs = line.rsplit("=", 1)
    return lhs.strip(), rhs.strip()
def _set_water_tc_width_twips(tc, width_twips: int) -> None:
    tc_pr = tc.get_or_add_tcPr()
    tc_w = tc_pr.find(qn("w:tcW"))
    if tc_w is None:
        tc_w = OxmlElement("w:tcW")
        tc_pr.append(tc_w)
    tc_w.set(qn("w:w"), str(width_twips))
    tc_w.set(qn("w:type"), "dxa")
def _split_water_worksheet_sr_description(row, sr_label: str = "") -> None:
    """Split horizontally merged Sr.No + Description cells on water worksheets."""
    if len(row.cells) < 2:
        return
    if row.cells[0]._tc is not row.cells[1]._tc:
        return
    tc0 = row.cells[0]._tc
    tr = tc0.getparent()
    if tr is None:
        return

    tc_pr = tc0.get_or_add_tcPr()
    grid_span = tc_pr.find(qn("w:gridSpan"))
    if grid_span is not None:
        tc_pr.remove(grid_span)
    col_widths = list(WATER_WORKSHEET_COL_WIDTHS_TWIPS)
    parent_table = getattr(row, "_parent", None)
    if parent_table is not None:
        grid_w = _table_grid_col_twips(parent_table)
        if len(grid_w) >= 2:
            col_widths = grid_w
    _set_water_tc_width_twips(tc0, col_widths[0])

    new_tc = OxmlElement("w:tc")
    new_tc_pr = OxmlElement("w:tcPr")
    new_tc.append(new_tc_pr)
    _set_water_tc_width_twips(new_tc, col_widths[1])
    new_tc.append(OxmlElement("w:p"))

    insert_at = list(tr).index(tc0) + 1
    tr.insert(insert_at, new_tc)

    if sr_label:
        _set_cell(row.cells[0], sr_label)
    else:
        sr_text = (_cell_text(row.cells[0]) or "").strip().split("\n", 1)[0].strip()
        if sr_text and len(sr_text) <= 8:
            _set_cell(row.cells[0], sr_text)
def _ensure_water_worksheet_table_grid(table, ref_table: Table | None = None) -> None:
    if ref_table is not None and len(table.columns) == len(ref_table.columns):
        _sync_water_table_from_reference(table, ref_table)
        return
    ref = _water_template_worksheet_reference_table()
    if ref is not None and len(table.columns) == len(ref.columns):
        _sync_water_table_from_reference(table, ref)
def _water_calculation_reading_text(
    worked_line: str,
    subst: str,
    final: str,
) -> str:
    """Single horizontal line for water worksheet Readings (no operator column-wrap)."""
    horizontal = (worked_line or "").strip()
    if horizontal and final:
        if "=" in horizontal:
            lhs, _rhs = horizontal.rsplit("=", 1)
            horizontal = f"{lhs.strip()} = {final}"
        else:
            horizontal = f"{horizontal} = {final}"
    elif final:
        horizontal = final
    elif subst:
        horizontal = subst.strip()
        if final and "=" not in horizontal:
            horizontal = f"{horizontal} = {final}"
    return horizontal
def _set_water_calculation_cell(
    row,
    worked_line: str,
    answer: str,
    unit: str,
    *,
    preserve_description: bool = True,
    skip_sr_description_split: bool = False,
) -> None:
    from services.docx_layout import set_cell_multiblock, set_cell_paragraph_alignment

    reading_col = 2
    if reading_col >= len(row.cells):
        return
    if not skip_sr_description_split and not _water_row_sr_description_merged(row):
        _split_water_worksheet_sr_description(row)

    subst, result_tail = _split_worked_formula_line(worked_line)
    final = (answer or result_tail or "").strip()
    if final and unit:
        final = _suffix_unit(final, unit) or final

    if not preserve_description:
        desc_col = _water_formula_description_col(row)
        if desc_col < len(row.cells):
            _set_cell(row.cells[desc_col], "")

    reading_text = _water_calculation_reading_text(worked_line, subst, final)
    if reading_text:
        reading_cell = row.cells[reading_col]
        _reset_water_readings_cell_paragraph_layout(reading_cell)
        _set_cell_no_wrap(reading_cell)
        set_cell_multiblock(
            reading_cell,
            [
                {
                    "text": reading_text,
                    "font_name": WATER_BODY_FONT,
                    "size_pt": WATER_TABLE_DATA_FONT[1],
                    "bold": bool(final),
                    "align": WD_ALIGN_PARAGRAPH.CENTER,
                    "space_after_pt": 2,
                }
            ],
        )

    if row.cells:
        set_cell_paragraph_alignment(row.cells[0], WD_ALIGN_PARAGRAPH.CENTER)
    for cell in row.cells:
        for para in cell.paragraphs:
            _set_paragraph_cell_spacing(
                para,
                before=_WATER_STRUCT_SPACING_TWIPS,
                after=_WATER_STRUCT_SPACING_TWIPS,
            )
            if (para.text or "").strip():
                _set_paragraph_keep_with_next(para)
                _set_paragraph_keep_lines(para)
def _water_table_index(doc: Document, table) -> int | None:
    target = table._tbl
    for idx, candidate in enumerate(doc.tables):
        if candidate._tbl is target:
            return idx
    return None
def _water_calculation_row_groups(doc: Document, table) -> list[list[int]]:
    """Formula row groups for one worksheet (Ca separate from CaCO3, and so on)."""
    table_idx = _water_table_index(doc, table)
    if table_idx is None:
        return []
    groups: list[list[int]] = []
    seen: set[tuple[int, ...]] = set()
    for _key, (idx, rows) in WATER_WORKSHEET_FORMULAS.items():
        if idx != table_idx:
            continue
        key = tuple(rows)
        if key in seen:
            continue
        seen.add(key)
        groups.append(list(rows))
    groups.sort(key=lambda rows: rows[0] if rows else 0)
    return groups
def _keep_water_calculation_group_together(table, row_indices: list[int]) -> None:
    """Keep one calculation on a single page; allow a break after the group."""
    paras: list[Paragraph] = []
    for row_idx in row_indices:
        if row_idx >= len(table.rows):
            continue
        row = table.rows[row_idx]
        _set_row_cant_split(row)
        for cell in row.cells:
            for para in cell.paragraphs:
                if (para.text or "").strip():
                    _set_paragraph_keep_lines(para)
                    paras.append(para)
    if len(paras) >= 2:
        _chain_keep_with_next(paras)
    if paras:
        _clear_paragraph_keep_with_next(paras[-1])
def _clear_keep_next_outside_calculation_groups(table, groups: list[list[int]]) -> None:
    grouped = {idx for group in groups for idx in group}
    for row_idx, row in enumerate(table.rows):
        if row_idx in grouped:
            continue
        for cell in row.cells:
            for para in cell.paragraphs:
                _clear_paragraph_keep_with_next(para)
def _apply_water_calculation_group_layout(doc: Document, table) -> bool:
    """Apply per-calculation keep-together. Return True when groups were found."""
    groups = _water_calculation_row_groups(doc, table)
    if not groups:
        return False
    _clear_keep_next_outside_calculation_groups(table, groups)
    for group in groups:
        _keep_water_calculation_group_together(table, group)
    return True
def _apply_water_formula_row_layout(table, row_indices: list[int]) -> None:
    """Keep TDS/chloride/alkalinity formula rows from splitting across columns/pages."""
    for row_idx in row_indices:
        if row_idx >= len(table.rows):
            continue
        row = table.rows[row_idx]
        _set_row_cant_split(row)
        for cell in row.cells:
            for para in cell.paragraphs:
                if (para.text or "").strip():
                    _set_paragraph_keep_with_next(para)
                    _set_paragraph_keep_lines(para)
def _water_formula_row_indices_in_table(table) -> list[int]:
    """Detect filled calculation rows on a 3-column water worksheet."""
    indices: list[int] = []
    for row_idx, row in enumerate(table.rows):
        if row_idx == 0 or len(row.cells) < 3:
            continue
        desc_col = _water_formula_description_col(row)
        desc = _cell_text(row.cells[desc_col]).strip()
        reading = _cell_text(row.cells[2]).strip()
        if desc or reading:
            indices.append(row_idx)
    return indices
def _apply_water_formula_groups_by_index(doc: Document) -> None:
    """Keep each mapped calculation together, including tables that are not worksheets."""
    grouped: dict[int, list[list[int]]] = {}
    for _key, (idx, rows) in WATER_WORKSHEET_FORMULAS.items():
        bucket = grouped.setdefault(idx, [])
        if list(rows) not in bucket:
            bucket.append(list(rows))
    for idx, groups in grouped.items():
        if idx >= len(doc.tables):
            continue
        table = doc.tables[idx]
        for row in table.rows:
            _set_row_cant_split(row)
        _clear_keep_next_outside_calculation_groups(table, groups)
        for group in groups:
            _keep_water_calculation_group_together(table, group)
def _apply_water_observation_worksheet_layout(doc: Document) -> None:
    """cantSplit on worksheet rows; each calculation group stays on one page."""
    for _title, table, is_appearance in _iter_observation_worksheet_tables(doc):
        if is_appearance:
            continue
        for row in table.rows:
            _set_row_cant_split(row)
        if _apply_water_calculation_group_layout(doc, table):
            continue
        formula_rows = _water_formula_row_indices_in_table(table)
        if formula_rows:
            _apply_water_formula_row_layout(table, formula_rows)
    _apply_water_formula_groups_by_index(doc)
def _water_signature_reference_layout() -> list[Any]:
    """Three-line Analyzed By block from the water protocol footer."""
    footer_xml = _water_template_footer_signature_paragraph_xml(use_first_page=False)
    if len(footer_xml) >= 3:
        return footer_xml
    if WATER_TEMPLATE_PATH.exists():
        ref = Document(str(WATER_TEMPLATE_PATH))
        for i, para in enumerate(ref.paragraphs):
            if not (para.text or "").strip().lower().startswith("analyzed by"):
                continue
            if i + 2 < len(ref.paragraphs):
                return [
                    deepcopy(ref.paragraphs[j]._p) for j in range(i, i + 3)
                ]
    if NUTRITION_TEMPLATE_PATH.exists():
        ref = Document(str(NUTRITION_TEMPLATE_PATH))
        para_xml, _width = _signature_reference_layout()
        if para_xml:
            return list(para_xml)
    return []
