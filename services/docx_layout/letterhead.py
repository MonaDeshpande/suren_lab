def set_metadata_label_value(
    cell,
    label: str,
    value: str,
    *,
    font_name: str = "Arial",
    label_size_pt: float = 10,
    value_size_pt: float = 10,
) -> None:
    """Bold label run + regular value in the first cell paragraph."""
    label = (label or "").strip()
    value = (value or "").strip()
    para = cell.paragraphs[0] if cell.paragraphs else cell.add_paragraph()
    set_paragraph_text(para, "")
    if label:
        label_text = label if label.endswith((":", ".")) else f"{label}:"
        lr = para.add_run(label_text + " ")
        _apply_run_font_ooxml(
            lr, name=font_name, size_pt=label_size_pt, bold=True
        )
    if value:
        vr = para.add_run(value)
        _apply_run_font_ooxml(
            vr, name=font_name, size_pt=value_size_pt, bold=False
        )
def style_compact_disclaimer_paragraph(
    paragraph: Paragraph,
    *,
    size_pt: float = 8,
    color_hex: str = "6B7280",
    font_name: str = "Arial",
    space_after_pt: float = 6,
    bold: bool = False,
) -> None:
    """Small grey disclaimer / legal lines."""
    if not paragraph.runs and (paragraph.text or "").strip():
        paragraph.add_run(paragraph.text)
        paragraph.text = ""
    for run in paragraph.runs:
        _apply_run_font_ooxml(
            run,
            name=font_name,
            size_pt=size_pt,
            bold=bold,
            color_hex=color_hex,
        )
    compact_paragraph_spacing(
        paragraph, space_before_pt=2, space_after_pt=space_after_pt
    )
def compact_paragraph_spacing(
    paragraph: Paragraph,
    *,
    space_before_pt: float = 2,
    space_after_pt: float = 2,
) -> None:
    """Tighten vertical spacing on a body paragraph."""
    pf = paragraph.paragraph_format
    pf.space_before = Pt(space_before_pt)
    pf.space_after = Pt(space_after_pt)
def apply_table_cell_font_size(table: Table, size_pt: float = 10) -> None:
    """Set font size on all cell paragraphs in a table."""
    for row in table.rows:
        for cell in row.cells:
            for para in cell.paragraphs:
                compact_paragraph_spacing(para, space_before_pt=0, space_after_pt=0)
                if para.runs:
                    for run in para.runs:
                        run.font.size = Pt(size_pt)
                elif (para.text or "").strip():
                    run = para.add_run(para.text)
                    para.text = ""
                    run.font.size = Pt(size_pt)
def remove_body_paragraph_containing(doc: Document, needle: str) -> None:
    """Remove the first body paragraph whose text contains *needle*."""
    idx = find_paragraph(doc, needle)
    if idx is None:
        return
    element = doc.paragraphs[idx]._element
    parent = element.getparent()
    if parent is not None:
        parent.remove(element)
def remove_empty_paragraphs_following_table(
    doc: Document,
    table: Table,
    *,
    max_remove: int = 20,
) -> None:
    """Remove consecutive empty body paragraphs immediately after *table*."""
    tbl_el = table._tbl
    el = tbl_el.getnext()
    removed = 0
    while el is not None and removed < max_remove:
        if el.tag != qn("w:p"):
            break
        para = Paragraph(el, doc)
        if (para.text or "").strip():
            break
        next_el = el.getnext()
        parent = el.getparent()
        if parent is not None:
            parent.remove(el)
        removed += 1
        el = next_el
def _section_header_parts(section) -> list:
    """Return every header variant on a section (default, first, even)."""
    parts = [section.header]
    if section.different_first_page_header_footer:
        parts.append(section.first_page_header)
    if section._sectPr.find(qn("w:evenAndOddHeaders")) is not None:
        parts.append(section.even_page_header)
    return parts
def _section_footer_parts(section) -> list:
    """Return every footer variant on a section (default, first, even)."""
    parts = [section.footer]
    if section.different_first_page_header_footer:
        parts.append(section.first_page_footer)
    if section._sectPr.find(qn("w:evenAndOddHeaders")) is not None:
        parts.append(section.even_page_footer)
    return parts
