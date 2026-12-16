"""Protocol DOCX part 5 (defs only; loaded into shared namespace)."""

def _water_signature_line_texts(
    sample: SampleRecord,
    header: ProtocolHeader,
    *,
    analyst: str | None = None,
) -> list[str]:
    pairs = _water_signature_column_pairs(sample, header, analyst=analyst)
    _, width = _signature_reference_layout()
    if width <= 0:
        width = 115
    return [
        _two_column_signature_line(left, right, width) for left, right in pairs
    ]


def _water_signature_column_pairs(
    sample: SampleRecord,
    header: ProtocolHeader,
    *,
    analyst: str | None = None,
) -> list[tuple[str, str]]:
    """Left analyst text and the reference right column, one pair per line."""
    if analyst is None:
        analyst = _protocol_chemical_analyst(sample, header)
    analyst = (analyst or "").strip() or "Name"
    today = _protocol_signature_date_today()
    return [
        ("Analyzed By:", "Checked By:"),
        (f"Name: {analyst}", "Technical Manager:"),
        (f"Dated signature: {today}", "Dated signature :"),
    ]
def _worksheet_section_signature_insert_anchor(
    doc: Document,
    table: Table,
):
    """Last body element in a worksheet section (table or trailing formula paragraph)."""
    anchor = table._tbl
    tail = _tail_formula_paragraphs_after_table(doc, table._tbl)
    if tail:
        anchor = tail[-1]._element
    return anchor
def _paragraph_starts_analyzed_by(text: str) -> bool:
    lower = (text or "").strip().lower()
    return lower.startswith("analyzed by") or lower.startswith("analysed by")
def _signature_block_follows_element(doc: Document, after_el) -> bool:
    el = after_el.getnext()
    while el is not None:
        if el.tag.endswith("tbl"):
            table = Table(el, doc)
            if _is_water_signoff_table(table):
                el = el.getnext()
                continue
            return False
        if el.tag.endswith("p"):
            text = (Paragraph(el, doc).text or "").strip()
            if not text or _paragraph_is_page_break_only(el):
                el = el.getnext()
                continue
            return _paragraph_starts_analyzed_by(text)
        el = el.getnext()
    return False
def _remove_water_body_prepared_signoff_tables(doc: Document) -> None:
    """Drop body Prepared/Reviewed grids; approval lives in section footers only."""
    for table in list(doc.tables):
        if _is_water_signoff_table(table):
            _delete_table(table)
def _insert_water_analyst_signature_after(
    doc: Document,
    after_el,
    sample: SampleRecord,
    header: ProtocolHeader,
    *,
    analyst: str | None = None,
) -> None:
    if _water_signature_reference_layout() is None:
        return
    if _signature_block_follows_element(doc, after_el):
        return
    insert_after = after_el
    next_el = insert_after.getnext()
    while next_el is not None and next_el.tag.endswith("p"):
        if _paragraph_blocks_signature_trim(next_el):
            break
        to_remove = next_el
        next_el = next_el.getnext()
        parent = to_remove.getparent()
        if parent is not None:
            parent.remove(to_remove)
    for _ in range(2):
        insert_after = _insert_blank_paragraph_after(doc, insert_after)._element
    _insert_water_signature_paragraphs_after(
        doc, insert_after, sample, header, analyst=analyst
    )
def _apply_water_worksheet_analyst_signatures(
    doc: Document,
    sample: SampleRecord,
    header: ProtocolHeader,
) -> None:
    """Three-line Analysed By block after each chemical worksheet section."""
    chem = _protocol_chemical_analyst(sample, header)
    for _title, table, is_appearance in _iter_observation_worksheet_tables(doc):
        if is_appearance:
            continue
        if _is_water_micro_observation_table(table):
            continue
        if not _is_worksheet_table(table) or len(table.columns) != 3:
            continue
        anchor = _worksheet_section_signature_insert_anchor(doc, table)
        _insert_water_analyst_signature_after(
            doc, anchor, sample, header, analyst=chem
        )
    _chain_signature_blocks_keep_together(doc)
def _insert_water_micro_analyst_signature_after_obs(
    doc: Document,
    obs: Table,
    sample: SampleRecord,
    header: ProtocolHeader,
) -> None:
    _insert_water_analyst_signature_after(
        doc,
        obs._tbl,
        sample,
        header,
        analyst=_protocol_micro_analyst(sample, header),
    )
def _last_chemical_worksheet_body_element(doc: Document):
    """Last worksheet table in the chemical section (exclude micro appendix)."""
    last = None
    for child in doc.element.body:
        if not child.tag.endswith("tbl"):
            continue
        table = Table(child, doc)
        if _is_water_micro_observation_table(table):
            continue
        if _is_worksheet_table(table) or _is_appearance_only_table(table):
            last = child
    return last
def _insert_water_signature_paragraphs_after(
    doc: Document,
    after_el,
    sample: SampleRecord,
    header: ProtocolHeader,
    *,
    analyst: str | None = None,
) -> list[Paragraph]:
    para_xml = _water_signature_reference_layout()
    if not para_xml:
        return []
    pairs = _water_signature_column_pairs(sample, header, analyst=analyst)
    sig_paras = _insert_signature_paragraphs_after(
        doc, after_el, para_xml, [left for left, _right in pairs]
    )
    for para, (left, right) in zip(sig_paras, pairs):
        _apply_checked_by_signature_line(para, left, right)
    _keep_signature_lines_together(sig_paras)
    return sig_paras
def _apply_water_body_signatures(
    doc: Document,
    sample: SampleRecord,
    header: ProtocolHeader,
    *,
    analyst: str | None = None,
) -> None:
    """Chemical-only water: three-line signature block after last worksheet."""
    _remove_body_signature_blocks(doc)
    para_xml = _water_signature_reference_layout()
    if not para_xml:
        return

    anchor = _last_chemical_worksheet_body_element(doc)
    if anchor is None:
        anchor = doc.element.body[-1] if len(doc.element.body) else None
    if anchor is None:
        return

    insert_after = anchor
    next_el = insert_after.getnext()
    while next_el is not None and next_el.tag.endswith("p"):
        if _paragraph_blocks_signature_trim(next_el):
            break
        to_remove = next_el
        next_el = next_el.getnext()
        parent = to_remove.getparent()
        if parent is not None:
            parent.remove(to_remove)

    for _ in range(2):
        insert_after = _insert_blank_paragraph_after(doc, insert_after)._element

    if analyst is None:
        analyst = _protocol_chemical_analyst(sample, header)
    _insert_water_signature_paragraphs_after(
        doc, insert_after, sample, header, analyst=analyst
    )
def _footer_has_analyzed_by_block(footer) -> bool:
    for para in footer.paragraphs:
        if _paragraph_starts_analyzed_by(para.text or ""):
            return True
    return False


def _water_footer_signature_reference_lines(
    *,
    use_first_page: bool = False,
) -> tuple[str, str, str]:
    """Three-line footer layout from the default Water protocol 2025 footer."""
    del use_first_page
    ref = _water_reference_document()
    if ref is None:
        return ("", "", "")
    ref_footer = ref.sections[0].footer
    paras = list(ref_footer.paragraphs)
    start: int | None = None
    for i, para in enumerate(paras):
        if _paragraph_starts_analyzed_by(para.text or ""):
            start = i
            break
    if start is None:
        return ("", "", "")
    lines: list[str] = []
    for j in range(start, min(start + 3, len(paras))):
        lines.append(paras[j].text or "")
    while len(lines) < 3:
        lines.append("")
    return (lines[0], lines[1], lines[2])
def _water_template_footer_signature_paragraph_xml(*, use_first_page: bool = False) -> list:
    del use_first_page
    ref = _water_reference_document()
    if ref is None:
        return []
    ref_footer = ref.sections[0].footer
    paras = list(ref_footer.paragraphs)
    start: int | None = None
    for i, para in enumerate(paras):
        if _paragraph_starts_analyzed_by(para.text or ""):
            start = i
            break
    if start is None:
        return []
    return [deepcopy(paras[j]._p) for j in range(start, min(start + 3, len(paras)))]
def _is_footer_signature_continuation(text: str) -> bool:
    lower = (text or "").strip().lower()
    return (
        lower.startswith("name")
        or lower.startswith("dated")
        or "technical manager" in lower
        or lower.startswith("checked by")
    )


def _replace_footer_signature_with_default_lines(footer) -> None:
    """Page 1's template block is two crowded lines. Use the default three."""
    templates = _water_template_footer_signature_paragraph_xml()
    if len(templates) < 3:
        return
    start = None
    for para in footer.paragraphs:
        if _paragraph_starts_analyzed_by(para.text or ""):
            start = para._p
            break
    if start is None:
        return
    block = [start]
    nxt = start.getnext()
    while nxt is not None and nxt.tag == qn("w:p") and len(block) < 3:
        text = "".join(node.text or "" for node in nxt.iter(qn("w:t")))
        if not _is_footer_signature_continuation(text):
            break
        block.append(nxt)
        nxt = nxt.getnext()
    for para_xml in templates:
        start.addprevious(deepcopy(para_xml))
    parent = start.getparent()
    if parent is None:
        return
    for old in block:
        parent.remove(old)


