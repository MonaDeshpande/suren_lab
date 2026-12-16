"""Protocol DOCX part 2 (defs only; loaded into shared namespace)."""

def _format_worksheet_formula_description(symbolic: str) -> str:
    """Break long dry-basis formulas so (100 − Moisture) stays on one line."""
    text = (symbolic or "").strip()
    if not text:
        return text
    text = _format_worksheet_reading_line(text)
    if " = " in text and "moisture" in text.lower():
        label, rhs = text.split(" = ", 1)
        return f"{label} =\n{rhs.strip()}"
    return text
def _format_worksheet_reading_line(text: str) -> str:
    """Keep (100 − Moisture) on one line in worksheet Readings cells."""
    if not text:
        return text
    nb_moisture = "(100\u00a0−\u00a0Moisture)"
    out = text.replace("(100 − Moisture)", nb_moisture)
    out = out.replace("(100 - Moisture)", nb_moisture)
    out = re.sub(
        r"\(100\s*-\s*([Mm]oisture)\)",
        lambda m: f"(100\u00a0−\u00a0{m.group(1)})",
        out,
    )
    return out
def _fmt_num(value: Any, places: int = 4) -> str:
    """Format a numeric input/result for the worksheet."""
    return format_input_number(value, max_places=places)
def _input_num(inputs: dict[str, Any], key: str) -> Optional[float]:
    raw = inputs.get(key)
    if raw is None or str(raw).strip() == "":
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None
def _moisture_from(inputs: dict[str, Any], ctx: dict[str, float]) -> Optional[float]:
    if str(inputs.get("moisture_pct") or "").strip():
        val = _input_num(inputs, "moisture_pct")
        if val is not None:
            return val
    if ctx.get("moisture") is not None:
        try:
            return float(ctx["moisture"])
        except (TypeError, ValueError):
            pass
    if ctx.get("moisture") is not None:
        try:
            return float(ctx["moisture"])
        except (TypeError, ValueError):
            pass
    return None
def _result_context(by_key: dict[str, TestResultRow]) -> dict[str, float]:
    ctx: dict[str, float] = {}
    for key, row in by_key.items():
        if row.result_numeric is not None:
            ctx[key] = float(row.result_numeric)
    return ctx
def _answer_text(res: TestResultRow) -> str:
    value = (res.result_value or "").strip()
    if not value:
        return ""
    unit = (res.unit or "").strip()
    if unit and not value.endswith(unit):
        return f"{value} {unit}"
    return value
def _answer_from_value(value: str, unit: str) -> str:
    val = (value or "").strip()
    if not val:
        return ""
    u = (unit or "").strip()
    if u and not val.endswith(u):
        return f"{val} {u}"
    return val
def _protocol_chemical_analyst(sample: SampleRecord, header: ProtocolHeader) -> str:
    """Reception-assigned chemical analyst for water chemical sections."""
    name = (sample.assigned_analyst_name or "").strip()
    if name:
        return strip_analyst_label_suffix(name)
    return strip_analyst_label_suffix(header.issued_to or "")
def _protocol_micro_analyst(sample: SampleRecord, header: ProtocolHeader) -> str:
    """Reception-assigned micro analyst for water micro / standalone micro protocols."""
    name = (sample.assigned_micro_analyst_name or "").strip()
    if name:
        return strip_analyst_label_suffix(name)
    return strip_analyst_label_suffix(header.issued_to or "")
def _protocol_signature_date_today() -> str:
    return _fmt_date(date.today())
def _protocol_issued_to(sample: SampleRecord, header: ProtocolHeader) -> str:
    """Sample Issued to: chemical analyst (legacy alias)."""
    return _protocol_chemical_analyst(sample, header)
def _protocol_issued_by_display(issued_by: str | None) -> str:
    """Issuer name for printed protocol; omit audit fallback 'system'."""
    name = (issued_by or "").strip()
    if name.lower() == "system":
        return ""
    return name
