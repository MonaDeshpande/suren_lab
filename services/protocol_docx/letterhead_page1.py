"""Protocol DOCX part 6 (defs only; loaded into shared namespace)."""

def _copy_protocol_letterhead_header(doc: Document) -> bool:
    """Clone letterhead header from protocol header/footer reference with logo images intact."""
    ref_path = _protocol_layout_reference_path()
    ref_doc = Document(str(ref_path))
    ref_header = ref_doc.sections[0].header
    ref_part = ref_header.part

    for section in doc.sections:
        header = section.header
        header.is_linked_to_previous = False
        hdr_el = header._element
        for child in list(hdr_el):
            hdr_el.remove(child)
        r_id_map: dict[str, str] = {}
        for child in ref_header._element:
            new_child = deepcopy(child)
            _remap_embedded_images(ref_part, header.part, new_child, r_id_map)
            hdr_el.append(new_child)
        _apply_letterhead_logo_blob(header)
        _fill_letterhead_pages_count(header)
    return True
def _protocol_letterhead_header_children_xml() -> list[Any]:
    """Legacy helper — prefer _copy_protocol_letterhead_header()."""
    ref_path = _protocol_layout_reference_path()
    ref_hdr = Document(str(ref_path)).sections[0].header._element
    return [deepcopy(child) for child in ref_hdr]
def _fill_protocol_letterhead_header(header, proto_header: ProtocolHeader) -> None:
    """Fill dynamic letterhead fields (page count only; no protocol number in header)."""
    del proto_header
    _fill_letterhead_pages_count(header)
def _is_legacy_page1_header_table(table) -> bool:
    if not table.rows or _is_summary_table(table):
        return False
    if _is_repeat_protocol_header_table(table):
        return True
    first = (table.rows[0].cells[0].text or "").strip().lower()
    return first.startswith("protocol no") or first.startswith("sample name")
def _is_sample_info_table(table) -> bool:
    if not table.rows or _is_summary_table(table):
        return False
    first = (table.rows[0].cells[0].text or "").strip().lower()
    return first.startswith("sample name")
def _fill_reference_sample_info_table(
    table,
    sample: SampleRecord,
    header: ProtocolHeader,
) -> None:
    """Fill the page-1 sample table, including Issued to and Issued by."""
    if len(table.rows) >= 2 and len(table.rows[0].cells) >= 4:
        _set_cell(table.rows[0].cells[0], "Sample Name")
        _set_cell(table.rows[0].cells[1], sample.sample_name or "")
        _set_cell(table.rows[0].cells[2], "Sample Received on")
        _set_cell(table.rows[0].cells[3], _fmt_date(header.sample_received_on))
        _set_cell(table.rows[1].cells[0], "Lab Code")
        _set_cell(
            table.rows[1].cells[1],
            sample.lab_code or sample.sample_code or "",
        )
        _set_cell(table.rows[1].cells[2], "Date of Analysis")
        _set_cell(table.rows[1].cells[3], _analysis_date_display(header))
        if len(table.rows) < 3:
            table._tbl.append(deepcopy(table.rows[-1]._tr))
        issued = table.rows[2]
        if len(issued.cells) >= 4:
            _set_cell(issued.cells[0], "Sample Issued to")
            _set_cell(issued.cells[1], _protocol_issued_to(sample, header))
            _set_cell(issued.cells[2], "Sample Issued by")
            _set_cell(
                issued.cells[3],
                _protocol_issued_by_display(header.issued_by),
            )
def _remove_body_tables_before_summary(doc: Document) -> None:
    summary = _find_summary_table(doc)
    if summary is None:
        return
    body = doc.element.body
    for child in list(body):
        if child is summary._tbl:
            break
        if child.tag.endswith("tbl"):
            body.remove(child)
def _replace_page1_body_with_reference_layout(
    doc: Document,
    sample: SampleRecord,
    header: ProtocolHeader,
) -> None:
    """
    Match Basic Nutrition reference page-1 body:

    Sample-info table -> Result Table: -> summary table.
    Issued to and Issued by are on that sample table. The logo letterhead
    does not carry the protocol identity row.
    """
    summary = _find_summary_table(doc)
    if summary is None:
        return
    _remove_body_tables_before_summary(doc)

    tbl_xml = _nutrition_page1_header_table_xml()
    if tbl_xml is None:
        return

    insert_before = summary._tbl
    prev = summary._tbl.getprevious()
    while prev is not None:
        if prev.tag.endswith("p"):
            para = Paragraph(prev, doc)
            if (para.text or "").strip() == "Result Table:":
                insert_before = prev
                break
        if prev.tag.endswith("tbl"):
            break
        prev = prev.getprevious()

    insert_before.addprevious(deepcopy(tbl_xml))
    for table in doc.tables:
        if table is summary:
            break
        if _is_sample_info_table(table):
            _fill_reference_sample_info_table(table, sample, header)
            _make_table_inline(table)
            for row in table.rows:
                _set_row_cant_split(row)
            break
def _nutrition_header_trailing_paragraphs_xml() -> list[Any]:
    """Clone blank header paragraphs after the Protocol No table in the nutrition ref."""
    if not NUTRITION_TEMPLATE_PATH.exists():
        return []
    ref_hdr = Document(str(NUTRITION_TEMPLATE_PATH)).sections[0].header._element
    trailing: list[Any] = []
    seen_table = False
    for child in ref_hdr:
        if child.tag.endswith("tbl"):
            seen_table = True
            trailing.clear()
            continue
        if seen_table and child.tag.endswith("p"):
            trailing.append(deepcopy(child))
    return trailing
def _normalize_food_protocol_section_header_spacing(doc: Document) -> None:
    """Match Basic Nutrition gap: Protocol No table first, then trailing blank lines."""
    trailing_paras = _nutrition_header_trailing_paragraphs_xml()
    if not trailing_paras:
        return

    for section in doc.sections:
        hdr_el = section.header._element
        protocol_tbl = None
        for table in section.header.tables:
            if table.rows and len(table.rows[0].cells) >= 6:
                protocol_tbl = table._tbl
                break
        if protocol_tbl is None:
            continue

        for child in list(hdr_el):
            if child is protocol_tbl:
                continue
            hdr_el.remove(child)

        for para_xml in trailing_paras:
            hdr_el.append(deepcopy(para_xml))
def _apply_repeating_protocol_header(doc: Document, header: ProtocolHeader) -> bool:
    """
    Apply section header from protocol.docx letterhead or nutrition identity row.

    Returns True when the protocol.docx letterhead (logo + NUMPAGES) was applied.
    """
    if _copy_protocol_letterhead_header(doc):
        return True

    tbl_xml = _nutrition_repeating_header_table_xml()
    if tbl_xml is None:
        return False
    for section in doc.sections:
        hdr = section.header
        for table in list(hdr.tables):
            parent = table._tbl.getparent()
            if parent is not None:
                parent.remove(table._tbl)
        hdr._element.append(deepcopy(tbl_xml))
        table = hdr.tables[-1]
        if table.rows and len(table.rows[0].cells) >= 6:
            cells = table.rows[0].cells
            _set_cell(cells[1], header.protocol_no or "")
            _set_cell(cells[3], header.issued_to or "")
            _set_cell(cells[5], header.issued_by or "")
    return False