def _append_water_footer_signature_paragraphs_from_template(
    footer,
    *,
    use_first_page: bool = False,
) -> None:
    del use_first_page
    for para_xml in _water_template_footer_signature_paragraph_xml():
        footer._element.append(deepcopy(para_xml))
def _fill_water_footer_signature_part(
    footer,
    *,
    analyst: str,
    today: str,
    use_first_page: bool = False,
) -> None:
    ref0, ref1, ref2 = _water_footer_signature_reference_lines(
        use_first_page=use_first_page
    )
    paras = list(footer.paragraphs)
    idx = 0
    while idx < len(paras):
        if not _paragraph_starts_analyzed_by(paras[idx].text or ""):
            idx += 1
            continue
        _replace_signature_left_preserve_right(
            paras[idx],
            "Analyzed By:",
            ref_line=ref0 or None,
        )
        if idx + 1 < len(paras):
            name_blob = (ref1 or paras[idx + 1].text or "").strip().lower()
            if name_blob.startswith("name"):
                name_left = f"Name: {analyst or 'Name'}"
            else:
                name_left = analyst or "Name"
            _replace_signature_left_preserve_right(
                paras[idx + 1],
                name_left,
                ref_line=ref1 or None,
            )
        if idx + 2 < len(paras):
            date_blob = (ref2 or paras[idx + 2].text or "").strip().lower()
            if "dated" in date_blob or "signature" in date_blob:
                date_left = f"Dated signature: {today}"
            else:
                date_left = today
            _replace_signature_left_preserve_right(
                paras[idx + 2],
                date_left,
                ref_line=ref2 or None,
            )
        idx += 3
def _is_water_analyzed_by_signature_table(table: Table) -> bool:
    if len(table.rows) < 2:
        return False
    top = " ".join(_cell_text(c) for c in table.rows[0].cells).lower()
    if "signature" not in top:
        return False
    left = _cell_text(table.rows[1].cells[0]).lower()
    return "analyzed by" in left or "analysed by" in left
def _fill_water_body_analyst_signature(doc: Document, analyst: str) -> None:
    """Write the analyst on the Name line of the 15 Dec body signature table."""
    name = (analyst or "").strip()
    if not name:
        return
    for table in doc.tables:
        if not _is_water_analyzed_by_signature_table(table):
            continue
        cell = table.rows[1].cells[0]
        for para in cell.paragraphs:
            if (para.text or "").strip().lower().startswith("name"):
                _set_paragraph_text(para, f"Name: {name}")
                return
def _water_reference_uses_legacy_footer() -> bool:
    ref = _water_reference_document()
    if ref is None or not ref.sections:
        return False
    return _footer_has_water_protocol_table(ref.sections[0].footer)
def _fill_water_footer_signature_blocks(doc: Document, *, analyst: str) -> None:
    """Analyzed By / name / date in footer on every page; Checked By stays on the right."""
    analyst = (analyst or "").strip() or "Name"
    today = _protocol_signature_date_today()
    for section in doc.sections:
        parts: list[tuple] = [(section.footer, False)]
        if section.different_first_page_header_footer:
            parts.append((section.first_page_footer, True))
        for footer, use_first_page_ref in parts:
            if (
                _footer_has_water_protocol_table(footer)
                and not _footer_has_analyzed_by_block(footer)
            ):
                _append_water_footer_signature_paragraphs_from_template(
                    footer, use_first_page=use_first_page_ref
                )
            if _footer_has_analyzed_by_block(footer):
                _replace_footer_signature_with_default_lines(footer)
                _fill_water_footer_signature_part(
                    footer,
                    analyst=analyst,
                    today=today,
                    use_first_page=False,
                )
def _water_template_has_micro_block() -> bool:
    ref = _water_reference_document()
    if ref is None:
        return False
    idx = WATER_REF_MICRO_OBSERVATION_INDEX
    if idx >= len(ref.tables):
        return False
    return _is_water_micro_observation_table(ref.tables[idx])
def _water_micro_block_tables(
    doc: Document,
) -> tuple[Table, Table | None, Table] | None:
    """Metadata table(s) + observation table from the water template micro block."""
    obs_idx: int | None = None
    for idx, table in enumerate(doc.tables):
        if _is_water_micro_observation_table(table):
            obs_idx = idx
            break
    if obs_idx is None or obs_idx < 1:
        return None
    meta1: Table | None = None
    meta0 = doc.tables[obs_idx - 1]
    if obs_idx >= 2:
        prev2 = doc.tables[obs_idx - 2]
        if _is_water_micro_metadata_table(prev2) and _is_water_micro_metadata_table(
            meta0
        ):
            meta0 = prev2
            meta1 = doc.tables[obs_idx - 1]
    return (meta0, meta1, doc.tables[obs_idx])
def _paragraph_before_micro_observation_title(doc: Document, meta0: Table) -> Paragraph | None:
    prev = meta0._tbl.getprevious()
    while prev is not None:
        if prev.tag.endswith("tbl"):
            break
        if prev.tag.endswith("p"):
            para = Paragraph(prev, doc)
            text = (para.text or "").strip()
            if _is_observation_heading(text):
                return para
            if text:
                return None
        prev = prev.getprevious()
    return None
def _micro_block_start_element(doc: Document, meta0: Table):
    title = _paragraph_before_micro_observation_title(doc, meta0)
    if title is not None:
        return title._element
    return meta0._tbl
def _body_element_has_page_break(element) -> bool:
    if element is None:
        return False
    if element.tag.endswith("p"):
        return _paragraph_has_page_break(element) or _paragraph_is_page_break_only(
            element
        )
    return False
def _apply_water_micro_section_page_break(doc: Document, meta0: Table) -> None:
    """Start micro on a new section (new page) without stacking extra breaks."""
    if len(doc.sections) >= 2:
        return
    target = _micro_block_start_element(doc, meta0)
    prev = target.getprevious()
    while prev is not None and prev.tag.endswith("p"):
        if _body_element_has_page_break(prev):
            _insert_section_break_before(target)
            return
        if (Paragraph(prev, doc).text or "").strip():
            break
        prev = prev.getprevious()
    if prev is not None and _body_element_has_page_break(prev):
        return
    _insert_section_break_before(target)
def _remove_duplicate_page_break_before_water_micro(doc: Document) -> None:
    block = _water_micro_block_tables(doc)
    if block is None:
        return
    meta0 = block[0]
    target = _micro_block_start_element(doc, meta0)
    prev = target.getprevious()
    if prev is None or not prev.tag.endswith("p"):
        return
    if not _body_element_has_page_break(prev):
        return
    scan = prev.getprevious()
    while scan is not None and scan.tag.endswith("p"):
        if not (Paragraph(scan, doc).text or "").strip():
            scan = scan.getprevious()
            continue
        if _body_element_has_page_break(scan):
            parent = prev.getparent()
            if parent is not None:
                parent.remove(prev)
            break
        break
def _trim_water_micro_block_tail(doc: Document) -> None:
    """Drop empty body paragraphs after the micro observation table (not disclaimer)."""
    block = _water_micro_block_tables(doc)
    if block is None:
        return
    obs = block[2]
    el = obs._tbl.getnext()
    while el is not None:
        if el.tag.endswith("tbl"):
            break
        if el.tag.endswith("p"):
            text = (Paragraph(el, doc).text or "").strip()
            if text.lower().startswith("disclaimer"):
                break
            if not text and not _paragraph_is_page_break_only(el):
                nxt = el.getnext()
                parent = el.getparent()
                if parent is not None:
                    parent.remove(el)
                el = nxt
                continue
        el = el.getnext()
def _prune_water_template_micro_appendix(doc: Document) -> None:
    """Remove embedded micro block when no micro tests were conducted."""
    block = _water_micro_block_tables(doc)
    if block is None:
        return
    meta0, meta1, obs = block
    title = _paragraph_before_micro_observation_title(doc, meta0)
    if title is not None:
        _delete_paragraph(title)
    _delete_observation_heading_between(doc, meta0, obs)
    for table in (obs, meta1, meta0):
        if table is not None:
            _delete_table(table)


def _delete_observation_heading_between(doc: Document, meta0: Table, obs: Table) -> None:
    """The reference heading sits after the metadata table, before the results table."""
    el = meta0._tbl.getnext()
    stop = obs._tbl
    while el is not None and el is not stop:
        nxt = el.getnext()
        if el.tag.endswith("p"):
            para = Paragraph(el, doc)
            if _is_observation_heading((para.text or "").strip()):
                _delete_paragraph(para)
        el = nxt