def _fill_water_issued_by_cell(cell, issuer: str | None) -> None:
    """Preserve template label in merged 'Sample Issued by' cell; append issuer below."""
    existing = _cell_text(cell)
    base = existing.strip() if existing.strip() else "Sample Issued by"
    if "sample issued" not in base.lower():
        base = "Sample Issued by"
    name = _protocol_issued_by_display(issuer)
    if name:
        _set_cell(cell, f"{base.rstrip()}\n{name}")
    else:
        _set_cell(cell, base.rstrip())
def _merge_adjacent_row_cells(row, left_idx: int, right_idx: int) -> None:
    """Horizontally merge two cells in a row (left absorbs right)."""
    cells = row.cells
    if left_idx >= len(cells) or right_idx >= len(cells) or right_idx <= left_idx:
        return
    if cells[left_idx]._tc is cells[right_idx]._tc:
        return
    cells[left_idx].merge(cells[right_idx])
def _fill_water_eight_column_identity_table(
    meta,
    sample: SampleRecord,
    header: ProtocolHeader,
    *,
    issued_to: str | None = None,
) -> None:
    """Fill page-1 identity values into reference/Water protocol 2025.docx cells (no merges)."""
    r0, r2, r3 = meta.rows[0], meta.rows[2], meta.rows[3]
    issued_name = issued_to if issued_to is not None else _protocol_chemical_analyst(
        sample, header
    )

    _set_cell(r0.cells[1], header.protocol_no or "")
    _set_cell(r0.cells[4], issued_name)
    _set_cell(r0.cells[7], _protocol_issued_by_display(header.issued_by))

    _set_cell(r2.cells[2], sample.sample_name or "")
    _set_cell(r2.cells[6], _fmt_date(header.sample_received_on))
    _set_cell(
        r3.cells[2],
        sample.lab_code or sample.sample_code or "",
    )
    _set_cell(r3.cells[6], _analysis_date_display(header))
def _water_sample_includes_micro(sample: SampleRecord) -> bool:
    from services.protocols.test_catalog import WATER_MICRO_TEST_KEYS

    selected = set(sample.selected_test_keys())
    return bool(selected & set(WATER_MICRO_TEST_KEYS))
def _wrap_water_formula_operators(text: str) -> str:
    """Break long water chemical formulas vertically inside the Description column."""
    line = (text or "").strip()
    if not line:
        return line
    parts = re.split(r"(\s*[×/=]\s*)", line)
    if len(parts) <= 1:
        return line
    out: list[str] = []
    for part in parts:
        chunk = part.strip()
        if not chunk:
            continue
        if chunk in ("×", "/", "="):
            if out:
                out[-1] = f"{out[-1]} {chunk}"
            else:
                out.append(chunk)
        elif out and out[-1].endswith(("×", "/", "=")):
            out[-1] = f"{out[-1]} {chunk}"
        else:
            out.append(chunk)
    return "\n".join(out)
def _fill_water_compact_identity_table(
    table: Table,
    sample: SampleRecord,
    header: ProtocolHeader,
) -> None:
    """Fill page-1 sample values. The 15 Dec sheet is 2×6: values sit in columns 1 and 4."""
    if len(table.rows) < 2 or len(table.rows[0].cells) < 4:
        return
    r0, r1 = table.rows[0], table.rows[1]
    if len(r0.cells) >= 6 and len(r1.cells) >= 6:
        _set_cell(r0.cells[1], sample.sample_name or "")
        _set_cell(r0.cells[4], _fmt_date(header.sample_received_on))
        _set_cell(r1.cells[1], sample.lab_code or sample.sample_code or "")
        _set_cell(r1.cells[4], _analysis_date_display(header))
        return
    _set_cell(r0.cells[0], "Sample Name:")
    _set_cell(r0.cells[1], sample.sample_name or "")
    if len(r0.cells) > 3:
        _set_cell(r0.cells[2], "Sample Received On:")
        _set_cell(r0.cells[3], _fmt_date(header.sample_received_on))
    _set_cell(r1.cells[0], "Lab Code No")
    _set_cell(
        r1.cells[1],
        sample.lab_code or sample.sample_code or "",
    )
    if len(r1.cells) > 3:
        _set_cell(r1.cells[2], "Date of Analysis:")
        _set_cell(r1.cells[3], _analysis_date_display(header))
