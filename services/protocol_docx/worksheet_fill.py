"""Protocol DOCX part 7 (defs only; loaded into shared namespace)."""

def _water_formula_symbolic_for_row(
    i: int,
    row_indices: list[int],
    lines: list[str],
    display_formula: str,
    ref_table: Table | None,
    ri: int,
) -> str:
    if i < len(lines):
        return lines[i]
    if ref_table is not None and ri < len(ref_table.rows):
        ref_row = ref_table.rows[ri]
        desc_col = _water_formula_description_col(ref_row)
        if desc_col < len(ref_row.cells):
            ref_text = _cell_text(ref_row.cells[desc_col]).strip()
            if ref_text:
                return ref_text
    if i == 0:
        return lines[0] if lines else display_formula
    return ""
def _body_element_document_index(doc: Document, element) -> int | None:
    siblings = list(doc.element.body)
    try:
        return siblings.index(element)
    except ValueError:
        return None
def _paragraph_is_in_micro_section(doc: Document, paragraph: Paragraph) -> bool:
    block = _water_micro_block_tables(doc)
    if block is None:
        return False
    start_el = _micro_block_start_element(doc, block[0])
    para_idx = _body_element_document_index(doc, paragraph._element)
    start_idx = _body_element_document_index(doc, start_el)
    if para_idx is None or start_idx is None:
        return False
    return para_idx >= start_idx
def _fill_water_template_signature_blocks(
    doc: Document,
    sample: SampleRecord,
    header: ProtocolHeader,
) -> None:
    """Fill Analyzed By / analyst name / date; preserve two-column Checked By layout."""
    today = _protocol_signature_date_today()
    paras = list(doc.paragraphs)
    idx = 0
    block_num = 0
    while idx < len(paras):
        text = (paras[idx].text or "").strip()
        if not _paragraph_starts_analyzed_by(text):
            idx += 1
            continue
        in_micro = _paragraph_is_in_micro_section(doc, paras[idx])
        analyst = (
            _protocol_micro_analyst(sample, header)
            if in_micro
            else _protocol_chemical_analyst(sample, header)
        )
        _replace_signature_left_preserve_right(paras[idx], "Analyzed By:")
        if idx + 1 < len(paras):
            name_para = paras[idx + 1]
            _replace_signature_left_preserve_right(
                name_para, analyst or "Name"
            )
        if idx + 2 < len(paras):
            date_para = paras[idx + 2]
            _replace_signature_left_preserve_right(date_para, today)
        elif block_num == 0 and idx + 1 < len(paras):
            para_xml = _water_signature_reference_layout()
            if len(para_xml) >= 3:
                dated = _insert_signature_paragraphs_after(
                    doc,
                    paras[idx + 1]._element,
                    [para_xml[2]],
                    [today],
                )
                if dated:
                    _replace_signature_left_preserve_right(dated[0], today)
                    _keep_signature_lines_together(dated)
            paras = list(doc.paragraphs)
        block_num += 1
        idx += 3
def _fill_water_body_signature_paragraphs(
    doc: Document,
    sample: SampleRecord,
    header: ProtocolHeader,
) -> None:
    _fill_water_template_signature_blocks(doc, sample, header)
def _copy_section_margins_from_reference(target, ref_section) -> None:
    target.left_margin = ref_section.left_margin
    target.right_margin = ref_section.right_margin
    target.top_margin = ref_section.top_margin
    target.bottom_margin = ref_section.bottom_margin
def _fill_water_micro_signature_paragraphs(
    doc: Document,
    signature_paragraphs: list[Paragraph],
    sample: SampleRecord,
    header: ProtocolHeader,
) -> None:
    analyst = _protocol_micro_analyst(sample, header)
    today = _protocol_signature_date_today()
    if not signature_paragraphs:
        return
    paras = signature_paragraphs[:3]
    if paras:
        text = (paras[0].text or "").strip()
        if "checked by" in text.lower():
            _replace_signature_left_preserve_right(paras[0], "Analyzed By:")
        else:
            _set_paragraph_text(paras[0], "Analyzed By:")
    if len(paras) > 1:
        _replace_signature_left_preserve_right(
            paras[1], analyst or "Name"
        )
    if len(paras) > 2:
        date_text = (paras[2].text or "").strip().lower()
        if "dated signature" in date_text or "technical manager" in date_text:
            _replace_signature_left_preserve_right(paras[2], today)
        else:
            _set_paragraph_text(paras[2], today)
def _prune_worksheet_tables(
    doc: Document,
    blocks: list[tuple[list[int], list[str], list[str]]],
    conducted: set[str],
    *,
    keep_appearance_block: bool = False,
    water: bool = False,
) -> None:
    """Drop worksheet tables (and section titles) for tests that were not conducted."""
    blocks_to_remove: list[tuple[list[int], list[str], list[str]]] = []
    for indices, keys, title_patterns in blocks:
        key_set = set(keys)
        if keys == ["appearance"]:
            if keep_appearance_block or conducted.intersection(keys):
                continue
        elif key_set and key_set <= FOOD_SUGAR_TEMPLATE_KEYS:
            # Shared Fehling boxes are replaced by one uploaded section per test.
            sugar_patterns = list(title_patterns)
            if not any(pat.upper() == "SUGAR" for pat in sugar_patterns):
                sugar_patterns.append("SUGAR")
            blocks_to_remove.append((indices, keys, sugar_patterns))
            continue
        elif conducted.intersection(keys):
            continue
        blocks_to_remove.append((indices, keys, title_patterns))

    if not blocks_to_remove:
        return

    all_tables = list(doc.tables)
    for indices, _keys, title_patterns in sorted(
        blocks_to_remove,
        key=lambda b: max(b[0]),
        reverse=True,
    ):
        tables_in_block = [all_tables[i] for i in indices if i < len(all_tables)]
        if title_patterns and tables_in_block:
            # Use the worksheet table (last in block), not the repeat header.
            title_table = tables_in_block[-1]
            para = _section_title_paragraph_before_table(
                doc, title_table, title_patterns
            )
            if para:
                _delete_paragraph(para)
        for table in reversed(tables_in_block):
            if water:
                _remove_water_signature_paragraphs_after_table(doc, table)
                _remove_repeat_header_before_table(doc, table)
            _delete_table(table)