def _sync_water_template_micro_tables(doc: Document) -> None:
    ref = _water_reference_document()
    block = _water_micro_block_tables(doc)
    if ref is None or block is None:
        return
    meta0, meta1, obs = block
    pairs: list[tuple[Table, int]] = [
        (meta0, WATER_REF_MICRO_METADATA_INDEX),
        (obs, WATER_REF_MICRO_OBSERVATION_INDEX),
    ]
    if meta1 is not None:
        pairs.insert(0, (meta1, WATER_REF_MICRO_METADATA_INDEX))
    for gen_table, ref_idx in pairs:
        if ref_idx < len(ref.tables) and len(gen_table.columns) == len(
            ref.tables[ref_idx].columns
        ):
            _sync_water_table_from_reference(gen_table, ref.tables[ref_idx])
def _water_table_contains_protocol_no(table: Table) -> bool:
    return "protocol no" in table_text(table).lower()
def _remove_water_micro_body_protocol_tables(doc: Document, meta0: Table) -> None:
    """Drop Protocol No identity tables from the micro body (header holds them)."""
    el = meta0._tbl.getprevious()
    while el is not None:
        if el.tag.endswith("tbl"):
            table = Table(el, doc)
            if _water_table_contains_protocol_no(table):
                nxt = el.getprevious()
                _delete_table(table)
                el = nxt
                continue
        el = el.getprevious()
    if _water_table_contains_protocol_no(meta0):
        _delete_table(meta0)
def _fill_water_micro_in_template(
    doc: Document,
    sample: SampleRecord,
    header: ProtocolHeader,
    by_key: dict[str, TestResultRow],
) -> Table | None:
    """Fill micro appendix already present in Water protocol 2025.docx (no duplicate append)."""
    block = _water_micro_block_tables(doc)
    if block is None:
        return None
    meta0, meta1, obs = block
    _apply_water_micro_section_page_break(doc, meta0)
    _ensure_water_micro_section_header(doc, sample, header)
    _remove_water_micro_body_protocol_tables(doc, meta0)
    block = _water_micro_block_tables(doc)
    if block is None:
        return None
    meta0, meta1, obs = block
    if meta1 is not None:
        _fill_water_micro_appendix_metadata_table(meta1, 1, sample, header)
    elif meta0 is not None and not _water_table_contains_protocol_no(meta0):
        _fill_water_micro_appendix_metadata_table(meta0, 1, sample, header)
    _fill_water_micro_observation_table_rows(obs, by_key)
    _sync_water_template_micro_tables(doc)
    return obs
def _fill_water_micro_appendix_metadata_table(
    table,
    table_index: int,
    sample: SampleRecord,
    header: ProtocolHeader,
) -> None:
    if table_index == 0 and table.rows and len(table.rows[0].cells) >= 6:
        cells = table.rows[0].cells
        _set_cell(cells[0], "Protocol No")
        _set_cell(cells[1], header.protocol_no or "")
        _set_cell(cells[2], "Sample issued to")
        _set_cell(cells[3], _protocol_micro_analyst(sample, header))
        _set_cell(cells[4], "Sample issued by")
        _set_cell(cells[5], _protocol_issued_by_display(header.issued_by))
    elif table_index == 1 and len(table.rows) >= 2:
        r0, r1 = table.rows[0], table.rows[1]
        if len(r0.cells) >= 4:
            _set_cell(r0.cells[0], "Sample Name")
            _set_cell(r0.cells[1], sample.sample_name or "")
            _set_cell(r0.cells[2], "Sample Received on")
            _set_cell(r0.cells[3], _fmt_date(header.sample_received_on))
        if len(r1.cells) >= 4:
            _set_cell(r1.cells[0], "Lab Code")
            _set_cell(
                r1.cells[1],
                sample.lab_code or sample.sample_code or "",
            )
            _set_cell(r1.cells[2], "Date of Analysis")
            _set_cell(r1.cells[3], _analysis_date_display(header))
def _paragraph_element_has_visible_text(p_el) -> bool:
    texts = p_el.findall(".//" + qn("w:t"))
    return any((t.text or "").strip() for t in texts)
def _remove_empty_paragraphs_from_cell(cell) -> None:
    """Drop template spacer paragraphs; Word requires at least one paragraph per cell."""
    tc = cell._tc
    while True:
        paras = tc.findall(qn("w:p"))
        if len(paras) <= 1:
            return
        removed = False
        for p_el in reversed(paras):
            if _paragraph_element_has_visible_text(p_el):
                continue
            if len(paras) <= 1:
                return
            parent = p_el.getparent()
            if parent is not None:
                parent.remove(p_el)
            removed = True
            break
        if not removed:
            return
def _clear_table_row_fixed_height(row) -> None:
    tr_pr = row._tr.find(qn("w:trPr"))
    if tr_pr is None:
        return
    tr_height = tr_pr.find(qn("w:trHeight"))
    if tr_height is not None:
        tr_pr.remove(tr_height)
def _set_paragraph_single_line_spacing(
    paragraph,
    *,
    before: int = _WATER_STRUCT_SPACING_TWIPS,
    after: int = _WATER_STRUCT_SPACING_TWIPS,
) -> None:
    p_pr = paragraph._element.get_or_add_pPr()
    spacing = p_pr.find(qn("w:spacing"))
    if spacing is None:
        spacing = OxmlElement("w:spacing")
        p_pr.append(spacing)
    spacing.set(qn("w:line"), "240")
    spacing.set(qn("w:lineRule"), "auto")
    spacing.set(qn("w:before"), str(before))
    spacing.set(qn("w:after"), str(after))
def _compact_water_micro_observation_data_row(row) -> None:
    """Shrink template clone rows so the micro observation table fits one page."""
    _clear_table_row_fixed_height(row)
    for cell in row.cells:
        _remove_empty_paragraphs_from_cell(cell)
        for para in cell.paragraphs:
            _set_paragraph_single_line_spacing(para)
def _fill_water_micro_observation_table_rows(
    table,
    by_key: dict[str, TestResultRow],
) -> None:
    ref_obs: Table | None = None
    ref = _water_reference_document()
    if ref is not None and WATER_REF_MICRO_OBSERVATION_INDEX < len(ref.tables):
        ref_obs = ref.tables[WATER_REF_MICRO_OBSERVATION_INDEX]
    if ref_obs is None:
        micro_ref = _water_micro_appendix_reference_document()
        if micro_ref is not None and len(micro_ref.tables) >= 3:
            ref_obs = micro_ref.tables[2]

    ref_data_tr = None
    if ref_obs is not None and len(ref_obs.rows) > 1:
        ref_data_tr = ref_obs.rows[1]._tr

    while len(table.rows) > 1:
        table._tbl.remove(table.rows[-1]._tr)
    needed = 1 + len(WATER_MICRO_OBSERVATION_ROWS)
    while len(table.rows) < needed:
        if ref_data_tr is not None:
            table._tbl.append(deepcopy(ref_data_tr))
        else:
            table.add_row()
    headers = ("Sr.No", "Name of test", "Procedure", "Result")
    for col_idx, label in enumerate(headers):
        if col_idx < len(table.rows[0].cells):
            _set_cell(table.rows[0].cells[col_idx], label)

    for row_idx, (sr_no, test_key, display_name) in enumerate(
        WATER_MICRO_OBSERVATION_ROWS, start=1
    ):
        if row_idx >= len(table.rows):
            break
        row = table.rows[row_idx]
        res = by_key.get(test_key)
        procedure = ""
        result = ""
        if res:
            procedure = str((res.inputs or {}).get("procedure") or "").strip()
            result = str(res.result_value or "").strip()
            if not result:
                result = str((res.inputs or {}).get("result_obs") or "").strip()
        if not procedure:
            procedure = default_water_micro_procedure(test_key)
        test = get_test(test_key)
        name = test.name if test else display_name
        if len(row.cells) >= 4:
            _set_cell(row.cells[0], sr_no)
            _set_cell(row.cells[1], name)
            _set_cell_multiline(row.cells[2], procedure)
            _set_cell(row.cells[3], result)

    if ref_obs is not None:
        _copy_table_borders_from_reference(table, ref_obs)