def _fill_water_meta_grid_table(
    table: Table,
    sample: SampleRecord,
    header: ProtocolHeader,
) -> None:
    """Fill the 3×6 water protocol identity block."""
    if len(table.rows) < 3 or len(table.rows[0].cells) < 6:
        return
    r0, r1, r2 = table.rows[0], table.rows[1], table.rows[2]
    _set_cell(r0.cells[0], "Protocol No")
    _set_cell(r0.cells[1], header.protocol_no or "")
    _set_cell(r0.cells[2], "Sample Issued to")
    _set_cell(r0.cells[3], _protocol_chemical_analyst(sample, header))
    _set_cell(r0.cells[4], "Sample Issued by")
    _set_cell(r0.cells[5], _protocol_issued_by_display(header.issued_by))

    _set_cell(r1.cells[0], "Sample Name:")
    _set_cell(r1.cells[1], sample.sample_name or "")
    _set_cell(r1.cells[2], "Sample Received On:")
    _set_cell(r1.cells[3], _fmt_date(header.sample_received_on))

    _set_cell(r2.cells[0], "Lab Code No")
    _set_cell(
        r2.cells[1],
        sample.lab_code or sample.sample_code or "",
    )
    _set_cell(r2.cells[2], "Date of Analysis:")
    _set_cell(r2.cells[3], _analysis_date_display(header))
def _insert_body_table_after(
    doc: Document, after_el, rows: int, cols: int
) -> Table:
    """Insert a new body table immediately after *after_el*."""
    table = doc.add_table(rows=rows, cols=cols)
    tbl_el = table._tbl
    body = doc.element.body
    body.remove(tbl_el)
    after_el.addnext(tbl_el)
    return Table(tbl_el, doc)
def _replace_water_page1_meta_table(
    doc: Document,
    sample: SampleRecord,
    header: ProtocolHeader,
) -> None:
    """Replace page-1 identity table with a normalized 3×6 meta grid."""
    if not doc.tables:
        return
    old = doc.tables[0]
    parent = old._tbl.getparent()
    if parent is None:
        return
    idx = list(parent).index(old._tbl)
    new_table = doc.add_table(rows=3, cols=6)
    new_el = new_table._tbl
    parent.remove(new_el)
    parent.insert(idx, new_el)
    parent.remove(old._tbl)
    new_table = doc.tables[0]
    _fill_water_meta_grid_table(new_table, sample, header)
def _is_water_signoff_table(table: Table) -> bool:
    if not table.rows or len(table.columns) != 2:
        return False
    first = _cell_text(table.rows[0].cells[0]).lower()
    return "prepared" in first and "issued" in first
def _style_water_signoff_table(table: Table) -> None:
    from services.docx_layout import set_cell_paragraph_alignment

    for row in table.rows:
        for cell in row.cells:
            set_cell_paragraph_alignment(cell, WD_ALIGN_PARAGRAPH.LEFT)
            for para in cell.paragraphs:
                _set_paragraph_cell_spacing(
                    para,
                    before=_WATER_STRUCT_SPACING_TWIPS,
                    after=_WATER_STRUCT_SPACING_TWIPS,
                )
                for run in para.runs:
                    _apply_run_font(
                        run,
                        WATER_BODY_FONT,
                        WATER_TABLE_DATA_FONT[1],
                    )