def _heading_title_base(first_line: str) -> str:
    return _strip_section_title_number(first_line).strip().rstrip(":=").strip()


def _heading_matches_excluded_patterns(
    first_line: str,
    excluded_title_patterns: list[tuple[str, ...]],
) -> bool:
    """True when a test heading belongs to a test that was not selected."""
    if not _is_observation_test_heading(first_line):
        return False
    upper = first_line.upper()
    return any(
        pat in upper
        for patterns in excluded_title_patterns
        for pat in patterns
    )


def _heading_belongs_to_included_test(first_line: str, included: set[str]) -> bool:
    """Keep a heading that names a test still on the protocol.

    Added/total sugar and invert/reducing/sucrose both use a Sugar heading.
    An unused block's ``SUGAR`` pattern must not delete the conducted section.
    """
    base = _heading_title_base(first_line).upper()
    if not base:
        return False
    for key, title in _WORKSHEET_SECTION_TITLES.items():
        if key not in included:
            continue
        token = title.upper().rstrip(":=").strip()
        if token and base == token:
            return True
    upper = first_line.upper()
    for _indices, keys, patterns in FOOD_PRUNE_BLOCKS:
        if not included.intersection(keys):
            continue
        if any(pat.upper() in upper for pat in patterns):
            return True
    return False


def _nutrition_section_heading_excluded(first_line: str, included: set[str]) -> bool:
    """Carbohydrate, energy, and protein headings are not worksheet tables."""
    base = _heading_title_base(first_line).lower()
    if base.startswith("carbohydrate") and "carbohydrate" not in included:
        return True
    if base.startswith("energy") and "calories" not in included:
        return True
    if base.startswith("total protein") and "protein" not in included:
        return True
    if base == "protein" and "protein" not in included:
        return True
    return False


def _nutrition_formula_paragraph_excluded(
    text: str,
    first_line: str,
    included: set[str],
) -> bool:
    """Protein, carbohydrate, and energy lines kept only when that test was selected."""
    lower = text.lower()
    if "protein" not in included and (
        lower.strip().startswith("total protein")
        or "nitrogen content" in lower
        or "normality of naoh" in lower
        or "normality of hcl" in lower
    ):
        return True
    if "carbohydrate" not in included and (
        _is_nutrition_paragraph_formula_heading(first_line)
        or "moisture + ash + fat + protein" in lower
    ):
        return True
    if "calories" not in included and (
        _is_nutrition_body_formula_paragraph(text)
        and ("energy" in lower or "x 4" in lower)
    ):
        return True
    return False


def _prune_food_paragraph_sections(doc: Document, included: set[str]) -> None:
    """Remove observation sections for tests not in the protocol, including the box."""
    excluded_title_patterns: list[tuple[str, ...]] = []
    for _indices, keys, title_patterns in FOOD_PRUNE_BLOCKS:
        if included.intersection(keys):
            continue
        if title_patterns:
            excluded_title_patterns.append(tuple(title_patterns))

    seen_observation = False
    removing_section = False
    to_remove = []
    for child in list(doc.element.body):
        if child.tag.endswith("tbl"):
            if seen_observation and removing_section:
                to_remove.append(child)
            continue
        if not child.tag.endswith("p"):
            continue
        text = (Paragraph(child, doc).text or "").strip()
        if _is_observation_heading(text):
            seen_observation = True
            removing_section = False
            continue
        if not seen_observation or text == "Result Table:":
            continue
        if not text:
            if removing_section:
                to_remove.append(child)
            continue
        if _observation_block_ends(text):
            removing_section = False
            continue
        first_line = text.split("\n", 1)[0].strip()
        upper_first = first_line.upper()
        if _is_observation_test_heading(first_line):
            excluded_hit = _heading_matches_excluded_patterns(
                first_line, excluded_title_patterns
            )
            if excluded_hit and not _heading_belongs_to_included_test(
                first_line, included
            ):
                removing_section = True
                to_remove.append(child)
            elif _nutrition_section_heading_excluded(first_line, included):
                removing_section = True
                to_remove.append(child)
            else:
                removing_section = False
            continue
        if removing_section or _nutrition_formula_paragraph_excluded(
            text, first_line, included
        ):
            to_remove.append(child)
            continue
        if any(
            pat in upper_first
            for patterns in excluded_title_patterns
            for pat in patterns
        ):
            to_remove.append(child)

    for element in to_remove:
        parent = element.getparent()
        if parent is not None:
            parent.remove(element)


def _remove_repeat_protocol_headers(doc: Document) -> None:
    """Remove mini Protocol No repeat tables between worksheet sections."""
    all_tables = list(doc.tables)
    for table in reversed(all_tables):
        if table is all_tables[0]:
            continue
        if _is_repeat_protocol_header_table(table):
            _delete_table(table)
def _apply_keep_with_next_to_row(row, *, skip_if_last: bool) -> None:
    """Chain row paragraphs with keepWithNext so blocks stay on one page."""
    if skip_if_last:
        return
    for cell in row.cells:
        for para in cell.paragraphs:
            if (para.text or "").strip():
                _set_paragraph_keep_with_next(para)