def _append_water_micro_final_page(
    doc: Document,
    sample: SampleRecord,
    header: ProtocolHeader,
    by_key: dict[str, TestResultRow],
) -> Table | None:
    """Append micro appendix body cloned from the potability micro reference."""
    micro_ref = _water_micro_appendix_reference_document()
    if micro_ref is None:
        return None

    micro_section = doc.add_section(WD_SECTION.NEW_PAGE)
    _ensure_water_micro_section_header(doc, sample, header)

    insert_after = doc.element.body[-1]
    observation_table: Table | None = None

    if len(micro_ref.tables) > 1:
        new_tbl = deepcopy(micro_ref.tables[1]._tbl)
        insert_after.addnext(new_tbl)
        insert_after = new_tbl
        cloned = Table(new_tbl, doc)
        _fill_water_micro_appendix_metadata_table(
            cloned, 1, sample, header
        )

    if len(micro_ref.paragraphs) > 2:
        obs_title = deepcopy(micro_ref.paragraphs[2]._p)
        insert_after.addnext(obs_title)
        insert_after = obs_title

    if len(micro_ref.tables) >= 3:
        new_obs = deepcopy(micro_ref.tables[2]._tbl)
        insert_after.addnext(new_obs)
        insert_after = new_obs
        observation_table = Table(new_obs, doc)

    if observation_table is not None:
        _fill_water_micro_observation_table_rows(observation_table, by_key)
    return observation_table
def _water_micro_appendix_tables_in_doc(doc: Document) -> list[Table]:
    """Return micro metadata tables 0–1 and observation table 2, in order."""
    block = _water_micro_block_tables(doc)
    if block is None:
        return []
    return list(block)
def _sync_water_micro_appendix_tables(doc: Document) -> None:
    """Align appended micro appendix tables with the potability micro reference."""
    micro_ref = _water_micro_appendix_reference_document()
    if micro_ref is None:
        return
    appendix = _water_micro_appendix_tables_in_doc(doc)
    for table, ref_table in zip(appendix, micro_ref.tables[:3]):
        if len(table.columns) == len(ref_table.columns):
            _sync_water_table_from_reference(table, ref_table)
def _disclaimer_paragraph_chain(doc: Document) -> list[Paragraph]:
    chain: list[Paragraph] = []
    for para in doc.paragraphs:
        text = (para.text or "").strip().lower()
        if text.startswith("disclaimer"):
            chain.append(para)
        elif chain and text:
            chain.append(para)
        elif chain and not text:
            break
    return chain
def _apply_water_final_page_keep_together(doc: Document, *, has_micro: bool) -> None:
    chain: list[Paragraph] = []

    if not has_micro:
        blocks = _iter_observation_worksheet_tables(doc)
        if blocks:
            _title, last_table, _app = blocks[-1]
            chain.extend(_tail_formula_paragraphs_after_table(doc, last_table._tbl))

    if chain:
        _chain_keep_with_next(chain)
        for para in chain:
            _set_paragraph_keep_lines(para)
WATER_MICRO_FILTER_VOLUME_ML = "100"
_COLONY_CHOICE_RE = re.compile(r"observed\s*/\s*Not [Oo]bserved", re.IGNORECASE)
_OXIDASE_CHOICE_RE = re.compile(r"positive\s*/\s*Negative", re.IGNORECASE)


def _water_micro_sheet_inputs(by_key: dict[str, TestResultRow]) -> dict:
    """Shared observation-sheet inputs stored on either water micro result."""
    merged: dict = {}
    for key in ("water_total_coliform", "water_e_coli"):
        res = by_key.get(key)
        if res is None:
            continue
        for field, value in (res.inputs or {}).items():
            if str(value or "").strip():
                merged[field] = value
    return merged


def _water_micro_volume(by_key: dict[str, TestResultRow], key: str) -> str:
    """Volume for one result line, then the old shared field, then 100 ml."""
    sheet = _water_micro_sheet_inputs(by_key)
    raw = str(sheet.get(key) or "").strip()
    if not raw:
        raw = str(sheet.get("filter_volume_ml") or "").strip()
    return raw or WATER_MICRO_FILTER_VOLUME_ML


def _parse_sheet_date(raw) -> date | None:
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        pass
    parts = text.split("/")
    if len(parts) == 3 and all(part.isdigit() for part in parts):
        try:
            return date(int(parts[2]), int(parts[1]), int(parts[0]))
        except ValueError:
            return None
    return None


def _water_micro_result_label(
    by_key: dict[str, TestResultRow],
    test_key: str,
) -> str:
    res = by_key.get(test_key)
    if res is None:
        return ""
    val = (res.result_value or "").strip()
    if not val:
        val = str((res.inputs or {}).get("result_obs") or "").strip()
    lower = val.lower()
    if lower == "present":
        return "Present"
    if lower == "absent":
        return "Absent"
    return val


_YELLOW_FILLS = frozenset({"YELLOW", "FFFF00", "FFFF66", "FFFF99", "FFFF33"})
_PRESENT_ABSENT_RE = re.compile(r"present\s*/\s*absent", re.IGNORECASE)


def _run_is_yellow(run) -> bool:
    r_pr = run._element.find(qn("w:rPr"))
    if r_pr is None:
        return False
    highlight = r_pr.find(qn("w:highlight"))
    if highlight is not None:
        val = (highlight.get(qn("w:val")) or highlight.get("val") or "").lower()
        if val == "yellow":
            return True
    shading = r_pr.find(qn("w:shd"))
    if shading is not None:
        fill = (shading.get(qn("w:fill")) or shading.get("fill") or "").upper()
        if fill in _YELLOW_FILLS:
            return True
    return False


def _clear_highlight_container(container) -> None:
    if container is None:
        return
    highlight = container.find(qn("w:highlight"))
    if highlight is not None:
        val = (highlight.get(qn("w:val")) or highlight.get("val") or "").lower()
        if val == "yellow":
            container.remove(highlight)
    shading = container.find(qn("w:shd"))
    if shading is not None:
        fill = (shading.get(qn("w:fill")) or shading.get("fill") or "").upper()
        if fill in _YELLOW_FILLS:
            container.remove(shading)


def _clear_yellow_mark(run) -> None:
    """Drop the template highlight. Font size and the rest of the run stay."""
    _clear_highlight_container(run._element.find(qn("w:rPr")))


def _clear_paragraph_yellow(paragraph) -> None:
    """Drop yellow from the paragraph mark and from each run."""
    p_pr = paragraph._element.find(qn("w:pPr"))
    if p_pr is not None:
        _clear_highlight_container(p_pr)
        _clear_highlight_container(p_pr.find(qn("w:rPr")))
    for run in paragraph.runs:
        _clear_yellow_mark(run)


def _clear_cell_yellow(cell) -> None:
    for paragraph in cell.paragraphs:
        _clear_paragraph_yellow(paragraph)


def _write_yellow_run(run, text: str) -> None:
    run.text = text or ""
    _clear_yellow_mark(run)


def _yellow_runs_in_cell(cell) -> list:
    found = []
    for paragraph in cell.paragraphs:
        found.extend(run for run in paragraph.runs if _run_is_yellow(run))
    return found


def _replace_cell_yellow(cell, value: str) -> bool:
    """Write `value` into the cell's yellow run and clear any extra yellow runs."""
    runs = _yellow_runs_in_cell(cell)
    if not runs or not (value or "").strip():
        return False
    _write_yellow_run(runs[0], value)
    for run in runs[1:]:
        _write_yellow_run(run, "")
    return True


def _clear_adjacent_blank_runs(paragraph, run) -> None:
    """Drop spacer runs beside a replaced number so the sentence keeps one space."""
    runs = list(paragraph.runs)
    index = next(
        (i for i, item in enumerate(runs) if item._element is run._element),
        None,
    )
    if index is None:
        return
    for neighbor in (index - 1, index + 1):
        if 0 <= neighbor < len(runs) and not (runs[neighbor].text or "").strip():
            runs[neighbor].text = ""


def _distinct_row_cells(row) -> list:
    cells = []
    seen: set[int] = set()
    for cell in row.cells:
        marker = id(cell._tc)
        if marker in seen:
            continue
        seen.add(marker)
        cells.append(cell)
    return cells


def _identity_label_key(text: str) -> str:
    return " ".join((text or "").replace("\n", " ").split()).casefold().rstrip(":")


def _put_yellow_value(cell, value: str) -> None:
    """Write the value into this cell only, then drop run and paragraph yellow."""
    text = value or ""
    runs = _yellow_runs_in_cell(cell)
    if runs:
        _write_yellow_run(runs[0], text)
        for run in runs[1:]:
            _write_yellow_run(run, "")
    else:
        _set_cell(cell, text)
    _clear_cell_yellow(cell)


def _replace_yellow_phrase(cell, value: str) -> None:
    """Replace a yellow phrase inside a label cell. Leave the label text."""
    runs = _yellow_runs_in_cell(cell)
    if runs:
        _write_yellow_run(runs[0], value or "")
        for run in runs[1:]:
            _write_yellow_run(run, "")
    _clear_cell_yellow(cell)