def _insert_water_signoff_table_after(
    doc: Document,
    after_el,
    sample: SampleRecord,
    header: ProtocolHeader,
) -> Table:
    """Two-column Prepared/Reviewed sign-off grid after chemical or micro blocks."""
    insert_after = after_el
    for _ in range(2):
        insert_after = _insert_blank_paragraph_after(doc, insert_after)._element

    table = _insert_body_table_after(doc, insert_after, rows=2, cols=2)
    analyst = _protocol_issued_to(sample, header)
    date_str = _analysis_date_display(header)
    _set_cell(table.rows[0].cells[0], "Prepared & Issued by: Quality manager")
    _set_cell(table.rows[0].cells[1], "Reviewed & Approved by:")
    analyzed = f"Analyzed By: {analyst or 'Name'}"
    if date_str:
        analyzed = f"{analyzed}\n{date_str}"
    else:
        analyzed = f"{analyzed}\nDated signature:"
    _set_cell(
        table.rows[1].cells[0],
        analyzed,
    )
    _set_cell(
        table.rows[1].cells[1],
        "Checked By: Technical Manager\nDated Signature",
    )
    _style_water_signoff_table(table)
    for row in table.rows:
        _set_row_cant_split(row)
    return table
def _apply_water_chemical_signoff(
    doc: Document,
    sample: SampleRecord,
    header: ProtocolHeader,
) -> None:
    """Sign-off grid after the last chemical worksheet table."""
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
    _insert_water_signoff_table_after(doc, insert_after, sample, header)
def _apply_cant_split_all_water_body_tables(doc: Document) -> None:
    for table in doc.tables:
        for row in table.rows:
            _set_row_cant_split(row)
def _apply_water_structural_spacing(doc: Document) -> None:
    """Tight Pt(2) spacing on water meta, worksheets, observation, and sign-off."""
    for table in doc.tables:
        if table is doc.tables[0] or _is_worksheet_table(table):
            _apply_water_structural_spacing_to_table(table)
        elif _is_water_micro_observation_table(table) or _is_water_signoff_table(table):
            _apply_water_structural_spacing_to_table(table)
def _apply_water_structural_spacing_to_table(table: Table) -> None:
    for row in table.rows:
        for cell in row.cells:
            for para in cell.paragraphs:
                _set_paragraph_cell_spacing(
                    para,
                    before=_WATER_STRUCT_SPACING_TWIPS,
                    after=_WATER_STRUCT_SPACING_TWIPS,
                )
def _remove_consecutive_page_break_paragraphs(doc: Document) -> None:
    """Remove duplicate page-break-only paragraphs (blank pages in PDF export)."""
    body = doc.element.body
    changed = True
    while changed:
        changed = False
        children = list(body)
        for i, child in enumerate(children[:-1]):
            if not child.tag.endswith("p"):
                continue
            nxt = children[i + 1]
            if not nxt.tag.endswith("p"):
                continue
            if _paragraph_is_page_break_only(child) and _paragraph_is_page_break_only(nxt):
                parent = child.getparent()
                if parent is not None:
                    parent.remove(child)
                    changed = True
                    break


def _remove_orphan_page_break_paragraphs(
    doc: Document,
    *,
    drop_stray_empty_between_tables: bool = False,
) -> None:
    """Drop page-break-only paragraphs; optional water-only empty spacer cleanup."""
    body = doc.element.body

    def _should_drop_empty_para(child) -> bool:
        if not drop_stray_empty_between_tables:
            return False
        if not child.tag.endswith("p"):
            return False
        para = Paragraph(child, doc)
        if (para.text or "").strip():
            return False
        if _paragraph_is_page_break_only(child):
            return True
        prev = child.getprevious()
        nxt = child.getnext()
        if prev is not None and prev.tag.endswith("tbl"):
            if nxt is None:
                return True
            if nxt.tag.endswith("tbl"):
                return True
            if nxt.tag.endswith("p"):
                nxt_text = (Paragraph(nxt, doc).text or "").strip()
                if not nxt_text and not _paragraph_is_page_break_only(nxt):
                    return True
        return False

    changed = True
    while changed:
        changed = False
        for child in list(body):
            if not child.tag.endswith("p"):
                continue
            if _paragraph_is_page_break_only(child):
                nxt = child.getnext()
                if nxt is not None and nxt.tag.endswith("p"):
                    nxt_text = (Paragraph(nxt, doc).text or "").strip()
                    if _is_observation_heading(nxt_text):
                        continue
                parent = child.getparent()
                if parent is not None:
                    parent.remove(child)
                    changed = True
                continue
            if _should_drop_empty_para(child):
                parent = child.getparent()
                if parent is not None:
                    parent.remove(child)
                    changed = True