def _clear_footer_part(footer) -> None:
    """Remove all paragraphs, tables, and field remnants from a footer."""
    footer.is_linked_to_previous = False
    el = footer._element
    for child in list(el):
        el.remove(child)
def _append_field_run(paragraph: Paragraph, field_code: str, placeholder: str = "1") -> None:
    """Append a Word field (PAGE, NUMPAGES, etc.) to *paragraph*."""
    run = paragraph.add_run()
    r = run._r

    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")

    instr = OxmlElement("w:instrText")
    instr.set(qn("w:space"), "preserve")
    instr.text = field_code

    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")

    result_run = OxmlElement("w:r")
    text_el = OxmlElement("w:t")
    text_el.text = placeholder
    result_run.append(text_el)

    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")

    r.append(fld_begin)
    r.append(instr)
    r.append(fld_sep)
    paragraph._p.append(result_run)
    r.append(fld_end)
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
        new_r_id = target_part.relate_to(source_image, source_image.content_type)
        r_id_map[old_r_id] = new_r_id
        blip.set(embed_attr, new_r_id)
def _replace_header_footer_part(ref_element, ref_part, target_part) -> None:
    """Replace target header/footer content with a deep copy of *ref_element*."""
    target_part.is_linked_to_previous = False
    el = target_part._element
    for child in list(el):
        el.remove(child)
    r_id_map: dict[str, str] = {}
    for child in ref_element:
        new_child = deepcopy(child)
        _remap_embedded_images(ref_part, target_part.part, new_child, r_id_map)
        el.append(new_child)
def _apply_letterhead_logo_blob(header) -> None:
    """Swap header image bytes for the circular Surendra Laboratories logo."""
    from services.document_templates import PROTOCOL_LETTERHEAD_LOGO_PATH

    if not PROTOCOL_LETTERHEAD_LOGO_PATH.exists():
        return
    blob = PROTOCOL_LETTERHEAD_LOGO_PATH.read_bytes()
    for rel in header.part.rels.values():
        if "image" in rel.reltype:
            rel.target_part._blob = blob
def fill_letterhead_pages_count(header) -> None:
    """Replace static Pages value with a Word NUMPAGES field (total page count)."""
    for table in header.tables:
        for row in table.rows:
            cells = row.cells
            for idx, cell in enumerate(cells):
                label = (cell.text or "").strip().lower()
                if not label.startswith("pages"):
                    continue
                value_cell = cells[idx + 1] if idx + 1 < len(cells) else cell
                para = (
                    value_cell.paragraphs[0]
                    if value_cell.paragraphs
                    else value_cell.add_paragraph()
                )
                set_paragraph_text(para, "")
                _append_field_run(para, " NUMPAGES ", placeholder="1")
                return
def _fill_ctr_footer_approval_table(footer, prepared_by: str) -> None:
    """Set Prepared-by name and clear Reviewer value cell for pen signature."""
    if not footer.tables:
        return
    table = footer.tables[0]
    if len(table.rows) >= 1 and len(table.rows[0].cells) >= 2:
        set_cell_text(table.rows[0].cells[1], (prepared_by or "").strip())
    if len(table.rows) >= 2 and len(table.rows[1].cells) >= 2:
        set_cell_text(table.rows[1].cells[1], "")
def _fill_ctr_footer_page_line(footer) -> None:
    """Replace static 'Page N of M' footer text with Word PAGE / NUMPAGES fields."""
    for para in footer.paragraphs:
        lower = (para.text or "").lower()
        if "page" not in lower or " of " not in lower:
            continue
        set_paragraph_text(para, "")
        para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        para.add_run("Page ")
        _append_field_run(para, " PAGE ", placeholder="1")
        para.add_run(" of ")
        _append_field_run(para, " NUMPAGES ", placeholder="1")
        return