def _strip_table_yellow(table) -> None:
    seen: set[int] = set()
    for row in table.rows:
        for cell in row.cells:
            marker = id(cell._tc)
            if marker in seen:
                continue
            seen.add(marker)
            _clear_cell_yellow(cell)


def _fill_labeled_yellow_values(row, mapping: dict[str, str]) -> None:
    """Write the cell after each label. Skip merged duplicates."""
    cells = _distinct_row_cells(row)
    index = 0
    while index < len(cells) - 1:
        key = _identity_label_key(cells[index].text)
        if key in mapping:
            _put_yellow_value(cells[index + 1], mapping[key])
            index += 2
            continue
        index += 1


def _fill_water_micro_cca_identity_table(
    table: Table,
    sample: SampleRecord,
    header: ProtocolHeader,
) -> None:
    if not table.rows:
        return
    _fill_labeled_yellow_values(
        table.rows[0],
        {
            "protocol no": header.protocol_no or "",
            "issued to": _protocol_micro_analyst(sample, header),
            "issued by": _protocol_issued_by_display(header.issued_by),
        },
    )
    if len(table.rows) > 1:
        _replace_yellow_phrase(table.rows[1].cells[0], sample.sample_name or "")
    if len(table.rows) > 3:
        labels = _distinct_row_cells(table.rows[2])
        values = _distinct_row_cells(table.rows[3])
        field_values = {
            "sample received on": _fmt_date(header.sample_received_on),
            "date of analysis": _analysis_date_display(header),
            "lab code": sample.lab_code or sample.sample_code or "",
        }
        for label_cell, value_cell in zip(labels, values):
            key = _identity_label_key(label_cell.text)
            if key in field_values:
                _put_yellow_value(value_cell, field_values[key])
    _strip_table_yellow(table)


def _fill_water_micro_cca_preparation(table: Table, volume: str) -> None:
    if not table.rows or not table.rows[0].cells:
        return
    volume = volume or WATER_MICRO_FILTER_VOLUME_ML
    cell = table.rows[0].cells[0]
    replaced = False
    for paragraph in cell.paragraphs:
        for run in paragraph.runs:
            if not _run_is_yellow(run):
                continue
            if not re.search(r"\d", run.text or ""):
                _clear_yellow_mark(run)
                continue
            run.text = re.sub(r"\d+(?:\.\d+)?", volume, run.text or "", count=1)
            _clear_yellow_mark(run)
            _clear_adjacent_blank_runs(paragraph, run)
            replaced = True
    if replaced:
        return
    text = re.sub(
        r"_{5,}",
        volume,
        _cell_text(cell),
        count=1,
    )
    _set_cell(cell, text)


def _fill_following_label_cell(row, label: str, value: str) -> None:
    if not value:
        return
    seen: set[int] = set()
    for idx, cell in enumerate(row.cells):
        if id(cell._tc) in seen:
            continue
        seen.add(id(cell._tc))
        if (cell.text or "").strip().lower() != label:
            continue
        for nxt in row.cells[idx + 1 :]:
            if nxt._tc is cell._tc:
                continue
            if not _replace_cell_yellow(nxt, value):
                _set_cell(nxt, value)
                for run in _yellow_runs_in_cell(nxt):
                    _clear_yellow_mark(run)
            return


def _fill_water_micro_cca_incubation(
    table: Table,
    header: ProtocolHeader,
    sheet: dict,
) -> None:
    if not table.rows:
        return
    row = table.rows[0]
    start = (
        _parse_sheet_date(sheet.get("incubation_from"))
        or header.date_of_analysis_from
        or header.date_of_analysis
    )
    end = (
        _parse_sheet_date(sheet.get("incubation_to"))
        or header.date_of_analysis_to
        or header.date_of_analysis
    )
    _fill_following_label_cell(row, "from date", _fmt_date(start))
    _fill_following_label_cell(row, "to date", _fmt_date(end))


def _replace_choice_in_paragraph(paragraph, pattern, replacement: str) -> bool:
    """Update the choice words in the run that already contains them."""
    for run in paragraph.runs:
        if pattern.search(run.text or ""):
            run.text = pattern.sub(replacement, run.text or "", count=1)
            _clear_yellow_mark(run)
            return True
    return False


def _replace_result_yellow(paragraph, choice: str, volume: str) -> bool:
    """Fill the yellow Present/Absent and volume runs. Leave the sentence around them."""
    wrote = False
    for run in list(paragraph.runs):
        if not _run_is_yellow(run):
            continue
        text = run.text or ""
        if _PRESENT_ABSENT_RE.search(text):
            run.text = _PRESENT_ABSENT_RE.sub(choice, text, count=1)
            _clear_yellow_mark(run)
            wrote = True
            continue
        if re.search(r"\d", text):
            run.text = re.sub(r"\d+(?:\.\d+)?", volume, text, count=1)
            _clear_yellow_mark(run)
            _clear_adjacent_blank_runs(paragraph, run)
            wrote = True
            continue
        _clear_yellow_mark(run)
    return wrote


def _zero_negative_left_indent(paragraph) -> None:
    """Stop a negative indent from drawing the line outside the cell border."""
    p_pr = paragraph._p.pPr
    if p_pr is None:
        return
    ind = p_pr.find(qn("w:ind"))
    if ind is not None:
        left = ind.get(qn("w:left"))
        if left is not None:
            try:
                if int(left) < 0:
                    ind.set(qn("w:left"), "0")
            except ValueError:
                pass
    r_pr = p_pr.find(qn("w:rPr"))
    if r_pr is None:
        return
    highlight = r_pr.find(qn("w:highlight"))
    if highlight is not None:
        val = (highlight.get(qn("w:val")) or highlight.get("val") or "").lower()
        if val == "yellow":
            r_pr.remove(highlight)


def _fill_water_micro_appearance_box(doc: Document, appearance: str) -> None:
    """Put the saved appearance on the 12 pt yellow run inside the value box."""
    if not (appearance or "").strip():
        return
    value = appearance.strip()
    for table in doc.tables:
        if not table.rows or len(table.rows) != 1:
            continue
        cell = table.rows[0].cells[0]
        blob = (cell.text or "").lower()
        if "sample preparation" in blob or "fssai" in blob or "from date" in blob:
            continue
        yellow = _yellow_runs_in_cell(cell)
        if not yellow:
            continue
        _write_yellow_run(yellow[0], value)
        for paragraph in cell.paragraphs:
            _zero_negative_left_indent(paragraph)
            for run in paragraph.runs:
                if run._element is yellow[0]._element:
                    continue
                run.text = ""
                _clear_yellow_mark(run)
        return


def _report_generation_date(generated_at: str) -> str:
    """dd/mm/yyyy from the preview or generate stamp, otherwise today."""
    stamp = (generated_at or "").strip()
    if stamp and " " in stamp:
        try:
            return date.fromisoformat(stamp.split()[0]).strftime("%d/%m/%Y")
        except ValueError:
            pass
    if stamp:
        parsed = _parse_sheet_date(stamp)
        if parsed is not None:
            return _fmt_date(parsed)
        return stamp
    return _protocol_signature_date_today()


def _micro_paragraph_has_page_break(element) -> bool:
    if element is None or element.tag != qn("w:p"):
        return False
    p_pr = element.find(qn("w:pPr"))
    if p_pr is not None and (
        p_pr.find(qn("w:pageBreakBefore")) is not None
        or p_pr.find(qn("w:sectPr")) is not None
    ):
        return True
    return any(
        (br.get(qn("w:type")) or "") == "page" for br in element.iter(qn("w:br"))
    )


def _leave_one_blank_before(paragraph_el) -> None:
    """Keep a single empty paragraph before the signature. No page break."""
    blanks = []
    previous = paragraph_el.getprevious()
    while previous is not None and previous.tag == qn("w:p"):
        if _micro_paragraph_has_page_break(previous):
            break
        text = "".join(node.text or "" for node in previous.iter(qn("w:t"))).strip()
        if text:
            break
        blanks.append(previous)
        previous = previous.getprevious()
    if not blanks:
        paragraph_el.addprevious(OxmlElement("w:p"))
        return
    for extra in blanks[1:]:
        parent = extra.getparent()
        if parent is not None:
            parent.remove(extra)


def _fill_signature_yellow_runs(paragraph, value: str) -> None:
    """Write the app value into the yellow run. Leave the reference font."""
    yellow = [run for run in paragraph.runs if _run_is_yellow(run)]
    if not yellow:
        return
    _write_yellow_run(yellow[0], value)
    for run in yellow[1:]:
        _write_yellow_run(run, "")
    _clear_paragraph_yellow(paragraph)