def _computed_result_value(
    test,
    test_key: str,
    inputs: dict[str, Any],
    ctx: dict[str, float],
) -> str:
    if not test or not inputs:
        return ""
    local_ctx = dict(ctx)
    local_ctx.pop(test_key, None)
    try:
        display, numeric = test.calculate(inputs, local_ctx)
        if numeric is not None:
            return format_final_number(numeric)
        return (display or "").strip()
    except (ValueError, TypeError):
        return ""
def _fill_input_reading_cells(
    row,
    col: int,
    inputs: dict[str, Any],
    test_key: str,
    input_key: str,
    *,
    water: bool = False,
) -> None:
    primary = primary_inputs(inputs)
    recalc = recalc_inputs(inputs)
    unit = _input_field_unit(test_key, input_key)
    p_raw = primary.get(input_key)
    if p_raw is not None and str(p_raw).strip():
        text = _water_reading_display(row, col, p_raw, unit) if water else _format_reading_text(p_raw, unit)
        if water:
            _write_water_reading_value(row.cells[col], text)
        else:
            _set_reading_cell(row, col, text)
    r_raw = recalc.get(input_key)
    recalc_col = col + 1
    if (
        r_raw is not None
        and str(r_raw).strip()
        and recalc_col < len(row.cells)
    ):
        text = (
            _water_reading_display(row, recalc_col, r_raw, unit)
            if water
            else _format_reading_text(r_raw, unit)
        )
        if water:
            _write_water_reading_value(row.cells[recalc_col], text)
        else:
            _set_reading_cell(row, recalc_col, text)
def _input_field_unit(test_key: str, input_key: str) -> str:
    """Unit label from the catalog input field, if any."""
    test = TEST_CATALOG.get(test_key)
    if not test:
        return ""
    for field in test.inputs:
        if field.key == input_key:
            return (field.unit or "").strip()
    return ""
def _format_reading_text(raw: Any, unit: str = "") -> str:
    """Format a saved reading for the worksheet (value, optionally with unit)."""
    if raw is None or str(raw).strip() == "":
        return ""
    try:
        float(raw)
        text = _fmt_num(raw)
    except (TypeError, ValueError):
        text = str(raw).strip()
    u = (unit or "").strip()
    if u and not text.endswith(u):
        return f"{text} {u}"
    return text
def _water_readings_cell_max_right_indent_twips(cell) -> int:
    """Largest w:ind/@w:right on cell paragraphs (template Mg uses ~5046 and breaks layout)."""
    max_right = 0
    for para in cell.paragraphs:
        p_pr = para._element.pPr
        if p_pr is None:
            continue
        ind = p_pr.find(qn("w:ind"))
        if ind is None:
            continue
        raw = ind.get(qn("w:right"))
        if raw is None:
            continue
        try:
            max_right = max(max_right, int(raw))
        except ValueError:
            continue
    return max_right
def _reset_water_readings_cell_paragraph_layout(cell) -> None:
    """
    Clear template paragraph indents/tabs in the Readings column.

    The Mg placeholder row uses a huge right indent to position \"mg/L\"; keeping it
    leaves zero line width so Word stacks one character per line.
    """
    from services.docx_layout import set_cell_paragraph_alignment

    while len(cell.paragraphs) > 1:
        extra = cell.paragraphs[-1]._element
        extra.getparent().remove(extra)
    for para in cell.paragraphs:
        p_pr = para._element.get_or_add_pPr()
        for tag in ("w:ind", "w:tabs"):
            el = p_pr.find(qn(tag))
            if el is not None:
                p_pr.remove(el)
    set_cell_paragraph_alignment(cell, WD_ALIGN_PARAGRAPH.CENTER)