def _section_title_paragraph_for_table(doc: Document, table) -> Paragraph | None:
    """Return the non-empty section title paragraph immediately above a table."""
    prev = table._tbl.getprevious()
    while prev is not None:
        if prev.tag.endswith("tbl"):
            break
        if prev.tag.endswith("p"):
            para = Paragraph(prev, doc)
            text = (para.text or "").strip()
            if not text or text == "Result Table:" or _is_observation_heading(text):
                prev = prev.getprevious()
                continue
            if _is_body_signature_paragraph(text):
                return None
            first_line = text.split("\n", 1)[0].strip()
            if _is_observation_section_title_line(first_line) or text.endswith(":"):
                return para
            if "dry basis" in text.lower():
                return para
        prev = prev.getprevious()
    return None
def _iter_observation_worksheet_tables(doc: Document) -> list[tuple[Paragraph | None, Table, bool]]:
    """(title, table, is_appearance_only) in document order after OBSERVATION TABLE."""
    blocks: list[tuple[Paragraph | None, Table, bool]] = []
    seen_observation = False
    for child in doc.element.body:
        if child.tag.endswith("p"):
            text = (Paragraph(child, doc).text or "").strip()
            if _is_observation_heading(text):
                seen_observation = True
            continue
        if not seen_observation or not child.tag.endswith("tbl"):
            continue
        table = Table(child, doc)
        if _is_summary_table(table) or _is_repeat_protocol_header_table(table):
            continue
        if _is_sample_info_table(table):
            continue
        if _is_worksheet_table(table) or _is_appearance_only_table(table):
            title = _section_title_paragraph_for_table(doc, table)
            blocks.append(
                (title, table, _is_appearance_only_table(table))
            )
    return blocks
def _apply_water_worksheet_block_keep_together(
    doc: Document,
    title: Paragraph | None,
    table: Table,
) -> None:
    """Keep the full worksheet (title + all rows) on one page when it fits."""
    _make_table_inline(table)
    for row in table.rows:
        _set_row_cant_split(row)
        _apply_keep_with_next_to_row(row, skip_if_last=False)
    chain: list[Paragraph] = []
    if title is not None:
        chain.append(title)
    chain.extend(_paragraphs_in_table(table))
    if chain:
        _chain_keep_with_next(chain)
        _set_paragraph_keep_lines(chain[-1])
        _clear_paragraph_keep_with_next(chain[-1])
def _apply_water_worksheet_page_layout(doc: Document) -> None:
    """
    Keep each water chemical worksheet (title + table) on one page when it fits.

    Mirrors food ``_apply_worksheet_page_layout`` without per-section page breaks.
    """
    for paragraph in doc.paragraphs:
        if _is_observation_heading((paragraph.text or "").strip()):
            _set_paragraph_keep_with_next(paragraph)
            break

    for title, table, is_appearance in _iter_observation_worksheet_tables(doc):
        if is_appearance:
            continue
        _apply_water_worksheet_block_keep_together(doc, title, table)

    for table in doc.tables:
        if not _is_water_physical_parameters_table(table):
            continue
        title = _section_title_paragraph_for_table(doc, table)
        _apply_water_worksheet_block_keep_together(doc, title, table)
        break
def _apply_water_micro_block_page_layout(doc: Document) -> None:
    """Keep micro metadata + observation rows together without oversized page gaps."""
    block = _water_micro_block_tables(doc)
    if block is None:
        return
    meta0, meta1, obs = block
    title = _paragraph_before_micro_observation_title(doc, meta0)
    for table in (meta0, meta1):
        if table is None:
            continue
        _make_table_inline(table)
    _make_table_inline(obs)
    last_obs_row = len(obs.rows) - 1
    for ri, row in enumerate(obs.rows):
        _set_row_cant_split(row)
        _apply_keep_with_next_to_row(row, skip_if_last=(ri == last_obs_row))
    chain: list[Paragraph] = []
    if title is not None:
        chain.append(title)
    for table in (meta0, meta1, obs):
        if table is None:
            continue
        chain.extend(_paragraphs_in_table(table))
    if chain:
        _chain_keep_with_next(chain)
        _set_paragraph_keep_lines(chain[-1])
def _iter_food_protocol_section_starts(
    doc: Document,
) -> list[tuple[Paragraph | None, Any]]:
    """Section title paragraph (if any) and anchor element, after OBSERVATION TABLE."""
    starts: list[tuple[Paragraph | None, Any]] = []
    seen_observation = False
    for child in doc.element.body:
        if child.tag.endswith("p"):
            para = Paragraph(child, doc)
            text = (para.text or "").strip()
            if not text:
                continue
            if _is_observation_heading(text):
                seen_observation = True
                continue
            if not seen_observation or text == "Result Table:":
                continue
            first_line = text.split("\n", 1)[0].strip()
            if _is_observation_section_title_line(first_line):
                starts.append((para, child))
        elif child.tag.endswith("tbl") and seen_observation:
            table = Table(child, doc)
            if _is_summary_table(table) or _is_sample_info_table(table):
                continue
            if _is_repeat_protocol_header_table(table):
                continue
            if _is_worksheet_table(table) or _is_appearance_only_table(table):
                title = _section_title_paragraph_for_table(doc, table)
                starts.append((title, child))
    return starts


def _remove_food_worksheet_template_signatures(doc: Document) -> None:
    """Drop template Analysed/Checked blocks between food worksheet sections."""
    for _title, table, _is_app in _iter_observation_worksheet_tables(doc):
        _remove_water_signature_paragraphs_after_table(doc, table)