def _fill_micro_signature_container(container, analyst: str, generated_at: str) -> None:
    """Fill name and date inside the reference signature. Do not rebuild the lines."""
    name = (analyst or "").strip()
    date_label = _report_generation_date(generated_at)
    paragraphs = getattr(container, "paragraphs", None)
    if paragraphs is None:
        paragraphs = [container]
    for paragraph in paragraphs:
        lower = " ".join((paragraph.text or "").split()).lower()
        if lower.startswith("name"):
            _fill_signature_yellow_runs(paragraph, name)
        elif lower.startswith("dated"):
            _fill_signature_yellow_runs(paragraph, date_label)


def _replace_micro_cca_signature(
    doc: Document,
    analyst: str,
    generated_at: str,
) -> None:
    """Keep the MICRO(Water) signature lines and write the analyst name and date."""
    for table in doc.tables:
        rows = table._tbl.findall(qn("w:tr"))
        if not rows:
            continue
        first = "".join(
            node.text or "" for node in rows[0].iter(qn("w:t"))
        ).strip().lower()
        if not (
            first.startswith("analysed by") or first.startswith("analyzed by")
        ):
            continue
        for tr in rows:
            for tc in tr.findall(qn("w:tc")):
                for paragraph_el in tc.findall(qn("w:p")):
                    _fill_micro_signature_container(
                        Paragraph(paragraph_el, doc),
                        analyst,
                        generated_at,
                    )
        return
    for paragraph in doc.paragraphs:
        _fill_micro_signature_container(paragraph, analyst, generated_at)


def _fill_water_micro_cca_paragraphs(
    doc: Document,
    sample: SampleRecord,
    header: ProtocolHeader,
    by_key: dict[str, TestResultRow],
    generated_at: str = "",
) -> None:
    coliform = _water_micro_result_label(by_key, "water_total_coliform")
    e_coli = _water_micro_result_label(by_key, "water_e_coli")
    analyst = _protocol_micro_analyst(sample, header)
    sheet = _water_micro_sheet_inputs(by_key)
    coliform_volume = _water_micro_volume(by_key, "coliform_volume_ml")
    ecoli_volume = _water_micro_volume(by_key, "ecoli_volume_ml")
    pink = str(sheet.get("pink_colonies") or "").strip()
    oxidase = str(sheet.get("oxidase") or "").strip()
    blue = str(sheet.get("blue_colonies") or "").strip()
    _fill_water_micro_appearance_box(
        doc, _appearance_result_text(header, by_key)
    )
    for para in doc.paragraphs:
        raw = para.text or ""
        stripped = raw.strip()
        lower = stripped.lower()
        if lower.startswith("a)"):
            if not _replace_choice_in_paragraph(para, _COLONY_CHOICE_RE, pink):
                _set_paragraph_text(para, _COLONY_CHOICE_RE.sub(pink, raw, count=1))
            _clear_paragraph_yellow(para)
            continue
        if lower.startswith("b)"):
            if not _replace_choice_in_paragraph(para, _OXIDASE_CHOICE_RE, oxidase):
                _set_paragraph_text(para, _OXIDASE_CHOICE_RE.sub(oxidase, raw, count=1))
            _clear_paragraph_yellow(para)
            continue
        if lower.startswith("c)"):
            if not _replace_choice_in_paragraph(para, _COLONY_CHOICE_RE, blue):
                _set_paragraph_text(para, _COLONY_CHOICE_RE.sub(blue, raw, count=1))
            _clear_paragraph_yellow(para)
            continue
        if lower.startswith("coliform are"):
            choice = coliform or "present / absent"
            if not _replace_result_yellow(para, choice, coliform_volume):
                _set_paragraph_text(
                    para,
                    f"Coliform are {choice} in {coliform_volume} ml of water sample tested.",
                )
            continue
        if lower.startswith("e. coli are") or lower.startswith("e.coli are"):
            choice = e_coli or "present / absent"
            if not _replace_result_yellow(para, choice, ecoli_volume):
                _set_paragraph_text(
                    para,
                    f"E. coli are {choice} in {ecoli_volume} ml of water sample tested.",
                )
            continue
    _replace_micro_cca_signature(doc, analyst, generated_at)


def _paragraph_has_box_border(element) -> bool:
    p_pr = element.find(qn("w:pPr"))
    return p_pr is not None and p_pr.find(qn("w:pBdr")) is not None


def _element_text(element) -> str:
    return "".join(node.text or "" for node in element.iter(qn("w:t"))).strip()


def _drop_water_micro_trailing_page(doc: Document) -> None:
    """Drop the bordered junk line and blank paragraphs after the signature."""
    anchor = None
    for child in doc.element.body:
        if child.tag == qn("w:tbl"):
            text = _element_text(child).lower()
            if "analysed by" in text or "analyzed by" in text:
                anchor = child
            continue
        if child.tag != qn("w:p"):
            continue
        text = _element_text(child).lower()
        if (
            text.startswith("analysed by")
            or text.startswith("analyzed by")
            or _is_footer_signature_continuation(text)
        ):
            anchor = child
    if anchor is None:
        for child in list(doc.element.body):
            if child.tag == qn("w:p") and _paragraph_has_box_border(child):
                parent = child.getparent()
                if parent is not None:
                    parent.remove(child)
        return
    element = anchor.getnext()
    while element is not None and element.tag != qn("w:sectPr"):
        nxt = element.getnext()
        if element.tag != qn("w:p"):
            break
        text = _element_text(element)
        if text.lower().startswith("disclaimer"):
            break
        if not text or _paragraph_has_box_border(element):
            parent = element.getparent()
            if parent is not None:
                parent.remove(element)
            element = nxt
            continue
        break


def _strip_water_micro_yellow(doc: Document) -> None:
    """Drop yellow highlight left on labels after the app values are written."""
    for highlight in list(doc.element.findall(".//" + qn("w:highlight"))):
        val = (highlight.get(qn("w:val")) or highlight.get("val") or "").lower()
        if val != "yellow":
            continue
        parent = highlight.getparent()
        if parent is not None:
            parent.remove(highlight)
    for shading in list(doc.element.findall(".//" + qn("w:shd"))):
        fill = (shading.get(qn("w:fill")) or shading.get("fill") or "").upper()
        if fill not in _YELLOW_FILLS:
            continue
        parent = shading.getparent()
        if parent is not None:
            parent.remove(shading)


def _fill_water_micro_cca_page(
    doc: Document,
    sample: SampleRecord,
    header: ProtocolHeader,
    by_key: dict[str, TestResultRow],
    generated_at: str = "",
) -> None:
    sheet = _water_micro_sheet_inputs(by_key)
    coliform_volume = _water_micro_volume(by_key, "coliform_volume_ml")
    for table in doc.tables:
        blob = table_text(table).lower()
        if "fssai" in blob or ("ref. method" in blob and "lab code" in blob):
            _fill_water_micro_cca_identity_table(table, sample, header)
        elif "sample preparation" in blob:
            _fill_water_micro_cca_preparation(table, coliform_volume)
        elif "cca plate" in blob or "from date" in blob:
            _fill_water_micro_cca_incubation(table, header, sheet)
    _fill_water_micro_cca_paragraphs(
        doc, sample, header, by_key, generated_at=generated_at
    )
    _drop_water_micro_trailing_page(doc)
    _strip_water_micro_yellow(doc)


def fill_water_micro_protocol_docx_bytes(
    sample: SampleRecord,
    header: ProtocolHeader,
    results: list[TestResultRow],
    generated_by: str = "",
    generated_at: str = "",
) -> bytes:
    """Water micro analyst protocol: reference/MICRO(Water).docx with yellow values filled."""
    path = WATER_POTABILITY_MICRO_APPENDIX_PATH
    if not path.exists():
        raise FileNotFoundError(f"Water micro protocol template missing: {path}")
    doc = Document(io.BytesIO(path.read_bytes()))
    by_key = {row.test_key: row for row in results}
    _fill_water_micro_cca_page(
        doc, sample, header, by_key, generated_at=generated_at
    )
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def _append_water_micro_cca_page(
    doc: Document,
    sample: SampleRecord,
    header: ProtocolHeader,
    by_key: dict[str, TestResultRow],
    generated_at: str = "",
) -> None:
    """Last protocol page: body cloned from reference/MICRO(Water).docx."""
    micro_ref = _water_micro_appendix_reference_document()
    if micro_ref is None:
        return
    doc.add_section(WD_SECTION.NEW_PAGE)
    sect_pr = doc.element.body[-1]
    r_map: dict[str, str] = {}
    for child in list(micro_ref.element.body):
        if child.tag == qn("w:sectPr"):
            continue
        cloned = deepcopy(child)
        _remap_embedded_images(micro_ref.part, doc.part, cloned, r_map)
        sect_pr.addprevious(cloned)
    _fill_water_micro_cca_page(
        doc, sample, header, by_key, generated_at=generated_at
    )
    _ensure_water_micro_section_header(doc, sample, header)
    _ensure_water_protocol_section_headers(
        doc, sample, header, has_micro=True
    )