def apply_ctr_header_only(
    doc: Document,
    *,
    letterhead_path: Path | None = None,
) -> None:
    """
    Clone header only from reference/CTR_template.docx onto every section.

    Sets header_distance from the template so the header table clears the body.
    Leaves LLP bottom_margin, footer_distance, and footer content unchanged.
    """
    from services.document_templates import CTR_LETTERHEAD_PATH

    path = letterhead_path or CTR_LETTERHEAD_PATH
    if not path.exists():
        raise FileNotFoundError(f"CTR letterhead template missing: {path}")

    ref_doc = load_template(path)
    ref_sec = ref_doc.sections[0]
    ref_header = ref_sec.header
    ref_hdr_part = ref_header.part

    for section in doc.sections:
        section.header_distance = ref_sec.header_distance

        for header_part in _section_header_parts(section):
            _replace_header_footer_part(
                ref_header._element, ref_hdr_part, header_part
            )
            _apply_letterhead_logo_blob(header_part)
            fill_letterhead_pages_count(header_part)
def apply_ctr_letterhead(
    doc: Document,
    *,
    prepared_by: str,
    letterhead_path: Path | None = None,
) -> None:
    """
    Clone header/footer from reference/CTR_template.docx onto every section.

    Fills total page count in the header, reception name in Prepared by,
    blanks Reviewed & Issued by, and dynamic page x of y in the footer.

    Prefer apply_ctr_header_only for CTR downloads (footer clone distorts LLP layout).
    """
    from services.document_templates import CTR_LETTERHEAD_PATH

    path = letterhead_path or CTR_LETTERHEAD_PATH
    if not path.exists():
        raise FileNotFoundError(f"CTR letterhead template missing: {path}")

    ref_doc = load_template(path)
    ref_sec = ref_doc.sections[0]
    ref_header = ref_sec.header
    ref_footer = ref_sec.footer
    ref_hdr_part = ref_header.part
    ref_ftr_part = ref_footer.part

    for section in doc.sections:
        section.top_margin = ref_sec.top_margin
        section.bottom_margin = ref_sec.bottom_margin
        section.header_distance = ref_sec.header_distance
        section.footer_distance = ref_sec.footer_distance

        for header_part in _section_header_parts(section):
            _replace_header_footer_part(
                ref_header._element, ref_hdr_part, header_part
            )
            _apply_letterhead_logo_blob(header_part)
            fill_letterhead_pages_count(header_part)

        for footer_part in _section_footer_parts(section):
            _replace_header_footer_part(
                ref_footer._element, ref_ftr_part, footer_part
            )
            _fill_ctr_footer_approval_table(footer_part, prepared_by)
            _fill_ctr_footer_page_line(footer_part)
def _append_disclaimer_footer_paragraph(footer, disclaimer_text: str) -> None:
    """Add compact disclaimer above footer metadata."""
    text = (disclaimer_text or "").strip()
    if not text:
        return
    para = footer.add_paragraph()
    para.alignment = WD_ALIGN_PARAGRAPH.LEFT
    run = para.add_run(text)
    run.font.size = Pt(7)
def _set_footer_page_label(
    footer,
    *,
    with_logo: bool,
    generated_by: str = "",
    generated_at: str = "",
    disclaimer_text: str = "",
) -> None:
    """Replace footer with metadata (left) and dynamic page N of M fields (right)."""
    _clear_footer_part(footer)
    _append_disclaimer_footer_paragraph(footer, disclaimer_text)
    meta = format_report_footer_metadata(generated_by, generated_at)
    if meta:
        left_para = footer.add_paragraph()
        left_para.alignment = WD_ALIGN_PARAGRAPH.LEFT
        left_para.add_run(meta)
    para = footer.add_paragraph()
    para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    word = "page" if with_logo else "pg"
    para.add_run(f"{word} ")
    _append_field_run(para, " PAGE ")
    para.add_run(" of ")
    _append_field_run(para, " NUMPAGES ")
def _set_footer_static_one_of_one(
    footer,
    *,
    with_logo: bool,
    generated_by: str = "",
    generated_at: str = "",
    disclaimer_text: str = "",
) -> None:
    """Replace footer with metadata (left) and fixed page 1 of 1 label (right)."""
    _clear_footer_part(footer)
    _append_disclaimer_footer_paragraph(footer, disclaimer_text)
    meta = format_report_footer_metadata(generated_by, generated_at)
    if meta:
        left_para = footer.add_paragraph()
        left_para.alignment = WD_ALIGN_PARAGRAPH.LEFT
        left_para.add_run(meta)
    para = footer.add_paragraph()
    para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    para.add_run(report_page_label(with_logo=with_logo))