def _paragraph_has_page_break_before_property(paragraph_el) -> bool:
    if paragraph_el is None or not paragraph_el.tag.endswith("p"):
        return False
    p_pr = paragraph_el.find(qn("w:pPr"))
    if p_pr is None:
        return False
    return p_pr.find(qn("w:pageBreakBefore")) is not None


def _prev_sibling_is_page_break_only(element) -> bool:
    prev = element.getprevious()
    return prev is not None and prev.tag.endswith("p") and _paragraph_is_page_break_only(prev)


def _apply_worksheet_section_page_breaks(doc: Document) -> None:
    """
    Start each worksheet section (after the first worksheet) on a new page so
    paired blocks (e.g. TOTAL ASH + Total Fat) do not split awkwardly.
    """
    first_section = True
    for title, anchor_el in _iter_food_protocol_section_starts(doc):
        if not first_section:
            if title is not None:
                if not _paragraph_has_page_break_before_property(title._element):
                    if not _prev_sibling_is_page_break_only(title._element):
                        _set_paragraph_page_break_before(title)
            elif not _prev_sibling_is_page_break_only(anchor_el):
                _insert_page_break_before(anchor_el)
        first_section = False
def _apply_food_worksheet_block_keep_together(
    doc: Document,
    title: Paragraph | None,
    table: Table,
) -> None:
    """Keep title + worksheet table + tail formulas on one page when they fit."""
    _make_table_inline(table)
    _apply_worksheet_cell_padding(table)
    for row in table.rows:
        _set_row_cant_split(row)
        _apply_keep_with_next_to_row(row, skip_if_last=False)
    chain: list[Paragraph] = []
    if title is not None:
        chain.append(title)
    chain.extend(_paragraphs_in_table(table))
    chain.extend(_tail_formula_paragraphs_after_table(doc, table._tbl))
    if chain:
        _chain_keep_with_next(chain)
        _set_paragraph_keep_lines(chain[-1])
        _clear_paragraph_keep_with_next(chain[-1])


def _apply_worksheet_page_layout(doc: Document) -> None:
    """
    Keep each observation section (title + table + tail formulas) intact.

    Multiple sections may share a page; each block moves to the next page
    together when it does not fit (no mandatory break between tests).
    """
    for paragraph in doc.paragraphs:
        if _is_observation_heading((paragraph.text or "").strip()):
            _set_paragraph_keep_with_next(paragraph)
            break

    for title, table, _is_app in _iter_observation_worksheet_tables(doc):
        _apply_food_worksheet_block_keep_together(doc, title, table)

    body_children = list(doc.element.body)
    for i, child in enumerate(body_children):
        if child.tag.split("}")[-1] != "tbl":
            continue
        table = Table(child, doc)
        if not (_is_worksheet_table(table) or _is_appearance_only_table(table)):
            continue
        if _section_title_paragraph_for_table(doc, table) is not None:
            continue
        if i > 0 and body_children[i - 1].tag.split("}")[-1] == "p":
            para = Paragraph(body_children[i - 1], doc)
            text = (para.text or "").strip()
            if text and _is_observation_heading(text):
                _set_paragraph_keep_with_next(para)


def _is_observation_test_heading(text: str) -> bool:
    """Numbered test title such as ``6. Carbohydrate =`` or ``5. Total Protein:``."""
    first = (text or "").split("\n", 1)[0].strip()
    if not first:
        return False
    if _is_observation_section_title_line(first):
        return True
    return _is_nutrition_paragraph_formula_heading(first)


def _observation_block_ends(text: str) -> bool:
    """Analysed By / Checked By and the disclaimer are not part of a test box."""
    stripped = (text or "").strip()
    if not stripped:
        return False
    if _is_body_signature_paragraph(stripped):
        return True
    return stripped.lower().startswith("disclaimer")


def _paragraphs_for_keep_block(doc: Document, elements: list) -> list[Paragraph]:
    """Heading and box paragraphs that must stay on one page, trailing blanks dropped."""
    paras: list[Paragraph] = []
    seen: set[int] = set()

    def _add(para: Paragraph) -> None:
        key = id(para._element)
        if key in seen:
            return
        seen.add(key)
        paras.append(para)

    for element in elements:
        if element.tag.endswith("p"):
            if _paragraph_is_page_break_only(element):
                continue
            _add(Paragraph(element, doc))
        elif element.tag.endswith("tbl"):
            table = Table(element, doc)
            for row in table.rows:
                _set_row_cant_split(row)
            for para in _paragraphs_in_table(table):
                _add(para)
    while paras and not (paras[-1].text or "").strip():
        paras.pop()
    return paras


def _keep_observation_block_together(paragraphs: list[Paragraph]) -> None:
    """Chain a test so Word moves the whole block when the rest of the page is too short."""
    if not paragraphs:
        return
    for para in paragraphs[:-1]:
        _set_paragraph_keep_with_next(para)
        _set_paragraph_keep_lines(para)
    _set_paragraph_keep_lines(paragraphs[-1])
    _clear_paragraph_keep_with_next(paragraphs[-1])


def _observation_test_blocks(doc: Document) -> list[list]:
    """Each observation test from its heading through the box, before the sign-off."""
    seen_observation = False
    blocks: list[list] = []
    current: list | None = None
    for child in doc.element.body:
        if child.tag.endswith("p"):
            text = (Paragraph(child, doc).text or "").strip()
            if _is_observation_heading(text):
                seen_observation = True
                continue
            if not seen_observation:
                continue
            if text and _observation_block_ends(text):
                if current:
                    blocks.append(current)
                    current = None
                break
            if text and _is_observation_test_heading(text):
                if current:
                    blocks.append(current)
                current = [child]
                continue
            if current is not None:
                current.append(child)
            continue
        if child.tag.endswith("tbl") and current is not None:
            current.append(child)
    if current:
        blocks.append(current)
    return blocks