def _is_water_description_readings_table(table: Table) -> bool:
    if not table.rows:
        return False
    header = " ".join(_cell_text(cell) for cell in table.rows[0].cells).lower()
    return "description" in header and "reading" in header


def _keep_water_worksheet_with_title(
    title: Paragraph,
    table: Table,
    leading: list[Paragraph],
) -> None:
    """Move the title and every worksheet row together. Do not glue the next test."""
    for row in table.rows:
        _set_row_cant_split(row)
    paragraphs: list[Paragraph] = [title, *leading]
    seen: set[int] = set()
    for row in table.rows:
        for cell in row.cells:
            for para in cell.paragraphs:
                key = id(para._element)
                if key in seen:
                    continue
                seen.add(key)
                paragraphs.append(para)
    for para in paragraphs[:-1]:
        _set_paragraph_keep_with_next(para)
    if paragraphs:
        _clear_paragraph_keep_with_next(paragraphs[-1])


def _keep_water_worksheet_blocks_together(doc: Document) -> None:
    """Keep each Description/Readings worksheet with the title above it."""
    for child in list(doc.element.body):
        if not child.tag.endswith("p"):
            continue
        title = Paragraph(child, doc)
        if not (title.text or "").strip():
            continue
        nxt = child.getnext()
        leading: list[Paragraph] = []
        while nxt is not None and nxt.tag.endswith("p"):
            if _paragraph_is_page_break_only(nxt):
                nxt = None
                break
            blank = Paragraph(nxt, doc)
            if (blank.text or "").strip():
                nxt = None
                break
            leading.append(blank)
            nxt = nxt.getnext()
        if nxt is None or not nxt.tag.endswith("tbl"):
            continue
        table = Table(nxt, doc)
        if not _is_water_description_readings_table(table):
            continue
        _keep_water_worksheet_with_title(title, table, leading)


def _drop_empty_paragraphs_after_other_tests(doc: Document) -> None:
    """Drop the blank lines after Other Tests. They open a page with no body text."""
    body = doc.element.body
    for child in reversed(list(body)):
        if child.tag == qn("w:sectPr"):
            continue
        if not child.tag.endswith("p"):
            break
        if (Paragraph(child, doc).text or "").strip():
            break
        parent = child.getparent()
        if parent is not None:
            parent.remove(child)


def _finalize_water_protocol_doc(
    doc: Document,
    sample: SampleRecord,
    header: ProtocolHeader,
    by_key: dict[str, TestResultRow],
    *,
    generated_by: str = "",
    generated_at: str = "",
    include_water_micro: bool | None = None,
) -> None:
    """
    Write app values into the 15 Dec chemical sheet and leave its layout alone.

    ``include_water_micro=False`` drops Total Coliform and E. coli for a
    chemical-only protocol. None keeps the sample's own micro tests.
    The micro page is still appended from MICRO(Water).docx.
    """
    if include_water_micro is False:
        has_micro = False
    elif include_water_micro is True:
        has_micro = True
    else:
        has_micro = _water_sample_includes_micro(sample)
    _prune_water_template_micro_appendix(doc)
    _ensure_water_protocol_section_headers(doc, sample, header, has_micro=has_micro)
    _fill_appearance_worksheet_block(doc, header, by_key)
    _remove_blank_band_above_water_appearance(doc)
    analyst = (generated_by or "").strip() or _protocol_chemical_analyst(sample, header)
    _fill_water_body_analyst_signature(doc, analyst)
    _keep_water_worksheet_blocks_together(doc)
    _drop_empty_paragraphs_after_other_tests(doc)
    if has_micro:
        _apply_water_micro_block_page_layout(doc)
        _trim_water_micro_block_tail(doc)
        _remove_duplicate_page_break_before_water_micro(doc)
        _append_water_micro_cca_page(
            doc, sample, header, by_key, generated_at=generated_at
        )
        _fill_water_body_analyst_signature(doc, analyst)


def _printable_water_table_target_twips(doc: Document) -> int | None:
    """Letterhead table width. Water tables match the header, not the 6.5 inch cap."""
    return _water_header_first_table_width_twips(doc)
def _iter_water_footer_tables(doc: Document):
    for section in doc.sections:
        yield from section.footer.tables
        if section.different_first_page_header_footer:
            yield from section.first_page_footer.tables
def _match_water_tables_to_header_width(doc: Document) -> None:
    """Scale every body and footer table to the letterhead width and left indent."""
    target = _water_header_first_table_width_twips(doc)
    if not target:
        return
    header_table = _water_header_first_table(doc)
    header_ind = _table_tbl_ind_twips(header_table) if header_table else None

    def _apply(table, *, inline: bool) -> None:
        if inline:
            _make_table_inline(table)
        cols = _table_grid_col_twips(table)
        if cols and sum(cols) != target:
            _scale_table_grid_to_width(table, target)
        if header_ind is not None:
            _set_table_tbl_ind(table, header_ind)

    for table in doc.tables:
        _apply(table, inline=True)
    for table in _iter_water_footer_tables(doc):
        _apply(table, inline=False)
def _match_water_header_identity_table_widths(doc: Document) -> None:
    """Protocol No / Issued to / Issued by row matches letterhead width, equal columns."""
    target = _water_header_first_table_width_twips(doc)
    if not target:
        return
    letterhead = _water_header_first_table(doc)
    header_ind = _table_tbl_ind_twips(letterhead) if letterhead else None

    def _apply_header_part(hdr) -> None:
        if not hdr.tables:
            return
        identity = hdr.tables[-1]
        if not identity.rows or len(identity.columns) < 6:
            return
        label = (identity.rows[0].cells[0].text or "").strip().lower()
        if "protocol" not in label:
            return
        _set_table_equal_column_widths(
            identity, target, enforce_printable_cap=False
        )
        if header_ind is not None:
            _set_table_tbl_ind(identity, header_ind)

    for section in doc.sections:
        _apply_header_part(section.header)
        if section.different_first_page_header_footer:
            _apply_header_part(section.first_page_header)
def _apply_water_whole_worksheet_keep_together(doc: Document) -> None:
    """Each chemical test worksheet (title + table) moves to the next page as one block."""
    for title, table, is_appearance in _iter_observation_worksheet_tables(doc):
        if is_appearance:
            continue
        _make_table_inline(table)
        for row in table.rows:
            _set_row_cant_split(row)
            _apply_keep_with_next_to_row(row, skip_if_last=False)
        chain: list = []
        if title is not None:
            chain.append(title)
        chain.extend(_paragraphs_in_table(table))
        if chain:
            _chain_keep_with_next(chain)
            _set_paragraph_keep_lines(chain[-1])
            _clear_paragraph_keep_with_next(chain[-1])
    for table in doc.tables:
        if not _is_water_physical_parameters_table(table):
            continue
        title = _section_title_paragraph_for_table(doc, table)
        _make_table_inline(table)
        for row in table.rows:
            _set_row_cant_split(row)
            _apply_keep_with_next_to_row(row, skip_if_last=False)
        chain = []
        if title is not None:
            chain.append(title)
        chain.extend(_paragraphs_in_table(table))
        if chain:
            _chain_keep_with_next(chain)
            _set_paragraph_keep_lines(chain[-1])
            _clear_paragraph_keep_with_next(chain[-1])
        break
def _normalize_water_page1_sample_table(
    doc: Document | None = None,
    *,
    table: Table | None = None,
) -> None:
    """Leave the 15 Dec 2×6 sample block intact. Older grids still collapse to 2×4."""
    if table is None:
        if doc is None or not doc.tables:
            return
        table = doc.tables[0]
    if not table.rows or _is_summary_table(table):
        return
    first_label = (table.rows[0].cells[0].text or "").strip().lower()
    if (
        len(table.rows) >= 2
        and len(table.columns) >= 6
        and first_label.startswith("sample name")
    ):
        return

    if len(table.rows) >= 4 and len(table.columns) >= 8:
        r2, r3 = table.rows[2], table.rows[3]
        sample_name = _cell_text(r2.cells[2]) if len(r2.cells) > 2 else ""
        received = _cell_text(r2.cells[6]) if len(r2.cells) > 6 else ""
        lab_code = _cell_text(r3.cells[2]) if len(r3.cells) > 2 else ""
        analysis = _cell_text(r3.cells[6]) if len(r3.cells) > 6 else ""
        while len(table.rows) > 2:
            table._tbl.remove(table.rows[0]._tr)
        if len(table.columns) > 4:
            _prune_table_to_column_count(table, 4)
        r0, r1 = table.rows[0], table.rows[1]
        _set_cell(r0.cells[0], "Sample Name:")
        _set_cell(r0.cells[1], sample_name)
        _set_cell(r0.cells[2], "Sample Received On:")
        _set_cell(r0.cells[3], received)
        _set_cell(r1.cells[0], "Lab Code No")
        _set_cell(r1.cells[1], lab_code)
        _set_cell(r1.cells[2], "Date of Analysis:")
        _set_cell(r1.cells[3], analysis)
        return

    first = (table.rows[0].cells[0].text or "").strip().lower()
    if first.startswith("protocol no"):
        table._tbl.remove(table.rows[0]._tr)

    if len(table.columns) > 4:
        _prune_table_to_column_count(table, 4)

    while len(table.rows) > 2:
        table._tbl.remove(table.rows[-1]._tr)