def _appearance_result_text(
    header: ProtocolHeader,
    by_key: dict[str, TestResultRow],
) -> str:
    if "appearance" in by_key:
        text = (by_key["appearance"].result_value or "").strip()
        if text:
            return text
    return (header.appearance_text or "").strip()
def _is_water_physical_parameters_table(table: Table) -> bool:
    if not table.rows or len(table.columns) not in (4, 5):
        return False
    hdr = " ".join(_cell_text(c) for c in table.rows[0].cells).lower()
    return "parameter" in hdr
def _water_appearance_body_paragraph(doc: Document) -> Paragraph | None:
    """Bordered APPEARANCE paragraph on water protocols (observation section)."""
    seen_observation = False
    for para in doc.paragraphs:
        text = (para.text or "").strip()
        if _is_observation_heading(text):
            seen_observation = True
            continue
        if not seen_observation:
            continue
        upper = text.upper()
        if "APPEARANCE" in upper:
            return para
    for para in doc.paragraphs:
        text = (para.text or "").strip().upper()
        if text.startswith("APPEARANCE") or "APPEARANCE:" in text:
            return para
    return None
def _water_reference_appearance_paragraph(ref: Document) -> Paragraph | None:
    for para in ref.paragraphs:
        if "APPEARANCE" in (para.text or "").upper():
            return para
    return None
def _copy_water_appearance_paragraph_ppr_from_reference(
    target: Paragraph,
    ref: Paragraph,
) -> None:
    """Restore reference bordered list paragraph layout (not table tblInd on w:ind)."""
    target_p_pr = target._element.get_or_add_pPr()
    ref_p_pr = ref._element.pPr
    if ref_p_pr is None:
        return
    for tag in ("w:pStyle", "w:numPr", "w:pBdr", "w:jc", "w:ind"):
        old = target_p_pr.find(qn(tag))
        if old is not None:
            target_p_pr.remove(old)
        ref_el = ref_p_pr.find(qn(tag))
        if ref_el is not None:
            target_p_pr.append(deepcopy(ref_el))
def _sync_water_appearance_paragraph_from_reference(doc: Document) -> None:
    """Keep analyst appearance in the template bordered list paragraph (reference pPr)."""
    app_para = _water_appearance_body_paragraph(doc)
    if app_para is None:
        return
    ref = _water_reference_document()
    if ref is None:
        return
    ref_app = _water_reference_appearance_paragraph(ref)
    if ref_app is None:
        return
    _copy_water_appearance_paragraph_ppr_from_reference(app_para, ref_app)
def _is_water_appearance_value_table(table) -> bool:
    """15 Dec chemical sheet: one row, label in cell 0, handwriting value in cell 1."""
    if len(table.rows) != 1:
        return False
    row = table.rows[0]
    if len(row.cells) < 2 or row.cells[0]._tc is row.cells[1]._tc:
        return False
    return (_cell_text(row.cells[0]) or "").strip().lower() == "appearance"
def _collapse_cell_to_single_paragraph(cell) -> None:
    """Drop extra empty paragraphs so a handwriting box does not print as a blank band."""
    for paragraph in list(cell.paragraphs)[1:]:
        _delete_paragraph(paragraph)
def _fill_appearance_worksheet_block(
    doc: Document,
    header: ProtocolHeader,
    by_key: dict[str, TestResultRow],
) -> None:
    """Show saved appearance text in the observation-section appearance block."""
    text = _appearance_result_text(header, by_key)
    for table in doc.tables:
        if _is_water_appearance_value_table(table):
            value_cell = table.rows[0].cells[1]
            if text and value_cell.paragraphs:
                _set_paragraph_text(value_cell.paragraphs[0], text)
            elif text:
                _set_cell(value_cell, text)
            continue
        if not text or not _is_appearance_only_table(table):
            continue
        row = table.rows[0]
        if (
            len(row.cells) >= 2
            and row.cells[0]._tc is not row.cells[1]._tc
            and "appearance" in (_cell_text(row.cells[0]) or "").lower()
        ):
            _set_cell(row.cells[1], text)
            return
        cell = table.rows[0].cells[0]
        for paragraph in cell.paragraphs:
            _clear_paragraph_numbering(paragraph)
        existing = (_cell_text(cell) or "").strip()
        if existing.upper().startswith("APPEARANCE"):
            label = existing.split(":", 1)[0].strip()
            _set_cell(cell, f"{label}: {text}")
        else:
            _set_cell(cell, f"APPEARANCE: {text}")
        return
    if not text:
        return
    app_para = _water_appearance_body_paragraph(doc)
    if app_para is None:
        return
    existing = (app_para.text or "").strip()
    if existing.upper().startswith("APPEARANCE"):
        label = existing.split(":", 1)[0].strip()
        _set_paragraph_text(app_para, f"{label}: {text}")
    else:
        _set_paragraph_text(app_para, f"APPEARANCE: {text}")
def _remove_blank_band_above_water_appearance(doc: Document) -> None:
    """Drop the empty bordered band printed directly above the Appearance table."""
    for table in doc.tables:
        if not _is_water_appearance_value_table(table):
            continue
        element = table._tbl.getprevious()
        while element is not None and element.tag.endswith("p"):
            if _paragraph_is_page_break_only(element):
                break
            if (Paragraph(element, doc).text or "").strip():
                break
            previous = element.getprevious()
            parent = element.getparent()
            if parent is not None:
                parent.remove(element)
            element = previous
        if element is not None and element.tag.endswith("tbl"):
            previous_table = Table(element, doc)
            visible = "".join(
                (cell.text or "")
                for row in previous_table.rows
                for cell in row.cells
            ).strip()
            if not visible:
                parent = element.getparent()
                if parent is not None:
                    parent.remove(element)
        return
def _promote_appearance_table_to_paragraph(doc: Document) -> None:
    """Replace the 1x1 appearance table with a body paragraph for stable PDF flow."""
    for table in list(doc.tables):
        if not _is_appearance_only_table(table):
            continue
        text = (table.rows[0].cells[0].text or "").strip()
        if not text:
            _delete_table(table)
            return
        new_p = OxmlElement("w:p")
        run = OxmlElement("w:r")
        text_el = OxmlElement("w:t")
        text_el.set(qn("xml:space"), "preserve")
        text_el.text = text
        run.append(text_el)
        new_p.append(run)
        table._tbl.addprevious(new_p)
        _delete_table(table)
        return
def _keep_page1_block_together(doc: Document) -> None:
    """Keep sample table + Result Table + summary on page 1 together."""
    summary = _find_summary_table(doc)
    chain: list[Paragraph] = []
    for table in doc.tables:
        if _is_sample_info_table(table):
            for row in table.rows:
                _set_row_cant_split(row)
            chain.extend(_paragraphs_in_table(table))
            break
    for paragraph in doc.paragraphs:
        if (paragraph.text or "").strip() == "Result Table:":
            chain.append(paragraph)
            break
    if summary is not None:
        for row in summary.rows:
            _set_row_cant_split(row)
        chain.extend(_paragraphs_in_table(summary))
    if chain:
        _chain_keep_with_next(chain)
        _set_paragraph_keep_lines(chain[-1])