def _apply_observation_test_keep_together(doc: Document) -> None:
    """
    Keep each observation test (heading + following box) intact.

    Multiple tests may share a page. A test starts on the next page when the
    heading and box do not fit in the space that is left. There is no forced
    break before every test. A test taller than one page still continues.
    """
    for elements in _observation_test_blocks(doc):
        _keep_observation_block_together(_paragraphs_for_keep_block(doc, elements))


def _last_observation_block_content(doc: Document, elements: list):
    """Last heading, formula line, or table in a test. Trailing blanks do not count."""
    last = None
    for element in elements:
        if element.tag.endswith("tbl"):
            last = element
            continue
        if not element.tag.endswith("p") or _paragraph_is_page_break_only(element):
            continue
        if (Paragraph(element, doc).text or "").strip():
            last = element
    return last


def _ensure_one_blank_after(doc: Document, element) -> None:
    """One empty paragraph after a finished test. Extra blanks are removed."""
    nxt = element.getnext()
    blanks = []
    while nxt is not None and nxt.tag.endswith("p"):
        if _paragraph_is_page_break_only(nxt):
            break
        if (Paragraph(nxt, doc).text or "").strip():
            break
        blanks.append(nxt)
        nxt = nxt.getnext()
    for extra in blanks[1:]:
        parent = extra.getparent()
        if parent is not None:
            parent.remove(extra)
    if blanks:
        blank = Paragraph(blanks[0], doc)
    else:
        blank = _insert_blank_paragraph_after(doc, element)
    _set_paragraph_single_line_spacing(blank, before=0, after=0)
    _clear_paragraph_keep_with_next(blank)


def _apply_blank_line_after_observation_tests(doc: Document) -> None:
    """Press Enter once after each test box, not between the name and its box."""
    for elements in _observation_test_blocks(doc):
        last = _last_observation_block_content(doc, elements)
        if last is not None:
            _ensure_one_blank_after(doc, last)


def _remove_orphan_breaks_before_end_blocks(doc: Document) -> None:
    """Drop stray page-break-only paragraphs that would create empty pages."""
    _remove_orphan_page_break_paragraphs(doc)
    body = list(doc.element.body)
    for idx, child in enumerate(body):
        if not child.tag.endswith("p") or not _paragraph_is_page_break_only(child):
            continue
        next_el = child.getnext()
        if next_el is None:
            parent = child.getparent()
            if parent is not None:
                parent.remove(child)
            continue
        if next_el.tag.endswith("p"):
            nxt = Paragraph(next_el, doc)
            if not (nxt.text or "").strip():
                continue
            lower = (nxt.text or "").strip().lower()
            if lower.startswith("disclaimer") or lower.startswith("analysed by"):
                parent = child.getparent()
                if parent is not None:
                    parent.remove(child)
def _fill_water_chloride_readings(table, res: TestResultRow) -> None:
    """Legacy sheets stack V1 and V2 on one row. The 15 Dec sheet gives each its own row."""
    if len(table.rows) < 3:
        return
    if len(table.rows) > 3:
        blank_desc = _cell_text(table.rows[3].cells[1] if len(table.rows[3].cells) > 1 else table.rows[3].cells[0])
        if "blank" in blank_desc.lower():
            return
    row = table.rows[2]
    reading_col = _water_worksheet_reading_col(row)
    if len(row.cells) <= reading_col:
        return
    inputs = res.inputs or {}
    bucket = primary_inputs(inputs) or recalc_inputs(inputs)
    if not bucket:
        return
    v1 = bucket.get("v1")
    v2 = bucket.get("v2")
    parts = []
    if v1 is not None and str(v1).strip():
        parts.append(_format_reading_text(v1, "mL"))
    if v2 is not None and str(v2).strip():
        parts.append(_format_reading_text(v2, "mL"))
    if parts:
        _set_water_worksheet_reading_cell(row, reading_col, "\n".join(parts))
def _fill_water_calcium_edta_standardization_readings(
    tables: list,
    by_key: dict[str, TestResultRow],
) -> None:
    """Row 3 on the calcium worksheet: mg of Ca (B) and CaCO3 (C) on separate lines."""
    if "calcium_ca" not in by_key and "calcium_caco3" not in by_key:
        return
    t_idx = WATER_WORKSHEET_READINGS["calcium_ca"][0]
    if t_idx >= len(tables):
        return
    table = tables[t_idx]
    if len(table.rows) < 4:
        return
    row = table.rows[3]
    reading_col = _water_worksheet_reading_col(row)
    if len(row.cells) <= reading_col:
        return
    parts: list[str] = []
    if "calcium_ca" in by_key:
        inputs = by_key["calcium_ca"].inputs or {}
        bucket = primary_inputs(inputs) or recalc_inputs(inputs)
        b_raw = bucket.get("b")
        if b_raw is not None and str(b_raw).strip():
            parts.append(_format_reading_text(b_raw, "mg"))
    if "calcium_caco3" in by_key:
        inputs = by_key["calcium_caco3"].inputs or {}
        bucket = primary_inputs(inputs) or recalc_inputs(inputs)
        c_raw = bucket.get("c")
        if c_raw is not None and str(c_raw).strip():
            parts.append(_format_reading_text(c_raw, "mg"))
    if parts:
        _set_water_worksheet_reading_cell(row, reading_col, "\n".join(parts))