def _append_food_footer_signature_table(
    footer,
    *,
    authorized_name: str,
    authorized_role: str,
    checked_name: str,
    checked_role: str,
) -> None:
    """Two-column authorized / checked-by block in the section footer."""
    auth = (authorized_name or "").strip()
    auth_role = (authorized_role or "Director").strip()
    checked = (checked_name or "").strip()
    check_role = (checked_role or "Quality Manager").strip()
    checked_line = f"Checked by: {checked}" if checked else "Checked by:"

    from docx.shared import Inches

    table = footer.add_table(rows=2, cols=2, width=Inches(6.5))
    table.autofit = False
    left_name = table.rows[0].cells[0]
    right_name = table.rows[0].cells[1]
    left_role = table.rows[1].cells[0]
    right_role = table.rows[1].cells[1]

    set_paragraph_text(
        left_name.paragraphs[0] if left_name.paragraphs else left_name.add_paragraph(),
        auth,
    )
    left_name.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.LEFT
    set_paragraph_text(
        right_name.paragraphs[0] if right_name.paragraphs else right_name.add_paragraph(),
        checked_line,
    )
    right_name.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
    set_paragraph_text(
        left_role.paragraphs[0] if left_role.paragraphs else left_role.add_paragraph(),
        auth_role,
    )
    left_role.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.LEFT
    set_paragraph_text(
        right_role.paragraphs[0] if right_role.paragraphs else right_role.add_paragraph(),
        check_role,
    )
    right_role.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT


def set_food_final_report_footer(
    section,
    *,
    with_logo: bool,
    authorized_name: str = "",
    authorized_role: str = "",
    checked_name: str = "",
    checked_role: str = "",
    generated_by: str = "",
    generated_at: str = "",
    disclaimer_text: str = "",
) -> None:
    """Food final report footer: disclaimer, signatures, static page 1 of 1 (no Generated-by)."""
    for footer in _section_footer_parts(section):
        _clear_footer_part(footer)
        _append_disclaimer_footer_paragraph(footer, disclaimer_text)
        _append_food_footer_signature_table(
            footer,
            authorized_name=authorized_name,
            authorized_role=authorized_role,
            checked_name=checked_name,
            checked_role=checked_role,
        )
        # Food matches reference/final_report_header_footer_template.docx — no Generated-by line.
        _ = (generated_by, generated_at)
        para = footer.add_paragraph()
        para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        para.add_run(report_page_label(with_logo=with_logo, page=1, total=1))


def set_food_final_report_footers(
    doc: Document,
    section_specs: list[dict],
) -> None:
    """Apply one food footer spec per document section."""
    for i, section in enumerate(doc.sections):
        if i > 0:
            section.footer.is_linked_to_previous = False
    for i, section in enumerate(doc.sections):
        spec = section_specs[i] if i < len(section_specs) else section_specs[-1]
        set_food_final_report_footer(
            section,
            with_logo=bool(spec.get("with_logo", True)),
            authorized_name=str(spec.get("authorized_name") or ""),
            authorized_role=str(spec.get("authorized_role") or ""),
            checked_name=str(spec.get("checked_name") or ""),
            checked_role=str(spec.get("checked_role") or ""),
            generated_by=str(spec.get("generated_by") or ""),
            generated_at=str(spec.get("generated_at") or ""),
            disclaimer_text=str(spec.get("disclaimer_text") or ""),
        )


def compact_single_page_document(doc: Document) -> None:
    """Tighten vertical spacing so typical food/micro reports stay on one page."""
    for para in _iter_all_paragraphs(doc):
        text = (para.text or "").strip()
        pf = para.paragraph_format
        if text in (
            "Disclaimer",
            "End of Report",
            "CHEMICAL TEST REPORT",
            "Microbiological Test",
            "TEST REPORT",
        ) or text.startswith(("Remark:", "Disclaimer")):
            pf.space_before = Pt(2)
            pf.space_after = Pt(2)
        else:
            if pf.space_before is not None and pf.space_before.pt > 6:
                pf.space_before = Pt(3)
            if pf.space_after is not None and pf.space_after.pt > 6:
                pf.space_after = Pt(3)