def _is_bare_unit_placeholder(text: str) -> bool:
    stripped = (text or "").strip().lower()
    return stripped in BARE_UNIT_PLACEHOLDERS
def _row_has_reading_value(row) -> bool:
    if len(row.cells) < 2:
        return False
    for cell in row.cells[1:]:
        text = (cell.text or "").strip()
        if not text or _is_bare_unit_placeholder(text):
            continue
        return True
    return False
def _clean_bare_unit_placeholders(doc: Document) -> None:
    """Remove lone g/ml/% cells when the row has no saved reading."""
    for table in doc.tables:
        if not _is_worksheet_table(table):
            continue
        for row in table.rows[1:]:
            if _row_has_reading_value(row):
                continue
            for idx, cell in enumerate(row.cells):
                if idx == 0:
                    continue
                if _is_bare_unit_placeholder(cell.text):
                    _set_cell(cell, "")
def _clear_paragraph_numbering(paragraph) -> None:
    """Remove auto-list numbering so manual section numbers do not double up."""
    p_pr = paragraph._element.get_or_add_pPr()
    num_pr = p_pr.find(qn("w:numPr"))
    if num_pr is not None:
        p_pr.remove(num_pr)
    p_style = p_pr.find(qn("w:pStyle"))
    if p_style is not None:
        p_pr.remove(p_style)
def _strip_section_title_number(text: str) -> str:
    first_line = (text or "").split("\n", 1)[0].strip()
    while True:
        stripped = SECTION_TITLE_NUM_RE.sub("", first_line, count=1).strip()
        if stripped == first_line:
            break
        first_line = stripped
    return first_line.lstrip(". ").strip()
def _renumber_worksheet_section_titles(doc: Document, conducted: set[str]) -> None:
    """Number worksheet section titles 1, 2, 3... in document order."""
    del conducted  # order follows surviving blocks after prune
    seen_observation = False
    section_idx = 0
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
            if not _is_observation_section_title_line(first_line):
                continue
            section_idx += 1
            base = _strip_section_title_number(first_line)
            if not base.endswith(":") and not base.endswith("="):
                if any(k in base.lower() for k in ("carbohydrate", "energy", "calories")):
                    base = f"{base} ="
                else:
                    base = f"{base}:"
            lines = text.split("\n")
            new_first = f"{section_idx}. {base}"
            new_text = "\n".join([new_first] + lines[1:]) if len(lines) > 1 else new_first
            _clear_paragraph_numbering(para)
            _set_paragraph_text(para, new_text)
        elif child.tag.endswith("tbl") and seen_observation:
            table = Table(child, doc)
            if not _is_appearance_only_table(table):
                continue
            section_idx += 1
            cell = table.rows[0].cells[0]
            raw = (cell.text or "").strip()
            lines = raw.split("\n")
            title = _strip_section_title_number(lines[0])
            rest = "\n".join(lines[1:]).strip()
            new_text = f"{section_idx}. {title}"
            if rest:
                new_text = f"{new_text}\n{rest}"
            for paragraph in cell.paragraphs:
                _clear_paragraph_numbering(paragraph)
            _set_cell(cell, new_text)
def _paragraph_is_page_break_only(paragraph_el) -> bool:
    """True when a paragraph has no visible text and contains a page break."""
    if paragraph_el is None or not paragraph_el.tag.endswith("p"):
        return False
    texts = paragraph_el.findall(".//" + qn("w:t"))
    if any((t.text or "").strip() for t in texts):
        return False
    return any(br.get(qn("w:type")) == "page" for br in paragraph_el.findall(".//" + qn("w:br")))
def _remove_trailing_empty_paragraphs(doc: Document) -> None:
    """Strip empty or page-break-only paragraphs from the document tail."""
    body = doc.element.body
    for child in reversed(list(body)):
        if not child.tag.endswith("p"):
            break
        para = Paragraph(child, doc)
        empty = not (para.text or "").strip()
        if not empty and not _paragraph_is_page_break_only(child):
            break
        if not empty:
            break
        parent = child.getparent()
        if parent is not None:
            parent.remove(child)
def _keys_for_formulas(
    sample: SampleRecord,
    by_key: dict[str, TestResultRow],
) -> set[str]:
    """Only tests with saved results get worksheet formula/readings fill."""
    formulas = _worksheet_formulas_for(sample)
    keys = {k for k in by_key if k in formulas and k in TEST_CATALOG}
    if _is_food_protocol(sample):
        keys |= {
            k
            for k in by_key
            if k in NUTRITION_PARAGRAPH_FORMULA_TESTS and k in TEST_CATALOG
        }
    return keys
def _conducted_keys(results: list[TestResultRow]) -> set[str]:
    """Tests the analyst actually saved (result and/or worksheet inputs)."""
    from services.protocol_store import result_is_complete_for_protocol, result_is_skipped

    keys: set[str] = set()
    for row in results:
        if result_is_skipped(row):
            continue
        if result_is_complete_for_protocol(row):
            keys.add(row.test_key)
    return keys


def _protocol_included_keys(
    sample: SampleRecord,
    results: list[TestResultRow],
) -> set[str]:
    """Food only: reception-selected tests that the analyst actually saved."""
    conducted = _conducted_keys(results)
    selected = set(sample.selected_test_keys())
    if not selected:
        return conducted
    return conducted & selected


def _filter_results_for_protocol(
    sample: SampleRecord,
    results: list[TestResultRow],
) -> tuple[list[TestResultRow], set[str]]:
    """
    Food: restrict to selected ∩ conducted for protocol fill and prune.

    Water and other categories: pass all saved results through; included = conducted.
    """
    from services.protocols.test_catalog import CATEGORY_FOOD, normalize_category

    from services.protocol_store import result_is_skipped

    active = [row for row in results if not result_is_skipped(row)]
    conducted = _conducted_keys(active)
    if normalize_category(sample.category) == CATEGORY_FOOD:
        from services.protocols.test_catalog import (
            catalog_keys_for_category,
            work_test_keys,
        )

        selected = sample.selected_test_keys()
        if not selected:
            included = conducted
        else:
            # Working tests (moisture, invert, reducing for sucrose) stay on the
            # observation pages. The page-1 summary still uses the request only.
            work = set(
                work_test_keys(selected, catalog_keys_for_category(sample.category))
            )
            included = conducted & work
        filtered = [r for r in active if r.test_key in included]
        return filtered, included
    return list(active), conducted
def _delete_table(table) -> None:
    tbl = table._tbl
    parent = tbl.getparent()
    if parent is not None:
        parent.remove(tbl)