def _fill_nutrition_sugar_formula_row(
    row,
    by_key: dict[str, TestResultRow],
    ctx: dict[str, float],
) -> None:
    """
    Basic Nutrition sugar row: keep template paragraph formulas; fill worked lines.

    Template row mirrors Jaggery invert / reducing / sucrose paragraph slots.
    Maps total_sugar → invert block. Added sugar writes the reducing working
    line, then the sucrose answer.
    """
    if not row.cells:
        return

    cell = row.cells[0]
    paras = cell.paragraphs
    if not paras:
        return

    if "total_sugar" in by_key:
        res = by_key["total_sugar"]
        inputs = res.inputs or {}
        worked = worked_formula_lines(
            "total_sugar", inputs, ctx, res.result_value or ""
        )
        line = "\n".join(worked) if worked else ""
        ans = _answer_text(res)
        if ans and ans not in line:
            line = f"{line}\n{ans}".strip()
        if len(paras) > 2:
            _set_paragraph_text(paras[2], line)

    if "added_sugar" in by_key:
        res = by_key["added_sugar"]
        inputs = res.inputs or {}
        worked = worked_formula_lines(
            "added_sugar", inputs, ctx, res.result_value or ""
        )
        reducing_line = worked[0] if worked else ""
        sucrose_line = worked[1] if len(worked) > 1 else ""
        ans = _answer_text(res)
        if ans and ans not in sucrose_line:
            sucrose_line = f"{sucrose_line}\n{ans}".strip() if sucrose_line else ans
        if len(paras) > 15:
            if len(paras) > 9:
                _set_paragraph_text(paras[9], reducing_line)
            _set_paragraph_text(paras[15], sucrose_line)
        elif len(paras) > 9:
            combined = "\n".join(part for part in (reducing_line, sucrose_line) if part)
            _set_paragraph_text(paras[9], combined)

    if len(row.cells) >= 3 and row.cells[0]._tc is not row.cells[2]._tc:
        _set_cell(row.cells[2], "")
def _fill_nutrition_paragraph_formulas(
    doc: Document,
    by_key: dict[str, TestResultRow],
    ctx: dict[str, float],
) -> None:
    """
    Fill worked calculation lines for protein / carbohydrate / energy paragraphs.

    Template stores these formulas as body paragraphs between worksheet tables.
    """
    if "protein" in by_key:
        res = by_key["protein"]
        inputs = res.inputs or {}
        worked = worked_formula_lines(
            "protein", inputs, ctx, res.result_value or ""
        )
        if worked:
            for para in doc.paragraphs:
                text = para.text or ""
                lower = text.lower()
                if (
                    "nitrogen content" in lower
                    or "normality of naoh" in lower
                    or "normality of hcl" in lower
                ):
                    _set_paragraph_text(para, worked[0])
                    _set_paragraph_keep_lines(para)
                    break
            for para in doc.paragraphs:
                text = para.text or ""
                if text.strip().lower().startswith("total protein") and len(worked) > 1:
                    para_text = f"{text.strip()}\n{worked[1]}"
                    _set_paragraph_text(para, para_text)
                    _set_paragraph_keep_lines(para)
                    break

    if "carbohydrate" in by_key:
        res = by_key["carbohydrate"]
        worked = worked_formula_lines(
            "carbohydrate", res.inputs or {}, ctx, res.result_value or ""
        )
        if worked:
            for para in doc.paragraphs:
                text = para.text or ""
                if "moisture + ash + fat + protein" in text.lower():
                    symbolic = food_formula_display("carbohydrate")
                    _set_paragraph_text(para, f"{symbolic}\n{worked[0]}")
                    _set_paragraph_keep_lines(para)
                    break

    if "calories" in by_key:
        res = by_key["calories"]
        worked = worked_formula_lines(
            "calories", res.inputs or {}, ctx, res.result_value or ""
        )
        if worked:
            for para in doc.paragraphs:
                text = para.text or ""
                lower = text.lower()
                if "(protein + carbohydrate)" in lower or (
                    "protein" in lower and "carbohydrate" in lower and "x 4" in lower
                ):
                    symbolic = food_formula_display("calories")
                    _set_paragraph_text(para, f"{symbolic}\n{worked[0]}")
                    _set_paragraph_keep_lines(para)
                    break
def _fill_worksheet_result_cells(
    tables,
    by_key: dict[str, TestResultRow],
) -> None:
    """Write saved result values into simple result-only worksheet cells."""
    for test_key, (t_idx, row_idx, col_idx) in WORKSHEET_RESULT_CELLS.items():
        res = by_key.get(test_key)
        if not res:
            continue
        value = (res.result_value or "").strip()
        if not value:
            value = str((res.inputs or {}).get("color_result") or "").strip()
        if not value:
            continue
        if t_idx >= len(tables):
            continue
        table = tables[t_idx]
        if row_idx >= len(table.rows):
            continue
        row = table.rows[row_idx]
        if col_idx >= len(row.cells):
            continue
        _set_cell(row.cells[col_idx], value)
_FOOD_SUGAR_READING_SKIP_KEYS = frozenset(
    {
        "invert_sugar",
        "reducing_sugar",
        "sucrose",
        "added_sugar",
        "total_sugar",
    }
)
def resolve_food_worksheet_table(
    doc: Document,
    binding: WorksheetBinding,
    tables: list[Table],
) -> Table | None:
    """Locate a food worksheet table using body anchors and optional section title."""
    if binding.section_title_patterns:
        for table in doc.tables:
            if not any(
                anchor.lower() in table_text(table).lower()
                for anchor in binding.table_anchors
            ):
                continue
            title_para = _section_title_paragraph_for_table(doc, table)
            if title_para is None:
                continue
            title_upper = (title_para.text or "").upper()
            if any(pat in title_upper for pat in binding.section_title_patterns):
                return table
    return resolve_binding_table(doc, binding, tables)