def fill_report_signature_block(
    doc: Document,
    *,
    authorized_name: str = "",
    authorized_role: str = "",
    checked_name: str = "",
    checked_role: str = "",
    lab_short_name: str = LAB_SHORT_NAME,
) -> None:
    """Fill authorized / checked-by blocks on final report templates."""
    auth = (authorized_name or "").strip()
    auth_role = (authorized_role or "Director").strip()
    checked = (checked_name or "").strip()
    checked_role_text = (checked_role or "Quality Manager").strip()
    checked_line = f"Checked by: {checked}" if checked else "Checked by:"

    for para in doc.paragraphs:
        text = para.text or ""
        if AUTHORIZED_SIGNATORY_MARKER in text or CHECKED_BY_MARKER in text:
            new_text = text.replace(AUTHORIZED_SIGNATORY_MARKER, auth)
            new_text = new_text.replace(CHECKED_BY_MARKER, checked)
            if CHECKED_BY_MARKER not in text and "Checked by:" in text:
                new_text = new_text.replace("Checked by:", checked_line, 1)
            set_paragraph_text(para, new_text)
        elif text.startswith("Dr.") or text.startswith("Mrs."):
            set_paragraph_text(para, auth)
        elif text.strip() == "Director" and auth_role:
            set_paragraph_text(para, auth_role)
        elif text.strip() == "Quality Manager" and checked_role_text:
            set_paragraph_text(para, checked_role_text)
        elif text.strip().startswith("Checked by"):
            set_paragraph_text(para, checked_line)
def set_ctr_signature_footer(
    doc: Document,
    *,
    left_text: str,
    right_text: str = "Review",
) -> None:
    """Stamp Reception name/date (left) and Review (right) on every page footer."""
    for section in doc.sections:
        for footer_part in _section_footer_parts(section):
            _clear_footer_part(footer_part)
            left_para = footer_part.add_paragraph()
            left_para.alignment = WD_ALIGN_PARAGRAPH.LEFT
            left_para.add_run(left_text or "")
            right_para = footer_part.add_paragraph()
            right_para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            right_para.add_run(right_text)
def set_report_footer(
    doc: Document,
    *,
    with_logo: bool,
    page: int = 1,
    total: int = 1,
    with_logo_per_section: list[bool] | None = None,
    static_one_of_one: bool = False,
    generated_by: str = "",
    generated_at: str = "",
    disclaimer_text: str = "",
) -> None:
    """
    Stamp footer metadata (left) and page label (right) on every section.

    When *static_one_of_one* is True, writes literal ``page 1 of 1`` text.
    Otherwise uses Word PAGE / NUMPAGES fields (``page`` / *total* ignored).
    """
    for i, section in enumerate(doc.sections):
        logo_flag = (
            with_logo_per_section[i]
            if with_logo_per_section is not None and i < len(with_logo_per_section)
            else with_logo
        )
        for footer_part in _section_footer_parts(section):
            if static_one_of_one:
                _set_footer_static_one_of_one(
                    footer_part,
                    with_logo=logo_flag,
                    generated_by=generated_by,
                    generated_at=generated_at,
                    disclaimer_text=disclaimer_text,
                )
            else:
                _set_footer_page_label(
                    footer_part,
                    with_logo=logo_flag,
                    generated_by=generated_by,
                    generated_at=generated_at,
                    disclaimer_text=disclaimer_text,
                )
def clear_header_images(doc: Document) -> None:
    """Remove drawings from headers (legacy helper — final reports use separate templates)."""
    for section in doc.sections:
        header = section.header
        for para in header.paragraphs:
            for run in para.runs:
                for child in list(run._r):
                    if "drawing" in child.tag or child.tag.endswith("drawing"):
                        run._r.remove(child)
        for tbl in header.tables:
            for row in tbl.rows:
                for cell in row.cells:
                    for para in cell.paragraphs:
                        for run in para.runs:
                            for child in list(run._r):
                                if "drawing" in child.tag or child.tag.endswith("drawing"):
                                    run._r.remove(child)
from dataclasses import dataclass