def _summary_rows_for_protocol(
    sample: SampleRecord,
    header: ProtocolHeader,
    results: list[TestResultRow],
    by_key: dict[str, TestResultRow],
) -> list[tuple[str, str, str, str, str]]:
    """Build page-1 summary rows: food included tests only (sr, name, method, result, unit)."""
    from services.protocols.test_catalog import CATEGORY_FOOD, normalize_category

    if normalize_category(sample.category) == CATEGORY_FOOD:
        conducted = _protocol_included_keys(sample, results)
    else:
        conducted = _conducted_keys(results)
    rows: list[tuple[str, str, str, str, str]] = []

    app_text = ""
    if "appearance" in by_key:
        app_text = (by_key["appearance"].result_value or "").strip()
    if not app_text:
        app_text = (header.appearance_text or "").strip()
    if app_text:
        # Method is the wide column; the description wraps if it sits under Result.
        rows.append(("1", "Appearance", app_text, "", ""))

    order = catalog_keys_for_category(sample.category)
    sr = len(rows)
    seen: set[str] = set()
    for key in order:
        if key not in conducted or key == "appearance":
            continue
        if key not in by_key:
            continue
        res = by_key[key]
        if not res:
            continue
        test = TEST_CATALOG.get(key)
        sr += 1
        seen.add(key)
        rows.append(
            (
                str(sr),
                (test.name if test else res.test_name) or key,
                (res.method or (test.method if test else "") or ""),
                res.result_value or "",
                res.unit or "",
            )
        )
    for key in sorted(conducted):
        if key in seen or key == "appearance":
            continue
        res = by_key.get(key)
        if not res:
            continue
        test = TEST_CATALOG.get(key)
        sr += 1
        rows.append(
            (
                str(sr),
                (test.name if test else res.test_name) or key,
                (res.method or (test.method if test else "") or ""),
                res.result_value or "",
                res.unit or "",
            )
        )
    return rows
def _fill_water_summary_in_place(
    table,
    by_key: dict[str, TestResultRow],
) -> None:
    """Fill Result/Unit columns in the fixed 11-row water summary; keep template Method."""
    if not table.rows:
        return
    for row_idx, test_key in WATER_SUMMARY_ROWS.items():
        if row_idx >= len(table.rows):
            continue
        row = table.rows[row_idx]
        if len(row.cells) < 4:
            continue
        res = by_key.get(test_key)
        if not res or not (res.result_value or "").strip():
            continue
        result_text = (res.result_value or "").strip()
        _set_cell(row.cells[3], result_text)
def _rebuild_summary_table(
    table,
    summary_rows: list[tuple[str, str, str, str, str]],
) -> None:
    """Replace fixed template summary with rows for conducted tests only."""
    if not table.rows:
        return
    while len(table.rows) > 1:
        table._tbl.remove(table.rows[-1]._tr)
    if not summary_rows:
        return
    ncol = len(table.rows[0].cells)
    for sr, name, method, result, unit in summary_rows:
        row = table.add_row()
        cells = row.cells
        if ncol >= 5:
            _set_cell(cells[0], sr)
            _set_cell(cells[1], name)
            _set_cell(cells[2], method)
            _set_cell(cells[3], result)
            _set_cell(cells[4], unit)
        elif ncol >= 4:
            _set_cell(cells[0], sr)
            _set_cell(cells[1], name)
            _set_cell(cells[2], method)
            _set_cell(cells[3], result)
def _remove_water_signature_paragraphs_after_table(doc: Document, table: Table) -> None:
    """Remove template Analyzed By blocks below a worksheet being pruned."""
    next_el = table._tbl.getnext()
    while next_el is not None:
        if next_el.tag.endswith("tbl"):
            break
        if next_el.tag.endswith("p"):
            para = Paragraph(next_el, doc)
            if _is_body_signature_paragraph(para.text or ""):
                to_remove = next_el
                next_el = next_el.getnext()
                parent = to_remove.getparent()
                if parent is not None:
                    parent.remove(to_remove)
                continue
        next_el = next_el.getnext()
def _remove_repeat_header_before_table(doc: Document, table: Table) -> None:
    prev = table._tbl.getprevious()
    while prev is not None and prev.tag.endswith("p"):
        para = Paragraph(prev, doc)
        if not (para.text or "").strip() and not _paragraph_is_page_break_only(prev):
            prev = prev.getprevious()
            continue
        if (para.text or "").strip() and not _paragraph_is_page_break_only(prev):
            break
        prev = prev.getprevious()
    if prev is not None and prev.tag.endswith("tbl"):
        prev_table = Table(prev, doc)
        if _is_repeat_protocol_header_table(prev_table):
            _delete_table(prev_table)
def _water_repeat_header_tables_in_order(doc: Document) -> list[Table]:
    """Repeat Protocol No mini-tables in body order (pages 2–5 in reference)."""
    ordered: list[Table] = []
    for child in doc.element.body:
        if not child.tag.endswith("tbl"):
            continue
        table = Table(child, doc)
        if _is_repeat_protocol_header_table(table):
            ordered.append(table)
    return ordered
def _fill_water_repeat_protocol_header_table(
    table: Table,
    sample: SampleRecord,
    header: ProtocolHeader,
) -> None:
    if not table.rows:
        return
    cells = table.rows[0].cells
    if len(cells) >= 8:
        _fill_water_eight_column_identity_table(table, sample, header)
        return
    if len(cells) >= 7:
        issued_to = _protocol_issued_to(sample, header)
        _set_cell(cells[1], header.protocol_no or "")
        if len(cells) > 4:
            _set_cell(cells[4], issued_to or "")
        if len(cells) > 6:
            _set_cell(cells[6], _protocol_issued_by_display(header.issued_by))
        return
    if len(cells) >= 6:
        _set_cell(cells[0], "Protocol No")
        _set_cell(cells[1], header.protocol_no or "")
        _set_cell(cells[2], "Sample issued to")
        _set_cell(cells[3], _protocol_chemical_analyst(sample, header))
        _set_cell(cells[4], "Sample issued by")
        _set_cell(cells[5], _protocol_issued_by_display(header.issued_by))
def _fill_water_repeat_protocol_headers(
    doc: Document,
    sample: SampleRecord,
    header: ProtocolHeader,
) -> None:
    ref = _water_reference_document()
    repeat_iter = iter(WATER_REF_REPEAT_HEADER_INDICES)
    for table in _water_repeat_header_tables_in_order(doc):
        _fill_water_repeat_protocol_header_table(table, sample, header)
        if ref is None:
            continue
        ref_idx = next(repeat_iter, None)
        if ref_idx is None or ref_idx >= len(ref.tables):
            continue
        ref_table = ref.tables[ref_idx]
        if len(table.columns) == len(ref_table.columns):
            _sync_water_table_from_reference(table, ref_table)
def _apply_water_reference_pagination(doc: Document) -> None:
    """Page 2 starts at the first repeat identity header (reference layout)."""
    repeats = _water_repeat_header_tables_in_order(doc)
    if not repeats:
        return
    first = repeats[0]._tbl
    prev = first.getprevious()
    if prev is not None and _paragraph_has_page_break(prev):
        return
    _insert_page_break_before(first)