def _normalize_water_readings_paragraph_layout(doc: Document) -> None:
    """Strip harmful template indents from filled 3-column worksheet Readings cells."""
    for table in doc.tables:
        if not _is_worksheet_table(table) or len(table.columns) != 3:
            continue
        for row in table.rows:
            if len(row.cells) < 3:
                continue
            cell = row.cells[2]
            if _water_readings_cell_max_right_indent_twips(cell) > 500:
                _reset_water_readings_cell_paragraph_layout(cell)
def _units_match(left: str, right: str) -> bool:
    def norm(value: str) -> str:
        return (value or "").strip().lower().replace("µ", "μ").replace(" ", "")

    return bool(norm(left)) and norm(left) == norm(right)


def _water_reading_display(row, col: int, raw: Any, unit: str) -> str:
    """Blank reading cells keep the catalog unit. A filled Unit column already has it."""
    text = _format_reading_text(raw, unit)
    if col + 1 >= len(row.cells):
        return text
    sibling = row.cells[col + 1]
    if sibling._tc is row.cells[col]._tc:
        return text
    sibling_text = _cell_text(sibling).strip()
    if sibling_text and (
        _units_match(sibling_text, unit) or text.endswith(sibling_text)
    ):
        return _format_reading_text(raw, "")
    return text


def _preserve_text_space(node) -> None:
    if node.text and (node.text[:1] == " " or node.text[-1:] == " "):
        node.set(qn("xml:space"), "preserve")


def _paragraph_visible_text(paragraph) -> str:
    return "".join(node.text or "" for node in paragraph._element.iter(qn("w:t"))).strip()


def _is_static_unit_text(text: str) -> bool:
    token = (text or "").strip().lower().replace("µ", "μ")
    return token in {"mg/l", "ntu", "μs/cm", "us/cm"}


def _write_placeholder_paragraph(paragraph, value: str) -> None:
    nodes = list(paragraph._element.iter(qn("w:t")))
    if not nodes:
        paragraph.add_run(value)
        return
    nodes[0].text = value
    _preserve_text_space(nodes[0])


def _write_before_unit_paragraph(paragraph, value: str) -> None:
    nodes = list(paragraph._element.iter(qn("w:t")))
    unit_index = None
    for index, node in enumerate(nodes):
        if (node.text or "").strip():
            unit_index = index
            break
    if unit_index is None:
        _write_placeholder_paragraph(paragraph, value)
        return
    if unit_index > 0 and not (nodes[0].text or "").strip():
        nodes[0].text = value
        _preserve_text_space(nodes[0])
        return
    raw = nodes[unit_index].text or ""
    stripped = raw.lstrip(" \t")
    nodes[unit_index].text = f"{value} {stripped}"
    _preserve_text_space(nodes[unit_index])


def _append_break_line(paragraph, line: str) -> None:
    br_run = OxmlElement("w:r")
    br_run.append(OxmlElement("w:br"))
    paragraph._element.append(br_run)
    run = OxmlElement("w:r")
    text_el = OxmlElement("w:t")
    text_el.text = line
    _preserve_text_space(text_el)
    run.append(text_el)
    paragraph._element.append(run)


def _clear_wide_right_indent(paragraph) -> None:
    """Drop a right indent that leaves no line width. Leave every other paragraph."""
    p_pr = paragraph._element.pPr
    if p_pr is None:
        return
    ind = p_pr.find(qn("w:ind"))
    if ind is None:
        return
    raw = ind.get(qn("w:right"))
    if raw is None:
        return
    try:
        right = int(raw)
    except ValueError:
        return
    if right > 500:
        del ind.attrib[qn("w:right")]