@dataclass
class FinalReportFooterSpec:
    """Dynamic values patched into cloned final-report footer placeholders."""

    with_logo: bool = True
    authorized_name: str = ""
    authorized_role: str = ""
    checked_name: str = ""
    checked_role: str = ""
    generated_by: str = ""
    generated_at: str = ""
    disclaimer_text: str = ""
    static_one_of_one: bool = True
    # Food only: keep reference signature stack, list disclaimer, no Generated-by.
    match_reference_footer: bool = False


def footer_spec_from_dict(data: dict) -> FinalReportFooterSpec:
    return FinalReportFooterSpec(
        with_logo=bool(data.get("with_logo", True)),
        authorized_name=str(data.get("authorized_name") or ""),
        authorized_role=str(data.get("authorized_role") or ""),
        checked_name=str(data.get("checked_name") or ""),
        checked_role=str(data.get("checked_role") or ""),
        generated_by=str(data.get("generated_by") or ""),
        generated_at=str(data.get("generated_at") or ""),
        disclaimer_text=str(data.get("disclaimer_text") or ""),
        static_one_of_one=bool(data.get("static_one_of_one", True)),
        match_reference_footer=bool(data.get("match_reference_footer", False)),
    )


def apply_final_report_header_footer(
    doc: Document,
    *,
    ref_path: Path | None = None,
) -> None:
    """
    Clone header and footer from reference/final_report_header_footer_template.docx.

    Copies section margins and header/footer distance from the reference.
    """
    from services.document_templates import FINAL_REPORT_HEADER_FOOTER_PATH

    path = ref_path or FINAL_REPORT_HEADER_FOOTER_PATH
    if not path.exists():
        raise FileNotFoundError(
            f"Final report header/footer template missing: {path}"
        )

    ref_doc = load_template(path)
    ref_sec = ref_doc.sections[0]
    ref_header = ref_sec.header
    ref_footer = ref_sec.footer
    ref_hdr_part = ref_header.part
    ref_ftr_part = ref_footer.part

    for i, section in enumerate(doc.sections):
        if i > 0:
            section.header.is_linked_to_previous = False
            section.footer.is_linked_to_previous = False
        section.top_margin = ref_sec.top_margin
        section.bottom_margin = ref_sec.bottom_margin
        section.header_distance = ref_sec.header_distance
        section.footer_distance = ref_sec.footer_distance

        for header_part in _section_header_parts(section):
            _replace_header_footer_part(
                ref_header._element, ref_hdr_part, header_part
            )
            _apply_letterhead_logo_blob(header_part)

        for footer_part in _section_footer_parts(section):
            _replace_header_footer_part(
                ref_footer._element, ref_ftr_part, footer_part
            )


def _fill_report_signature_footer_part(
    footer,
    *,
    authorized_name: str = "",
    authorized_role: str = "",
    checked_name: str = "",
    checked_role: str = "",
    match_reference_footer: bool = False,
) -> None:
    """Patch authorized / checked-by in a cloned final-report footer."""
    auth = (authorized_name or "").strip()
    auth_role = (authorized_role or "Director").strip()
    checked = (checked_name or "").strip()
    checked_role_text = (checked_role or "Quality Manager").strip()
    checked_line = f"Checked by: {checked}" if checked else "Checked by:"

    for table in footer.tables:
        if not table.rows or len(table.rows[0].cells) < 2:
            continue
        left = table.rows[0].cells[0]
        right = table.rows[0].cells[1]
        if match_reference_footer:
            # Reference: left cell stacks name / Director / Authorized signatory / For, SLS.
            if left.paragraphs:
                name_para = left.paragraphs[0]
                name_text = (name_para.text or "").strip()
                if "Checked by:" in name_text:
                    # Template packs "Name … Checked by:" on one line; keep name only.
                    name_text = name_text.split("Checked by:")[0].rstrip()
                if auth:
                    set_paragraph_text(name_para, auth)
                elif name_text:
                    set_paragraph_text(name_para, name_text)
                name_para.alignment = WD_ALIGN_PARAGRAPH.LEFT
            if len(left.paragraphs) >= 2 and auth_role:
                set_paragraph_text(left.paragraphs[1], auth_role)
            set_paragraph_text(
                right.paragraphs[0] if right.paragraphs else right.add_paragraph(),
                checked_line,
            )
            right.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
            # Clear accidental role text that leaked into the right cell.
            for para in right.paragraphs[1:]:
                set_paragraph_text(para, "")
            return

        set_cell_text(left, auth)
        left.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.LEFT
        set_cell_text(right, checked_line)
        right.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
        if len(table.rows) >= 2:
            set_cell_text(table.rows[1].cells[0], auth_role)
            table.rows[1].cells[0].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.LEFT
            set_cell_text(table.rows[1].cells[1], checked_role_text)
            table.rows[1].cells[1].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
        return

    for para in footer.paragraphs:
        text = para.text or ""
        if AUTHORIZED_SIGNATORY_MARKER in text or CHECKED_BY_MARKER in text:
            new_text = text.replace(AUTHORIZED_SIGNATORY_MARKER, auth)
            new_text = new_text.replace(CHECKED_BY_MARKER, checked)
            set_paragraph_text(para, new_text)
        elif text.strip().startswith("Checked by"):
            set_paragraph_text(para, checked_line)
        elif text.strip() == "Director" and auth_role:
            set_paragraph_text(para, auth_role)
        elif text.strip() == "Quality Manager" and checked_role_text:
            set_paragraph_text(para, checked_role_text)
        elif text.startswith("Dr.") or text.startswith("Mrs."):
            set_paragraph_text(para, auth)