def _chain_signature_blocks_keep_together(doc: Document) -> None:
    """Chain each 3-line Analyzed / Checked signature block."""
    paras = list(doc.paragraphs)
    idx = 0
    while idx < len(paras):
        text = (paras[idx].text or "").strip()
        if not _paragraph_starts_analyzed_by(text):
            idx += 1
            continue
        block = paras[idx : idx + 3]
        if len(block) >= 2:
            _chain_keep_with_next(block)
            for para in block:
                _set_paragraph_keep_lines(para)
        idx += 3
def _apply_water_section_page_groups(doc: Document) -> None:
    """cantSplit within page sections; narrow keepWithNext (not whole repeat blocks)."""
    repeats = _water_repeat_header_tables_in_order(doc)
    micro_block = _water_micro_block_tables(doc)
    micro_start = micro_block[0]._tbl if micro_block else None

    for idx, repeat_table in enumerate(repeats):
        stop = repeats[idx + 1]._tbl if idx + 1 < len(repeats) else micro_start
        el = repeat_table._tbl
        while el is not None and el is not stop:
            if el.tag.endswith("tbl"):
                table = Table(el, doc)
                if not _is_repeat_protocol_header_table(table):
                    for row in table.rows:
                        _set_row_cant_split(row)
            el = el.getnext()

    _chain_signature_blocks_keep_together(doc)
def _replace_table_cell_body_from_reference(target_cell, ref_cell) -> None:
    """Copy paragraph/run XML from reference cell, keeping target tcPr."""
    target_tc = target_cell._tc
    ref_tc = ref_cell._tc
    for child in list(target_tc):
        if child.tag.endswith("tcPr"):
            continue
        target_tc.remove(child)
    for child in ref_tc:
        if child.tag.endswith("tcPr"):
            continue
        target_tc.append(deepcopy(child))
def _copy_water_tds_formula_description_from_reference(
    table: Table,
    ref_table: Table,
) -> None:
    """Restore TDS rows 4–5 description cells from the water template (tabs / fraction bar)."""
    for ri in WATER_TDS_FORMULA_ROW_INDICES:
        if ri >= len(table.rows) or ri >= len(ref_table.rows):
            continue
        gen_row = table.rows[ri]
        ref_row = ref_table.rows[ri]
        if gen_row.cells and ref_row.cells:
            _replace_table_cell_body_from_reference(gen_row.cells[0], ref_row.cells[0])
def _set_paragraph_ooxml_jc(paragraph: Paragraph, val: str = "center") -> None:
    p_pr = paragraph._element.get_or_add_pPr()
    jc = p_pr.find(qn("w:jc"))
    if jc is None:
        jc = OxmlElement("w:jc")
        p_pr.append(jc)
    jc.set(qn("w:val"), val)
def _clear_paragraph_ooxml_indent(paragraph: Paragraph) -> None:
    p_pr = paragraph._element.pPr
    if p_pr is None:
        return
    ind = p_pr.find(qn("w:ind"))
    if ind is not None:
        p_pr.remove(ind)
def _replace_paragraph_ppr_from_reference(
    target_para: Paragraph,
    ref_para: Paragraph,
) -> None:
    ref_p_pr = ref_para._element.pPr
    if ref_p_pr is None:
        return
    target_el = target_para._element
    old = target_el.pPr
    if old is not None:
        target_el.remove(old)
    target_el.insert(0, deepcopy(ref_p_pr))
def _align_water_tds_fraction_denominator(
    cell,
    ref_cell,
) -> None:
    """Keep reference tab leaders on the bar line; center denominator W under the bar."""
    ref_paras = ref_cell.paragraphs if ref_cell is not None else []
    if len(cell.paragraphs) >= 2 and len(ref_paras) >= 2:
        _replace_paragraph_ppr_from_reference(cell.paragraphs[0], ref_paras[0])
        _replace_paragraph_ppr_from_reference(cell.paragraphs[1], ref_paras[1])
    if cell.paragraphs:
        bar = cell.paragraphs[0]
        _set_paragraph_ooxml_jc(bar, "center")
        _clear_paragraph_ooxml_indent(bar)
        bar.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if len(cell.paragraphs) >= 2:
        denom = cell.paragraphs[1]
        _set_paragraph_text(denom, "W")
        _set_paragraph_ooxml_jc(denom, "center")
        _clear_paragraph_ooxml_indent(denom)
        denom.alignment = WD_ALIGN_PARAGRAPH.CENTER
def _apply_water_tds_fraction_description_content(
    table: Table,
    ref_table: Table | None = None,
) -> None:
    """Centered numerator and denominator text for the TDS symbolic fraction."""
    from services.docx_layout import set_cell_paragraph_alignment

    if len(table.rows) <= max(WATER_TDS_FORMULA_ROW_INDICES):
        return
    row4 = table.rows[WATER_TDS_FORMULA_ROW_INDICES[0]]
    if row4.cells:
        cell = row4.cells[0]
        numerator = "(W2 - W1) × 1000 × 1000"
        if len(cell.paragraphs) >= 2:
            para = cell.paragraphs[1]
            _set_paragraph_text(para, numerator)
            para.alignment = WD_ALIGN_PARAGRAPH.CENTER
            _set_paragraph_ooxml_jc(para, "center")
        elif cell.paragraphs:
            para = cell.paragraphs[0]
            _set_paragraph_text(para, numerator)
            para.alignment = WD_ALIGN_PARAGRAPH.CENTER
            _set_paragraph_ooxml_jc(para, "center")
        set_cell_paragraph_alignment(cell, WD_ALIGN_PARAGRAPH.CENTER)
    row5 = table.rows[WATER_TDS_FORMULA_ROW_INDICES[1]]
    if row5.cells:
        cell = row5.cells[0]
        ref_cell = None
        if ref_table is not None and len(ref_table.rows) > WATER_TDS_FORMULA_ROW_INDICES[1]:
            ref_row = ref_table.rows[WATER_TDS_FORMULA_ROW_INDICES[1]]
            if ref_row.cells:
                ref_cell = ref_row.cells[0]
        _align_water_tds_fraction_denominator(cell, ref_cell)
def _set_cell_vertical_alignment(cell, val: str = "center") -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    v_align = tc_pr.find(qn("w:vAlign"))
    if v_align is None:
        v_align = OxmlElement("w:vAlign")
        tc_pr.append(v_align)
    v_align.set(qn("w:val"), val)


def _oxml_text_paragraph(text: str, *, center: bool) -> OxmlElement:
    paragraph = OxmlElement("w:p")
    p_pr = OxmlElement("w:pPr")
    spacing = OxmlElement("w:spacing")
    spacing.set(qn("w:before"), "0")
    spacing.set(qn("w:after"), "0")
    spacing.set(qn("w:line"), "240")
    spacing.set(qn("w:lineRule"), "auto")
    p_pr.append(spacing)
    if center:
        jc = OxmlElement("w:jc")
        jc.set(qn("w:val"), "center")
        p_pr.append(jc)
    paragraph.append(p_pr)
    run = OxmlElement("w:r")
    text_el = OxmlElement("w:t")
    text_el.set(qn("xml:space"), "preserve")
    text_el.text = text
    run.append(text_el)
    paragraph.append(run)
    return paragraph