def _write_water_formula_reading(cell, value: str) -> None:
    """Worked formula on the first Readings paragraph. Leave later unit paragraphs."""
    text = (value or "").strip()
    if not text or not cell.paragraphs:
        return
    paragraph = cell.paragraphs[0]
    _clear_wide_right_indent(paragraph)
    _write_placeholder_paragraph(paragraph, text)


def _write_water_reading_value(cell, value: str) -> None:
    """Put a reading into the reference placeholder. Leave units, indents, and other paragraphs."""
    lines = [line.strip() for line in (value or "").split("\n") if line.strip()]
    if not lines or not cell.paragraphs:
        return
    if _water_readings_cell_max_right_indent_twips(cell) > 500:
        unit = ""
        for paragraph in cell.paragraphs:
            visible = _paragraph_visible_text(paragraph)
            if _is_static_unit_text(visible):
                unit = visible
                break
        text = lines[0]
        if unit and not text.lower().endswith(unit.lower()):
            text = f"{text} {unit}"
        _reset_water_readings_cell_paragraph_layout(cell)
        _set_paragraph_text(cell.paragraphs[0], text)
        return
    blank = None
    unit_para = None
    for paragraph in cell.paragraphs:
        visible = _paragraph_visible_text(paragraph)
        if not visible:
            if blank is None:
                blank = paragraph
            continue
        if unit_para is None and _is_static_unit_text(visible):
            unit_para = paragraph
    if unit_para is not None:
        if blank is not None:
            _write_placeholder_paragraph(blank, lines[0])
        else:
            _write_before_unit_paragraph(unit_para, lines[0])
        return
    slots = [
        paragraph
        for paragraph in cell.paragraphs
        if not _paragraph_visible_text(paragraph)
    ] or [cell.paragraphs[0]]
    for index, line in enumerate(lines):
        if index < len(slots):
            _write_placeholder_paragraph(slots[index], line)
        else:
            _append_break_line(slots[-1], line)


def _set_water_worksheet_reading_cell(row, reading_col: int, text: str) -> None:
    """Water 3-column worksheets: centered readings, allow wrap inside the column."""
    from services.docx_layout import set_cell_paragraph_alignment

    if not text or not row.cells or reading_col >= len(row.cells):
        return
    text = _format_worksheet_reading_line(text)
    cell = row.cells[reading_col]
    _reset_water_readings_cell_paragraph_layout(cell)
    _set_cell(cell, text)
    set_cell_paragraph_alignment(cell, WD_ALIGN_PARAGRAPH.CENTER)
def _set_reading_cell(row, reading_col: int, text: str) -> None:
    """
    Write a reading into the Readings column.

    Jaggery/nutrition worksheets often have Description | value | bare unit (g).
    Put value+unit in the value cell and clear a sibling bare-unit cell so the
    number stays visible next to a lone 'g'.
    """
    if not text or not row.cells or reading_col >= len(row.cells):
        return
    text = _format_worksheet_reading_line(text)
    _set_cell(row.cells[reading_col], text)
    _set_cell_no_wrap(row.cells[reading_col])
    # Clear adjacent bare unit cell when value already includes the unit
    for sibling in (reading_col + 1, reading_col - 1):
        if sibling < 0 or sibling >= len(row.cells) or sibling == 0:
            continue
        sibling_text = (row.cells[sibling].text or "").strip()
        if sibling_text in ("g", "ml", "%", "ppm", "—", "-"):
            _set_cell(row.cells[sibling], "")
def _set_result_cell(row, text: str) -> None:
    """Write answer into the Readings/% column (prefer cells[1], else cells[2])."""
    if not text or not row.cells:
        return
    if len(row.cells) >= 2:
        _set_cell(row.cells[1], text)
    elif len(row.cells) >= 3:
        _set_cell(row.cells[2], text)