def _split_disclaimer_lines(disclaimer: str) -> list[str]:
    text = (disclaimer or "").strip()
    if not text:
        return []
    if "  |  " in text:
        return [part.strip() for part in text.split("  |  ") if part.strip()]
    return [text]


def _patch_food_reference_disclaimer(footer, disclaimer: str) -> None:
    """Write disclaimer bullets onto the template list; never insert a joined grey line."""
    lines = _split_disclaimer_lines(disclaimer)
    if not lines:
        return
    disc_idx = None
    for i, para in enumerate(footer.paragraphs):
        if (para.text or "").strip().lower().startswith("disclaimer"):
            disc_idx = i
            break
    if disc_idx is None:
        return
    bullet_idx = 0
    for para in footer.paragraphs[disc_idx + 1 :]:
        text = (para.text or "").strip()
        if text == "End of Report":
            break
        if not text:
            continue
        if bullet_idx < len(lines):
            set_paragraph_text(para, lines[bullet_idx])
            bullet_idx += 1


def _footer_has_page_label(footer) -> bool:
    """True when a page/pg … of … label exists in paragraphs or content controls."""
    from docx.oxml.ns import qn

    for para in footer.paragraphs:
        lower = (para.text or "").lower()
        if ("page" in lower or lower.startswith("pg ")) and " of " in lower:
            return True
    el = footer._element
    for node in el.iter(qn("w:t")):
        lower = (node.text or "").lower()
        if ("page" in lower or lower.startswith("pg ")) and " of " in lower:
            return True
    return False