def _nil_tc_borders(*, bottom: bool = False) -> OxmlElement:
    borders = OxmlElement("w:tcBorders")
    for edge in ("top", "left", "bottom", "right"):
        mark = OxmlElement(f"w:{edge}")
        if edge == "bottom" and bottom:
            mark.set(qn("w:val"), "single")
            mark.set(qn("w:sz"), "6")
            mark.set(qn("w:space"), "0")
            mark.set(qn("w:color"), "000000")
        else:
            mark.set(qn("w:val"), "nil")
        borders.append(mark)
    return borders


def _fraction_table_cell(
    text: str,
    width: int,
    *,
    vmerge: str | None = None,
    bottom_border: bool = False,
    vcenter: bool = False,
) -> OxmlElement:
    cell = OxmlElement("w:tc")
    tc_pr = OxmlElement("w:tcPr")
    tc_w = OxmlElement("w:tcW")
    tc_w.set(qn("w:w"), str(width))
    tc_w.set(qn("w:type"), "dxa")
    tc_pr.append(tc_w)
    if vmerge:
        merge = OxmlElement("w:vMerge")
        if vmerge == "restart":
            merge.set(qn("w:val"), "restart")
        tc_pr.append(merge)
    if vcenter:
        align = OxmlElement("w:vAlign")
        align.set(qn("w:val"), "center")
        tc_pr.append(align)
    tc_pr.append(_nil_tc_borders(bottom=bottom_border))
    cell.append(tc_pr)
    cell.append(_oxml_text_paragraph(text, center=True))
    return cell


def _water_tds_fraction_table() -> OxmlElement:
    """TDS = beside a numerator-width bar, with W centered under that bar."""
    label_w = 900
    num_w = 2800
    table = OxmlElement("w:tbl")
    tbl_pr = OxmlElement("w:tblPr")
    tbl_w = OxmlElement("w:tblW")
    tbl_w.set(qn("w:w"), str(label_w + num_w))
    tbl_w.set(qn("w:type"), "dxa")
    tbl_pr.append(tbl_w)
    jc = OxmlElement("w:jc")
    jc.set(qn("w:val"), "center")
    tbl_pr.append(jc)
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        mark = OxmlElement(f"w:{edge}")
        mark.set(qn("w:val"), "nil")
        borders.append(mark)
    tbl_pr.append(borders)
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tbl_pr.append(layout)
    table.append(tbl_pr)
    grid = OxmlElement("w:tblGrid")
    for width in (label_w, num_w):
        col = OxmlElement("w:gridCol")
        col.set(qn("w:w"), str(width))
        grid.append(col)
    table.append(grid)

    top = OxmlElement("w:tr")
    top.append(
        _fraction_table_cell("TDS =", label_w, vmerge="restart", vcenter=True)
    )
    top.append(
        _fraction_table_cell(
            "(W2−W1) x1000x1000",
            num_w,
            bottom_border=True,
        )
    )
    table.append(top)
    bottom = OxmlElement("w:tr")
    bottom.append(_fraction_table_cell("", label_w, vmerge="continue"))
    bottom.append(_fraction_table_cell("W", num_w))
    table.append(bottom)
    return table


def _collapse_water_tds_spacer_row(table: Table) -> None:
    """Keep the reference spacer row, without a blank band above the fraction."""
    if len(table.rows) <= WATER_TDS_FORMULA_ROW_INDICES[0]:
        return
    row = table.rows[WATER_TDS_FORMULA_ROW_INDICES[0]]
    tr_pr = row._tr.find(qn("w:trPr"))
    if tr_pr is None:
        tr_pr = OxmlElement("w:trPr")
        row._tr.insert(0, tr_pr)
    height = tr_pr.find(qn("w:trHeight"))
    if height is None:
        height = OxmlElement("w:trHeight")
        tr_pr.append(height)
    height.set(qn("w:val"), "40")
    height.set(qn("w:hRule"), "exact")
    desc_col = _water_formula_description_col(row)
    if desc_col >= len(row.cells):
        return
    for paragraph in row.cells[desc_col].paragraphs:
        p_pr = paragraph._element.get_or_add_pPr()
        spacing = p_pr.find(qn("w:spacing"))
        if spacing is None:
            spacing = OxmlElement("w:spacing")
            p_pr.append(spacing)
        spacing.set(qn("w:before"), "0")
        spacing.set(qn("w:after"), "0")
        spacing.set(qn("w:line"), "40")
        spacing.set(qn("w:lineRule"), "exact")


def _write_water_tds_plain_fraction(table: Table) -> None:
    """Compact TDS fraction: label beside a short bar, denominator under the bar."""
    if len(table.rows) <= WATER_TDS_FORMULA_ROW_INDICES[1]:
        return
    row = table.rows[WATER_TDS_FORMULA_ROW_INDICES[1]]
    desc_col = _water_formula_description_col(row)
    if desc_col >= len(row.cells):
        return
    cell = row.cells[desc_col]
    tc = cell._tc
    for child in list(tc):
        if child.tag.endswith("tcPr"):
            continue
        tc.remove(child)
    _set_cell_vertical_alignment(cell, "center")
    # A table inside a paragraph is invalid OOXML; Word refuses to open the file.
    tc.append(_water_tds_fraction_table())
    tc.append(OxmlElement("w:p"))
    _collapse_water_tds_spacer_row(table)


def _restore_water_tds_formula_description_layout(
    table: Table,
    ref_table: Table,
    *,
    reading_text: str = "",
) -> None:
    """Keep the reference formula cell, then draw a stable fraction and the result."""
    _copy_water_tds_formula_description_from_reference(table, ref_table)
    _write_water_tds_plain_fraction(table)
    if reading_text and len(table.rows) > WATER_TDS_FORMULA_ROW_INDICES[1]:
        row = table.rows[WATER_TDS_FORMULA_ROW_INDICES[1]]
        if len(row.cells) > 2:
            reading_cell = row.cells[2]
            _reset_water_readings_cell_paragraph_layout(reading_cell)
            _set_cell_no_wrap(reading_cell)
            _set_cell(reading_cell, reading_text)
            _set_cell_vertical_alignment(reading_cell, "center")
            from services.docx_layout import set_cell_paragraph_alignment

            set_cell_paragraph_alignment(reading_cell, WD_ALIGN_PARAGRAPH.CENTER)
def _copy_water_formula_description_cells_from_reference(
    table: Table,
    ref_table: Table,
    row_indices: tuple[int, ...],
) -> None:
    """Restore formula description cells on 3-column water worksheets."""
    for ri in row_indices:
        if ri >= len(table.rows) or ri >= len(ref_table.rows):
            continue
        gen_row = table.rows[ri]
        ref_row = ref_table.rows[ri]
        desc_col = _water_formula_description_col(gen_row)
        if desc_col < len(gen_row.cells) and desc_col < len(ref_row.cells):
            _replace_table_cell_body_from_reference(
                gen_row.cells[desc_col], ref_row.cells[desc_col]
            )