def _fill_food_sugar_readings(
    doc: Document,
    tables: list[Table],
    by_key: dict[str, TestResultRow],
    keys: set[str],
    *,
    added_total: bool = False,
    fssai: bool = False,
) -> None:
    if added_total:
        if not keys & NUTRITION_SUGAR_TEST_KEYS:
            return
        reading_specs = NUTRITION_SUGAR_READINGS
        extra_candidates = ("added_sugar", "total_sugar")
        table = find_sugar_worksheet_table(doc, tables, nutrition=True)
    elif fssai:
        if not keys & JAGGERY_SUGAR_TEST_KEYS:
            return
        reading_specs = JAGGERY_SUGAR_READINGS
        extra_candidates = ("invert_sugar", "reducing_sugar")
        table = find_sugar_worksheet_table(doc, tables, fssai=True)
    else:
        return
    if table is None:
        return

    for row_idx, prefer_key, input_key in reading_specs:
        if row_idx >= len(table.rows) or len(table.rows[row_idx].cells) < 3:
            continue
        res = None
        used_key = prefer_key
        for candidate in (prefer_key, *extra_candidates):
            candidate_res = by_key.get(candidate)
            if not candidate_res:
                continue
            merged = candidate_res.inputs or {}
            primary = primary_inputs(merged)
            recalc = recalc_inputs(merged)
            has_val = (
                primary.get(input_key) is not None
                or recalc.get(input_key) is not None
            )
            if not has_val and input_key == "sample_wt":
                has_val = (
                    primary.get("sample_wt") is not None
                    or recalc.get("sample_wt") is not None
                )
            if has_val:
                res = candidate_res
                used_key = candidate
                break
        if res is None:
            continue
        _fill_input_reading_cells(
            table.rows[row_idx], 2, res.inputs or {}, used_key, input_key
        )
def _fill_nutrition_protein_normality_readings(
    doc: Document,
    tables: list[Table],
    sample: SampleRecord,
    by_key: dict[str, TestResultRow],
) -> None:
    if "protein" not in by_key:
        return
    bindings = food_worksheet_bindings_for_sample(sample)
    binding = bindings.get("protein")
    if binding is None:
        return
    table = resolve_food_worksheet_table(doc, binding, tables)
    if table is None:
        return
    res = by_key["protein"]
    inputs = res.inputs or {}
    titrant = protein_titrant_from(inputs)
    norm_key = protein_normality_key(titrant)
    norm_row = 2 if titrant == "NaOH" else 3
    if norm_row < len(table.rows) and len(table.rows[norm_row].cells) > 1:
        _fill_input_reading_cells(
            table.rows[norm_row], 1, inputs, "protein", norm_key
        )
def _apply_food_sugar_formula_row(
    doc: Document,
    tables: list[Table],
    sample: SampleRecord,
    by_key: dict[str, TestResultRow],
    ctx: dict[str, float],
) -> None:
    included = set(by_key.keys())
    if included & NUTRITION_SUGAR_TEST_KEYS:
        table = find_sugar_worksheet_table(doc, tables, nutrition=True)
        if table is not None and SUGAR_FORMULA_ROW_INDEX < len(table.rows):
            _fill_nutrition_sugar_formula_row(
                table.rows[SUGAR_FORMULA_ROW_INDEX], by_key, ctx
            )
            sugar_row = table.rows[SUGAR_FORMULA_ROW_INDEX]
            if sugar_row.cells:
                _chain_nonempty_paragraphs_in_cell(sugar_row.cells[0])
                if len(sugar_row.cells) >= 3 and sugar_row.cells[0]._tc is not sugar_row.cells[2]._tc:
                    _chain_nonempty_paragraphs_in_cell(sugar_row.cells[2])
    if included & JAGGERY_SUGAR_TEST_KEYS:
        table = find_sugar_worksheet_table(doc, tables, fssai=True)
        if table is not None and SUGAR_FORMULA_ROW_INDEX < len(table.rows):
            _fill_sugar_formula_row(table.rows[SUGAR_FORMULA_ROW_INDEX], by_key, ctx)
            sugar_row = table.rows[SUGAR_FORMULA_ROW_INDEX]
            if sugar_row.cells:
                _chain_nonempty_paragraphs_in_cell(sugar_row.cells[0])
                if len(sugar_row.cells) >= 3 and sugar_row.cells[0]._tc is not sugar_row.cells[2]._tc:
                    _chain_nonempty_paragraphs_in_cell(sugar_row.cells[2])
def _supplemental_input_labels() -> dict[str, str]:
    return {"moisture_pct": "Moisture %"}


def _row_desc_matches_input(desc: str, field_label: str, input_key: str) -> bool:
    d = (desc or "").lower()
    if not d:
        return False
    if input_key.replace("_", " ") in d:
        return True
    label = (field_label or "").lower()
    if label and label in d:
        return True
    words = [w for w in label.split() if len(w) > 3]
    return bool(words) and words[0] in d and (len(words) < 2 or words[1] in d)