def _patch_final_report_footer_part(footer, spec: FinalReportFooterSpec) -> None:
    """
    Patch cloned footer placeholders (do not clear the template layout).

    Food (match_reference_footer): signature stack, list disclaimer, no Generated-by,
    keep template page control.
    Water/micro: legacy joined disclaimer + Generated-by + page label behavior.
    """
    if spec.match_reference_footer:
        _patch_food_reference_disclaimer(footer, spec.disclaimer_text)
        _fill_report_signature_footer_part(
            footer,
            authorized_name=spec.authorized_name,
            authorized_role=spec.authorized_role,
            checked_name=spec.checked_name,
            checked_role=spec.checked_role,
            match_reference_footer=True,
        )
        # Keep template page content control; do not append Generated-by or a second page line.
        return

    disclaimer = (spec.disclaimer_text or "").strip()
    if disclaimer:
        patched = False
        for para in footer.paragraphs:
            lower = (para.text or "").lower()
            if "generated by" in lower or ("page" in lower and " of " in lower):
                continue
            if "checked by" in lower or lower.strip() in ("director", "quality manager"):
                continue
            if len((para.text or "").strip()) > 40 or "sample submitted" in lower:
                set_paragraph_text(para, disclaimer)
                style_compact_disclaimer_paragraph(para)
                patched = True
                break
        if not patched:
            _append_disclaimer_footer_paragraph(footer, disclaimer)

    _fill_report_signature_footer_part(
        footer,
        authorized_name=spec.authorized_name,
        authorized_role=spec.authorized_role,
        checked_name=spec.checked_name,
        checked_role=spec.checked_role,
        match_reference_footer=False,
    )

    meta = format_report_footer_metadata(spec.generated_by, spec.generated_at)
    meta_applied = False
    for para in footer.paragraphs:
        lower = (para.text or "").lower()
        if "generated by" in lower:
            set_paragraph_text(para, meta if meta else (para.text or ""))
            para.alignment = WD_ALIGN_PARAGRAPH.LEFT
            meta_applied = True
            break
    if meta and not meta_applied:
        left_para = footer.add_paragraph()
        left_para.alignment = WD_ALIGN_PARAGRAPH.LEFT
        left_para.add_run(meta)

    page_label = report_page_label(with_logo=spec.with_logo, page=1, total=1)
    page_applied = False
    for para in footer.paragraphs:
        lower = (para.text or "").lower()
        if ("page" in lower or lower.startswith("pg ")) and " of " in lower:
            if spec.static_one_of_one:
                set_paragraph_text(para, page_label)
                para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            else:
                _fill_ctr_footer_page_line(footer)
            page_applied = True
            break
    if not page_applied and not _footer_has_page_label(footer):
        para = footer.add_paragraph()
        para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        para.add_run(page_label)


def patch_final_report_footer_placeholders(
    section,
    *,
    spec: FinalReportFooterSpec,
) -> None:
    for footer_part in _section_footer_parts(section):
        _patch_final_report_footer_part(footer_part, spec)


def patch_water_report_footer_in_place(
    doc: Document,
    section_specs: list[FinalReportFooterSpec] | list[dict],
) -> None:
    """
    Patch dynamic footer fields on the water template's native header/footer.

    Does not clone external templates or clear footer parts.
    """
    specs: list[FinalReportFooterSpec] = [
        footer_spec_from_dict(s) if isinstance(s, dict) else s for s in section_specs
    ]
    for i, section in enumerate(doc.sections):
        spec = specs[i] if i < len(specs) else specs[-1]
        patch_final_report_footer_placeholders(section, spec=spec)


def try_apply_unified_final_report_header_footer(
    doc: Document,
    section_specs: list[FinalReportFooterSpec] | list[dict],
) -> bool:
    """Apply shared HF template when reference file exists; return False to use legacy."""
    from services.document_templates import FINAL_REPORT_HEADER_FOOTER_PATH

    if not FINAL_REPORT_HEADER_FOOTER_PATH.exists():
        return False
    specs: list[FinalReportFooterSpec] = [
        footer_spec_from_dict(s) if isinstance(s, dict) else s for s in section_specs
    ]
    apply_final_report_header_footer(doc)
    for i, section in enumerate(doc.sections):
        spec = specs[i] if i < len(specs) else specs[-1]
        patch_final_report_footer_placeholders(section, spec=spec)
    return True


def combine_docx_bytes(
    parts: list[bytes],
    *,
    with_logo_per_section: list[bool] | None = None,
    static_one_of_one: bool = False,
    generated_by: str = "",
    generated_at: str = "",
) -> bytes:
    """Concatenate filled reports with a new page/section per part."""
    if not parts:
        raise ValueError("No documents to combine")
    if len(parts) == 1:
        return parts[0]
    dst = Document(io.BytesIO(parts[0]))
    for blob in parts[1:]:
        src = Document(io.BytesIO(blob))
        dst.add_section(WD_SECTION.NEW_PAGE)
        dst_body = dst.element.body
        for child in list(src.element.body):
            if child.tag == qn("w:sectPr"):
                continue
            dst_body.insert(-1, deepcopy(child))
    if with_logo_per_section is None:
        with_logo_per_section = [True] * len(dst.sections)
    set_report_footer(
        dst,
        with_logo=True,
        with_logo_per_section=with_logo_per_section,
        static_one_of_one=static_one_of_one,
        generated_by=generated_by,
        generated_at=generated_at,
    )
    out = io.BytesIO()
    dst.save(out)
    return out.getvalue()