def _align_water_fraction_denominator_cell(
    cell,
    *,
    denominator_text: str,
    bar_paragraph_index: int = 0,
    denominator_paragraph_index: int,
) -> None:
    """Center fraction bar and denominator (V3, ml of sample) under the bar."""
    if cell.paragraphs and bar_paragraph_index < len(cell.paragraphs):
        bar = cell.paragraphs[bar_paragraph_index]
        _set_paragraph_ooxml_jc(bar, "center")
        _clear_paragraph_ooxml_indent(bar)
        bar.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if denominator_paragraph_index < len(cell.paragraphs):
        denom = cell.paragraphs[denominator_paragraph_index]
        _set_paragraph_text(denom, denominator_text)
        _set_paragraph_ooxml_jc(denom, "center")
        _clear_paragraph_ooxml_indent(denom)
        denom.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _set_cell_no_wrap(cell)


def _restore_water_chlorides_hardness_formula_descriptions(
    table: Table,
    ref_table: Table,
    *,
    denominator_text: str,
    denominator_paragraph_index: int,
    formula_rows: tuple[int, ...] = (4, 5),
) -> None:
    _copy_water_formula_description_cells_from_reference(table, ref_table, formula_rows)
    last = formula_rows[-1]
    if len(table.rows) <= last:
        return
    row = table.rows[last]
    desc_col = _water_formula_description_col(row)
    if desc_col >= len(row.cells):
        return
    _align_water_fraction_denominator_cell(
        row.cells[desc_col],
        denominator_text=denominator_text,
        denominator_paragraph_index=denominator_paragraph_index,
    )


def _restore_water_formula_description_layouts_in_doc(
    doc: Document,
    by_key: dict[str, TestResultRow],
) -> None:
    """TDS, chlorides, and reference fraction rows after table width sync."""
    _restore_water_tds_descriptions_in_doc(doc, by_key)
    ref = _water_reference_document()
    if ref is None:
        return
    if (
        "chlorides" in by_key
        and WATER_REF_TABLE_CHLORIDES < len(doc.tables)
        and WATER_REF_TABLE_CHLORIDES < len(ref.tables)
    ):
        _restore_water_chlorides_hardness_formula_descriptions(
            doc.tables[WATER_REF_TABLE_CHLORIDES],
            ref.tables[WATER_REF_TABLE_CHLORIDES],
            denominator_text="V",
            denominator_paragraph_index=1,
            formula_rows=WATER_CHLORIDE_FORMULA_ROW_INDICES,
        )
    for key, table_idx, row_indices, _denom_idx in WATER_REFERENCE_FRACTION_ROWS:
        if key not in by_key:
            continue
        if table_idx >= len(doc.tables) or table_idx >= len(ref.tables):
            continue
        _copy_water_formula_description_cells_from_reference(
            doc.tables[table_idx],
            ref.tables[table_idx],
            row_indices,
        )


def _restore_water_tds_descriptions_in_doc(
    doc: Document,
    by_key: dict[str, TestResultRow],
) -> None:
    if "tds" not in by_key:
        return
    ref = _water_reference_document()
    if ref is None or WATER_REF_TABLE_TDS >= len(ref.tables):
        return
    if WATER_REF_TABLE_TDS >= len(doc.tables):
        return
    table = doc.tables[WATER_REF_TABLE_TDS]
    ref_table = ref.tables[WATER_REF_TABLE_TDS]
    reading_text = ""
    if len(table.rows) > WATER_TDS_FORMULA_ROW_INDICES[1]:
        row = table.rows[WATER_TDS_FORMULA_ROW_INDICES[1]]
        if len(row.cells) > 2:
            reading_text = _cell_text(row.cells[2]).strip()
    _restore_water_tds_formula_description_layout(
        table,
        ref_table,
        reading_text=reading_text,
    )


def _water_saved_number(inputs: dict, key: str) -> str:
    """Format one saved water input. Empty when that input was not entered."""
    bucket = primary_inputs(inputs or {})
    raw = bucket.get(key)
    if raw is None or not str(raw).strip():
        raw = recalc_inputs(inputs or {}).get(key)
    if raw is None or not str(raw).strip():
        return ""
    return _fmt_num(raw)


def _rewrite_paragraph_tokens(paragraph, pairs: list[tuple[str, str]]) -> None:
    """Substitute symbols in one paragraph and keep its bar, spacing, and indent."""
    nodes = list(paragraph._element.iter(qn("w:t")))
    if not nodes:
        return
    text = "".join(node.text or "" for node in nodes)
    updated = text
    for old, new in pairs:
        if old and new:
            updated = updated.replace(old, new)
    if updated == text:
        return
    nodes[0].text = updated
    if updated[:1] == " " or updated[-1:] == " ":
        nodes[0].set(qn("xml:space"), "preserve")
    for node in nodes[1:]:
        node.text = ""


def _replace_math_token(cell, old: str, new: str) -> None:
    if not old or not new:
        return
    for node in cell._tc.iter(qn("m:t")):
        raw = node.text or ""
        if raw.strip() != old:
            continue
        leading = raw[: len(raw) - len(raw.lstrip(" "))]
        trailing = raw[len(raw.rstrip(" ")) :]
        node.text = f"{leading}{new}{trailing}"
        if node.text[:1] == " " or node.text[-1:] == " ":
            node.set(qn("xml:space"), "preserve")


def _replace_lone_symbol(cell, symbol: str, value: str) -> None:
    """Replace a denominator that is only that symbol, not letters inside a word."""
    if not symbol or not value:
        return
    for paragraph in cell.paragraphs:
        nodes = list(paragraph._element.iter(qn("w:t")))
        if not nodes:
            continue
        text = "".join(node.text or "" for node in nodes)
        if text.strip() != symbol:
            continue
        updated = text.replace(symbol, value, 1)
        nodes[0].text = updated
        if updated[:1] == " " or updated[-1:] == " ":
            nodes[0].set(qn("xml:space"), "preserve")
        for node in nodes[1:]:
            node.text = ""


def _substitute_formula_cell(cell, pairs: list[tuple[str, str]]) -> None:
    for paragraph in cell.paragraphs:
        _rewrite_paragraph_tokens(paragraph, pairs)


def _formula_description_cell(row):
    if len(row.cells) > 1 and row.cells[0]._tc is not row.cells[1]._tc:
        return row.cells[1]
    return row.cells[0]