def _fill_supplemental_worksheet_readings(
    doc: Document,
    sample: SampleRecord,
    by_key: dict[str, TestResultRow],
    food_bindings: dict,
    tables: list[Table],
    keys: set[str],
) -> None:
    """Fill saved inputs that are not covered by explicit reading-row bindings."""
    from services.custom_formulas import resolve_lab_test
    from services.input_store import primary_inputs, recalc_inputs

    extras = _supplemental_input_labels()
    skip_keys = frozenset({"recalc", "titrant", "procedure", "appearance_obs"})

    for test_key in keys:
        res = by_key.get(test_key)
        if not res:
            continue
        binding = food_bindings.get(test_key)
        if binding is None:
            continue
        table = resolve_food_worksheet_table(doc, binding, tables)
        if table is None:
            continue
        bound = {rb.input_key for rb in binding.reading_rows}
        try:
            test = resolve_lab_test(test_key, res.formula_id)
        except KeyError:
            continue
        inputs = res.inputs or {}
        merged = dict(primary_inputs(inputs))
        for key, val in recalc_inputs(inputs).items():
            if key not in merged or not str(merged.get(key) or "").strip():
                merged[key] = val
        field_map = {f.key: f for f in test.inputs}

        for input_key, val in merged.items():
            if input_key in bound or input_key in skip_keys:
                continue
            if val is None or not str(val).strip():
                continue
            field = field_map.get(input_key)
            label = field.label if field else extras.get(input_key, input_key)
            placed = False
            for row in table.rows:
                if len(row.cells) <= binding.reading_col:
                    continue
                desc = _cell_text(row.cells[0])
                if not _row_desc_matches_input(desc, label, input_key):
                    continue
                if _cell_text(row.cells[binding.reading_col]).strip():
                    break
                _fill_input_reading_cells(
                    row,
                    binding.reading_col,
                    inputs,
                    test_key,
                    input_key,
                )
                placed = True
                break
            if placed or input_key != "moisture_pct" or not binding.formula_row_indices:
                continue
            ri = binding.formula_row_indices[-1]
            if ri >= len(table.rows):
                continue
            row = table.rows[ri]
            if len(row.cells) <= binding.reading_col:
                continue
            unit = _input_field_unit(test_key, input_key) or "%"
            line = f"Moisture %: {_format_reading_text(val, unit)}"
            prev = _cell_text(row.cells[binding.reading_col]).strip()
            text = f"{prev}\n{line}" if prev else line
            _set_reading_cell(row, binding.reading_col, text)


def _fill_worksheet_readings(
    doc: Document,
    sample: SampleRecord,
    by_key: dict[str, TestResultRow],
) -> None:
    """Write saved input readings into the Readings column."""
    tables = list(doc.tables)
    is_water = normalize_category(sample.category) == CATEGORY_WATER
    is_food = _is_food_protocol(sample)
    readings_map = _worksheet_readings_for(sample)
    keys = _keys_for_formulas(sample, by_key)
    keys |= {k for k in by_key if k in readings_map}
    food_bindings = (
        food_worksheet_bindings_for_sample(sample) if not is_water else {}
    )

    for test_key in keys:
        if test_key in _FOOD_SUGAR_READING_SKIP_KEYS:
            continue
        res = by_key.get(test_key)
        if not res:
            continue

        if is_water:
            spec = readings_map.get(test_key)
            if not spec:
                continue
            t_idx, rows = spec
            if t_idx >= len(tables):
                continue
            table = tables[t_idx]
            inputs = res.inputs or {}
            if test_key == "chlorides":
                for row_idx, input_key in rows:
                    if row_idx >= len(table.rows):
                        continue
                    row = table.rows[row_idx]
                    if len(row.cells) < 2:
                        continue
                    reading_col = _water_worksheet_reading_col(row)
                    if len(row.cells) <= reading_col:
                        continue
                    _fill_input_reading_cells(
                        row,
                        reading_col,
                        inputs,
                        test_key,
                        input_key,
                        water=True,
                    )
                _fill_water_chloride_readings(table, res)
                continue
            if test_key in ("calcium_ca", "calcium_caco3"):
                for row_idx, input_key in rows:
                    if input_key in ("b", "c"):
                        continue
                    if row_idx >= len(table.rows):
                        continue
                    row = table.rows[row_idx]
                    reading_col = _water_worksheet_reading_col(row)
                    if len(row.cells) <= reading_col:
                        continue
                    primary = primary_inputs(inputs)
                    recalc = recalc_inputs(inputs)
                    if (
                        primary.get(input_key) is None
                        and recalc.get(input_key) is None
                    ):
                        continue
                    _fill_input_reading_cells(
                        row,
                        reading_col,
                        inputs,
                        test_key,
                        input_key,
                        water=True,
                    )
                continue
            for row_idx, input_key in rows:
                if row_idx >= len(table.rows):
                    continue
                row = table.rows[row_idx]
                reading_col = _water_worksheet_reading_col(row)
                if len(row.cells) <= reading_col:
                    continue
                primary = primary_inputs(inputs)
                recalc = recalc_inputs(inputs)
                if primary.get(input_key) is None and recalc.get(input_key) is None:
                    continue
                _fill_input_reading_cells(
                    row,
                    reading_col,
                    inputs,
                    test_key,
                    input_key,
                    water=True,
                )
            continue

        binding = food_bindings.get(test_key)
        if binding is None or not binding.reading_rows:
            continue
        table = resolve_food_worksheet_table(doc, binding, tables)
        if table is None:
            continue
        inputs = res.inputs or {}
        for row_binding in binding.reading_rows:
            row_idx = resolve_reading_row_index(table, row_binding)
            if row_idx is None or row_idx >= len(table.rows):
                continue
            row = table.rows[row_idx]
            if len(row.cells) <= binding.reading_col:
                continue
            primary = primary_inputs(inputs)
            recalc = recalc_inputs(inputs)
            if (
                primary.get(row_binding.input_key) is None
                and recalc.get(row_binding.input_key) is None
            ):
                continue
            _fill_input_reading_cells(
                row,
                binding.reading_col,
                inputs,
                test_key,
                row_binding.input_key,
            )

    if is_water:
        _fill_water_calcium_edta_standardization_readings(tables, by_key)
        return

    if "protein" in by_key:
        _fill_nutrition_protein_normality_readings(doc, tables, sample, by_key)