def _water_header_first_table(doc: Document):
    """Letterhead table used as page-1 width master."""
    if doc.sections and doc.sections[0].header.tables:
        return doc.sections[0].header.tables[0]
    ref = _water_reference_document()
    if ref is not None and ref.sections[0].header.tables:
        return ref.sections[0].header.tables[0]
    return None
def _water_header_first_table_width_twips(doc: Document) -> int | None:
    table = _water_header_first_table(doc)
    if table is None:
        return None
    cols = _table_grid_col_twips(table)
    total = sum(cols) if cols else 0
    return total if total > 0 else None
def _water_page1_body_tables_for_width_unify(doc: Document) -> list:
    """Sample / identity / Result Table on page 1 (stop before worksheets or micro)."""
    result: list = []
    for table in doc.tables:
        if _is_water_micro_observation_table(table):
            break
        if _is_worksheet_table(table) or _is_appearance_only_table(table):
            break
        if _is_summary_table(table):
            result.append(table)
            return result
        if _is_sample_info_table(table):
            result.append(table)
            continue
        if _is_repeat_protocol_header_table(table):
            result.append(table)
            continue
        if _water_table_contains_protocol_no(table):
            result.append(table)
            continue
        if result:
            break
    return result
def _unify_water_page1_tables_to_header(doc: Document) -> None:
    """Match page-1 body tables to header outer width; preserve column proportions."""
    target = _printable_water_table_target_twips(doc)
    if not target:
        return
    header_table = _water_header_first_table(doc)
    header_ind = _table_tbl_ind_twips(header_table) if header_table else None
    for table in _water_page1_body_tables_for_width_unify(doc):
        _make_table_inline(table)
        cols = _table_grid_col_twips(table)
        total = sum(cols) if cols else 0
        if total != target:
            _scale_table_grid_to_width(table, target)
        if header_ind is not None:
            _set_table_tbl_ind(table, header_ind)
def _resync_water_page1_tables_from_reference(doc: Document) -> None:
    """Re-align page-1 sample + summary grids after late sample-table normalize."""
    ref = _water_reference_document()
    if ref is None or not doc.tables:
        return
    if len(doc.tables[0].columns) == len(ref.tables[0].columns):
        _sync_water_table_from_reference(doc.tables[0], ref.tables[0])
        _make_table_inline(doc.tables[0])
    if len(doc.tables) >= 2 and len(ref.tables) >= 2:
        summary = doc.tables[1]
        if _is_summary_table(summary) and len(summary.columns) == len(
            ref.tables[1].columns
        ):
            _sync_water_table_from_reference(summary, ref.tables[1])
            _make_table_inline(summary)
def _append_water_protocol_disclaimer(doc: Document, header: ProtocolHeader) -> None:
    from services.docx_layout import style_compact_disclaimer_paragraph

    lines = format_protocol_disclaimer_paragraphs(header.protocol_disclaimer_text)
    if not lines:
        return
    doc.add_paragraph("")
    for line in lines:
        para = doc.add_paragraph(line)
        is_title = line.strip().lower().startswith("disclaimer")
        style_compact_disclaimer_paragraph(
            para,
            bold=is_title,
            color_hex=WATER_DISCLAIMER_COLOR,
            font_name=WATER_BODY_FONT,
        )
def _apply_table_borders(table) -> None:
    """Full box borders on summary and worksheet tables."""
    tbl = table._tbl
    tbl_pr = tbl.tblPr
    if tbl_pr is None:
        tbl_pr = OxmlElement("w:tblPr")
        tbl.insert(0, tbl_pr)
    existing = tbl_pr.find(qn("w:tblBorders"))
    if existing is not None:
        tbl_pr.remove(existing)
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        element = OxmlElement(f"w:{edge}")
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), "4")
        element.set(qn("w:space"), "0")
        element.set(qn("w:color"), "000000")
        borders.append(element)
    tbl_pr.append(borders)
def _apply_protocol_table_borders(doc: Document, *, water: bool = False) -> None:
    """Border page-1 summary and observation worksheet tables (all protocol types)."""
    from services.docx_layout import apply_subtle_table_borders

    border_fn = (
        (lambda t: apply_subtle_table_borders(t, color=WATER_BORDER_COLOR, sz=2))
        if water
        else _apply_table_borders
    )
    summary = _find_summary_table(doc)
    if summary is not None and not water:
        border_fn(summary)
    for table in doc.tables:
        if _is_repeat_protocol_header_table(table):
            continue
        if _is_uploaded_formula_layout_table(table):
            continue
        if table is summary and not water:
            continue
        if water and table is doc.tables[0]:
            continue
        if water and (
            _is_worksheet_table(table)
            or _is_water_micro_observation_table(table)
            or table is summary
        ):
            continue
        if _is_worksheet_table(table) or _is_appearance_only_table(table):
            border_fn(table)
def _nutrition_page1_header_table_xml():
    """Clone the Basic Nutrition body header table (2 rows before identity insert)."""
    if not NUTRITION_TEMPLATE_PATH.exists():
        return None
    ref = Document(str(NUTRITION_TEMPLATE_PATH))
    if not ref.tables:
        return None
    return deepcopy(ref.tables[0]._tbl)
def _nutrition_repeating_header_table_xml():
    """Clone the nutrition section-header identity table (Protocol No row)."""
    if not NUTRITION_TEMPLATE_PATH.exists():
        return None
    ref = Document(str(NUTRITION_TEMPLATE_PATH))
    if not ref.sections[0].header.tables:
        return None
    return deepcopy(ref.sections[0].header.tables[0]._tbl)
def _remap_embedded_images(
    source_part,
    target_part,
    element,
    r_id_map: dict[str, str] | None = None,
) -> None:
    """Copy inline header/footer images when cloning XML into another document."""
    if r_id_map is None:
        r_id_map = {}
    embed_attr = qn("r:embed")
    for blip in element.iter():
        if blip.tag != qn("a:blip"):
            continue
        old_r_id = blip.get(embed_attr)
        if not old_r_id:
            continue
        if old_r_id in r_id_map:
            blip.set(embed_attr, r_id_map[old_r_id])
            continue
        try:
            source_image = source_part.related_parts[old_r_id]
        except KeyError:
            continue
        new_r_id = _relate_cloned_image(target_part, source_image)
        if not new_r_id:
            continue
        r_id_map[old_r_id] = new_r_id
        blip.set(embed_attr, new_r_id)
def _relate_cloned_image(target_part, source_image) -> str:
    """Copy image bytes onto a new media part so part names do not collide."""
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    from docx.parts.image import ImagePart

    blob = getattr(source_image, "blob", None)
    if not blob:
        return ""
    content_type = source_image.content_type or "image/jpeg"
    if "png" in content_type:
        ext = "png"
    elif "gif" in content_type:
        ext = "gif"
    else:
        ext = "jpg"
    partname = target_part.package.next_partname(f"/word/media/image%d.{ext}")
    image_part = ImagePart(partname, content_type, bytes(blob))
    return target_part.relate_to(image_part, RT.IMAGE)
def _fill_letterhead_pages_count(header) -> None:
    """Replace static Pages value with a Word NUMPAGES field (total page count)."""
    from services.docx_layout import _append_field_run

    for table in header.tables:
        for row in table.rows:
            cells = row.cells
            for idx, cell in enumerate(cells):
                label = (cell.text or "").strip().lower()
                if not label.startswith("pages"):
                    continue
                value_cell = cells[idx + 1] if idx + 1 < len(cells) else cell
                para = value_cell.paragraphs[0] if value_cell.paragraphs else value_cell.add_paragraph()
                _set_paragraph_text(para, "")
                _append_field_run(para, " NUMPAGES ", placeholder="1")
                return
def _apply_letterhead_logo_blob(header) -> None:
    """Swap header image bytes for the circular Surendra Laboratories logo."""
    if not PROTOCOL_LETTERHEAD_LOGO_PATH.exists():
        return
    blob = PROTOCOL_LETTERHEAD_LOGO_PATH.read_bytes()
    for rel in header.part.rels.values():
        if "image" in rel.reltype:
            rel.target_part._blob = blob