def _fill_water_formula_symbols(doc: Document, by_key: dict[str, TestResultRow]) -> None:
    """Write saved numbers into the reference formula symbols. Leave the bars and the answer cell."""
    def _row(table_index: int, row_index: int):
        if table_index >= len(doc.tables):
            return None
        table = doc.tables[table_index]
        if row_index >= len(table.rows):
            return None
        return table.rows[row_index]

    tds = by_key.get("tds")
    if tds is not None:
        row = _row(WATER_REF_TABLE_TDS, WATER_TDS_FORMULA_ROW_INDICES[1])
        if row is not None:
            inputs = tds.inputs or {}
            cell = _formula_description_cell(row)
            w2 = _water_saved_number(inputs, "w2")
            w1 = _water_saved_number(inputs, "w1")
            if w2 and w1:
                _replace_math_token(cell, "W2-W1", f"{w2}-{w1}")
            _replace_math_token(cell, "W", _water_saved_number(inputs, "w"))

    chlorides = by_key.get("chlorides")
    if chlorides is not None:
        inputs = chlorides.inputs or {}
        v1 = _water_saved_number(inputs, "v1")
        v2 = _water_saved_number(inputs, "v2")
        n_value = _water_saved_number(inputs, "n")
        volume = _water_saved_number(inputs, "v3")
        for row_index in WATER_CHLORIDE_FORMULA_ROW_INDICES:
            row = _row(WATER_REF_TABLE_CHLORIDES, row_index)
            if row is None:
                continue
            cell = _formula_description_cell(row)
            if v1 and v2:
                _substitute_formula_cell(cell, [("(V1-V2)", f"({v1}-{v2})")])
            if n_value:
                _substitute_formula_cell(cell, [(" X N X ", f" X {n_value} X ")])
            _replace_lone_symbol(cell, "V", volume)

    def _ab_formula(test_key: str, table_index: int, row_indices: tuple[int, ...], factor_key: str) -> None:
        res = by_key.get(test_key)
        if res is None:
            return
        inputs = res.inputs or {}
        a_value = _water_saved_number(inputs, "a")
        factor = _water_saved_number(inputs, factor_key)
        volume = _water_saved_number(inputs, "volume")
        pairs: list[tuple[str, str]] = []
        if a_value and factor:
            pairs.append(("A X B", f"{a_value} X {factor}"))
        if volume:
            pairs.append(("ml of sample", volume))
        if not pairs:
            return
        for row_index in row_indices:
            row = _row(table_index, row_index)
            if row is None:
                continue
            _substitute_formula_cell(_formula_description_cell(row), pairs)

    _ab_formula("total_hardness", WATER_REF_TABLE_HARDNESS, (4, 5), "b")
    _ab_formula("calcium_ca", WATER_REF_TABLE_CALCIUM, (4, 5), "b")

    calcium_caco3 = by_key.get("calcium_caco3")
    if calcium_caco3 is not None:
        inputs = calcium_caco3.inputs or {}
        reading = _water_saved_number(inputs, "a")
        factor = _water_saved_number(inputs, "c")
        volume = _water_saved_number(inputs, "volume")
        for row_index in (6, 7):
            row = _row(WATER_REF_TABLE_CALCIUM, row_index)
            if row is None:
                continue
            pairs = []
            if reading:
                pairs.append(("(B.R)", f"({reading})"))
            if factor:
                pairs.append(("C×1000", f"{factor}×1000"))
            if volume:
                pairs.append(("ml of sample", volume))
            if pairs:
                _substitute_formula_cell(_formula_description_cell(row), pairs)

    alkalinity = by_key.get("total_alkalinity")
    if alkalinity is not None:
        inputs = alkalinity.inputs or {}
        a_value = _water_saved_number(inputs, "a")
        n_value = _water_saved_number(inputs, "n")
        volume = _water_saved_number(inputs, "v")
        for row_index in (4, 5):
            row = _row(WATER_REF_TABLE_ALKALINITY, row_index)
            if row is None:
                continue
            cell = _formula_description_cell(row)
            if a_value and n_value:
                _substitute_formula_cell(cell, [("A X N", f"{a_value} X {n_value}")])
            _replace_lone_symbol(cell, "V", volume)

    magnesium = by_key.get("magnesium")
    if magnesium is not None:
        inputs = magnesium.inputs or {}
        hardness = _water_saved_number(inputs, "total_hardness")
        calcium = _water_saved_number(inputs, "calcium_caco3")
        if not hardness:
            prior = by_key.get("total_hardness")
            hardness = (prior.result_value or "").strip() if prior is not None else ""
        if not calcium:
            prior = by_key.get("calcium_caco3")
            calcium = (prior.result_value or "").strip() if prior is not None else ""
        row = _row(WATER_REF_TABLE_MAGNESIUM, 1)
        if row is not None and hardness and calcium:
            for paragraph in _formula_description_cell(row).paragraphs:
                nodes = list(paragraph._element.iter(qn("w:t")))
                if not nodes:
                    continue
                text = "".join(node.text or "" for node in nodes)
                updated = re.sub(
                    r"\(Total Hardness as CaCO3\s*[–\-−]\s*Calcium hardness as CaCO3\)",
                    f"({hardness} – {calcium})",
                    text,
                )
                if updated == text:
                    continue
                nodes[0].text = updated
                if updated[:1] == " " or updated[-1:] == " ":
                    nodes[0].set(qn("xml:space"), "preserve")
                for node in nodes[1:]:
                    node.text = ""
def _replace_table_row_from_reference(
    table: Table,
    row_idx: int,
    ref_table: Table,
    ref_row_idx: int,
) -> None:
    if row_idx >= len(table.rows) or ref_row_idx >= len(ref_table.rows):
        return
    new_tr = deepcopy(ref_table.rows[ref_row_idx]._tr)
    old_tr = table.rows[row_idx]._tr
    parent = old_tr.getparent()
    if parent is None:
        return
    parent.replace(old_tr, new_tr)
def _water_row_sr_description_merged(row) -> bool:
    return len(row.cells) >= 2 and row.cells[0]._tc is row.cells[1]._tc
def _water_formula_description_col(row) -> int:
    return 0 if _water_row_sr_description_merged(row) else 1


# key, reference table, description rows to copy, denominator paragraph index
WATER_REFERENCE_FRACTION_ROWS = (
    ("total_alkalinity", WATER_REF_TABLE_ALKALINITY, (4, 5), 1),
    ("total_hardness", WATER_REF_TABLE_HARDNESS, (4, 5), 2),
    ("calcium_ca", WATER_REF_TABLE_CALCIUM, (4, 5), 1),
    ("calcium_caco3", WATER_REF_TABLE_CALCIUM, (6, 7), 1),
)
def _signature_right_column_start(text: str) -> int:
    """Index where the template right column (Checked By / TM / Dated) begins."""
    lower = (text or "").lower()
    for marker in ("checked by", "technical manager"):
        pos = lower.rfind(marker)
        if pos >= 0 and pos > len(lower) // 5:
            return pos
    first = lower.find("dated signature")
    if first >= 0:
        second = lower.find("dated signature", first + len("dated signature"))
        if second >= 0:
            return second
    for marker in ("checked by", "technical manager", "dated signature"):
        pos = lower.rfind(marker)
        if pos >= 0:
            return pos
    return -1
def _replace_signature_left_preserve_right(
    para: Paragraph,
    new_left: str,
    *,
    ref_line: str | None = None,
) -> None:
    """Keep template Checked By column alignment on the same line."""
    layout_ref = ref_line if ref_line is not None else (para.text or "")
    pos = _signature_right_column_start(layout_ref)
    if pos >= 0:
        right = layout_ref[pos:].strip()
        _apply_checked_by_signature_line(para, new_left, right)
        return
    _set_paragraph_text(para, new_left)
