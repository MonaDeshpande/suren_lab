"""Protocol DOCX part 3 (defs only; loaded into shared namespace)."""

def _protein_multiply_as_x(line: str) -> str:
    """Show protein multiplication with the letter X, not * or ×."""
    return re.sub(r"\s*[*×]\s*", " X ", line or "")


def worked_formula_lines(
    test_key: str,
    inputs: dict[str, Any],
    ctx: dict[str, float],
    result_value: str,
    *,
    formula_id: int | None = None,
) -> list[str]:
    """
    One worked (numbers plugged in) line per symbolic formula_display segment.

    Mirrors calculator math in test_catalog so dual-line ash/sugar rows stay consistent.
    """
    ans = (result_value or "").strip()
    try:
        if formula_id is not None:
            from services.custom_formulas import get_formula
            from services.formula_eval import substitute_and_format

            rec = get_formula(formula_id)
            if rec is not None:
                field_keys = [i.field_key for i in rec.inputs]
                prior_sources = {
                    i.field_key: (i.source_test_key or "").strip()
                    for i in rec.inputs
                    if (i.source_test_key or "").strip()
                }
                field_labels = {i.field_key: i.label for i in rec.inputs}
                line = substitute_and_format(
                    rec.expression,
                    inputs,
                    field_keys,
                    ans,
                    ctx=ctx,
                    prior_sources=prior_sources,
                    field_labels=field_labels,
                )
                if test_key == "protein" and line:
                    line = _protein_multiply_as_x(line)
                return [line] if line else []

        if test_key == "moisture":
            w1 = _input_num(inputs, "w1")
            w2 = _input_num(inputs, "w2")
            w = _input_num(inputs, "w")
            if None in (w1, w2, w) or w == 0:
                return []
            worked = (
                f"({_fmt_num(w1)} - {_fmt_num(w2)}) × 100 / {_fmt_num(w)} "
                f"= {_suffix_unit(ans, '%')}"
            )
            return [worked]

        if test_key in ("total_ash", "acid_insoluble_ash", "sulphated_ash"):
            w1 = _input_num(inputs, "w1")
            w2 = _input_num(inputs, "w2")
            w = _input_num(inputs, "w")
            moisture = _moisture_from(inputs, ctx)
            if None in (w1, w2, w) or w == 0 or moisture is None:
                return []
            wet = (w2 - w1) * 100.0 / w
            dry = wet * 100.0 / (100.0 - moisture) if (100.0 - moisture) != 0 else None
            wet_line = (
                f"({_fmt_num(w2)} - {_fmt_num(w1)}) × 100 / {_fmt_num(w)} "
                f"= {_suffix_unit(_fmt_num(wet, 2), '%')}"
            )
            dry_line = _format_worksheet_reading_line(
                f"{_fmt_num(wet, 2)} × 100 / (100 - {_fmt_num(moisture, 2)}) "
                f"= {_suffix_unit(ans or _fmt_num(dry, 2), '%')}"
            )
            return [wet_line, dry_line]

        if test_key == "extraneous_matter":
            w = _input_num(inputs, "w")
            w2 = _input_num(inputs, "w2_filter")
            w1 = _input_num(inputs, "w1_matter")
            moisture = _moisture_from(inputs, ctx)
            if None in (w, w1, w2) or w == 0 or moisture is None:
                return []
            wet = (w1 - w2) * 100.0 / w
            dry = wet * 100.0 / (100.0 - moisture) if (100.0 - moisture) != 0 else None
            wet_line = (
                f"({_fmt_num(w1)} - {_fmt_num(w2)}) × 100 / {_fmt_num(w)} "
                f"= {_suffix_unit(_fmt_num(wet, 2), '%')}"
            )
            dry_line = _format_worksheet_reading_line(
                f"{_fmt_num(wet, 2)} × 100 / (100 - {_fmt_num(moisture, 2)}) "
                f"= {_suffix_unit(ans or _fmt_num(dry, 2), '%')}"
            )
            return [wet_line, dry_line]

        if test_key == "invert_sugar":
            conc = _input_num(inputs, "sugar_conc")
            wt = _input_num(inputs, "sample_wt")
            br = _input_num(inputs, "br_invert")
            moisture = _moisture_from(inputs, ctx)
            if None in (conc, wt, br) or wt == 0 or br == 0:
                return []
            wet = conc * 250.0 * 100.0 / (wt * br)
            wet_line = (
                f"{_fmt_num(conc)} × 250 × 100 / ({_fmt_num(wt)} × {_fmt_num(br)}) "
                f"= {_fmt_num(wet, 2)}"
            )
            if moisture is None:
                return [wet_line] if not ans else [wet_line, f"= {ans} %"]
            dry = wet * 100.0 / (100.0 - moisture) if (100.0 - moisture) != 0 else None
            dry_line = (
                f"{_fmt_num(wet, 2)} × 100 / (100 - {_fmt_num(moisture, 2)}) "
                f"= {ans or _fmt_num(dry, 2)} %"
            )
            return [wet_line, dry_line]

        if test_key == "reducing_sugar":
            conc = _input_num(inputs, "sugar_conc")
            wt = _input_num(inputs, "sample_wt")
            br = _input_num(inputs, "br_reducing")
            moisture = _moisture_from(inputs, ctx)
            if None in (conc, wt, br) or wt == 0 or br == 0:
                return []
            wet = conc * 250.0 * 10.0 / (wt * br)
            wet_line = (
                f"{_fmt_num(conc)} × 250 × 10 / ({_fmt_num(wt)} × {_fmt_num(br)}) "
                f"= {_fmt_num(wet, 2)}"
            )
            if moisture is None:
                return [wet_line] if not ans else [wet_line, f"= {ans} %"]
            dry = wet * 100.0 / (100.0 - moisture) if (100.0 - moisture) != 0 else None
            dry_line = (
                f"{_fmt_num(wet, 2)} × 100 / (100 - {_fmt_num(moisture, 2)}) "
                f"= {ans or _fmt_num(dry, 2)} %"
            )
            return [wet_line, dry_line]

        if test_key == "sucrose":
            inv = ctx.get("invert_sugar")
            red = ctx.get("reducing_sugar")
            if inv is None:
                inv = _input_num(inputs, "invert_dry")
            if red is None:
                red = _input_num(inputs, "reducing_dry")
            if inv is None or red is None:
                return []
            return [
                (
                    f"({_fmt_num(inv, 2)} - {_fmt_num(red, 2)}) × 0.95 "
                    f"= {_suffix_unit(ans or _fmt_num((inv - red) * 0.95, 2), '%')}"
                )
            ]

        if test_key == "sulphur_dioxide":
            ug = _input_num(inputs, "ug_so4")
            wt = _input_num(inputs, "sample_wt")
            if None in (ug, wt) or wt == 0:
                return []
            return [
                f"({_fmt_num(ug)} × 10) / {_fmt_num(wt)} "
                f"= {_suffix_unit(ans, 'ppm')}"
            ]

        if test_key == "tds":
            w = _input_num(inputs, "w")
            w1 = _input_num(inputs, "w1")
            w2 = _input_num(inputs, "w2")
            if None in (w, w1, w2) or w == 0:
                return []
            return [
                f"({_fmt_num(w2)} - {_fmt_num(w1)}) × 1000 × 1000 / {_fmt_num(w)} = {ans}"
            ]

        if test_key == "chlorides":
            v3 = _input_num(inputs, "v3")
            v1 = _input_num(inputs, "v1")
            v2 = _input_num(inputs, "v2")
            n = _input_num(inputs, "n")
            if None in (v3, v1, v2, n) or v3 == 0:
                return []
            worked = (v1 - v2) * n * 35.45 * 1000.0 / v3
            return [
                f"({_fmt_num(v1)} - {_fmt_num(v2)}) × {_fmt_num(n)} × 35.45 × 1000 / "
                f"{_fmt_num(v3)} = {ans or _fmt_num(worked, 1)}"
            ]

        if test_key == "total_alkalinity":
            v = _input_num(inputs, "v")
            a = _input_num(inputs, "a")
            n = _input_num(inputs, "n")
            if None in (v, a, n) or v == 0:
                return []
            worked = a * n * 50000.0 / v
            return [f"{_fmt_num(a)} × {_fmt_num(n)} × 50000 / {_fmt_num(v)} = {ans or _fmt_num(worked, 1)}"]

        if test_key in ("total_hardness", "calcium_ca"):
            volume = _input_num(inputs, "volume")
            a = _input_num(inputs, "a")
            b = _input_num(inputs, "b")
            if None in (volume, a, b) or volume == 0:
                return []
            worked = a * b * 1000.0 / volume
            return [
                f"{_fmt_num(a)} × {_fmt_num(b)} × 1000 / {_fmt_num(volume)} = {ans or _fmt_num(worked, 1)}"
            ]

        if test_key == "calcium_caco3":
            volume = _input_num(inputs, "volume")
            a = _input_num(inputs, "a")
            c = _input_num(inputs, "c")
            if None in (volume, a, c) or volume == 0:
                return []
            worked = a * c * 1000.0 / volume
            return [
                f"{_fmt_num(a)} × {_fmt_num(c)} × 1000 / {_fmt_num(volume)} = {ans or _fmt_num(worked, 1)}"
            ]

        if test_key == "magnesium":
            hardness = ctx.get("total_hardness")
            calcium = ctx.get("calcium_caco3")
            if hardness is None:
                hardness = _input_num(inputs, "total_hardness")
            if calcium is None:
                calcium = _input_num(inputs, "calcium_caco3")
            if hardness is None or calcium is None:
                return []
            worked = (hardness - calcium) * 0.243
            return [
                f"({_fmt_num(hardness, 1)} - {_fmt_num(calcium, 1)}) × 0.243 "
                f"= {ans or _fmt_num(worked, 1)}"
            ]

        if test_key == "moisture":
            w1 = _input_num(inputs, "w1")
            w2 = _input_num(inputs, "w2")
            w = _input_num(inputs, "w")
            if None in (w1, w2, w) or w == 0:
                return []
            return [f"({_fmt_num(w1)} - {_fmt_num(w2)}) × 100 / {_fmt_num(w)} = {ans}"]

        if test_key == "total_ash_wet":
            w1 = _input_num(inputs, "w1")
            w2 = _input_num(inputs, "w2")
            w = _input_num(inputs, "w")
            if None in (w1, w2, w) or w == 0:
                return []
            return [f"({_fmt_num(w2)} - {_fmt_num(w1)}) × 100 / {_fmt_num(w)} = {ans}"]

        if test_key == "total_fat":
            w = _input_num(inputs, "w")
            w1 = _input_num(inputs, "w1")
            w2 = _input_num(inputs, "w2")
            if None in (w, w1, w2) or w == 0:
                return []
            return [f"({_fmt_num(w2)} - {_fmt_num(w1)}) × 100 / {_fmt_num(w)} = {ans}"]

        if test_key == "protein":
            from services.protocols.test_catalog import (
                PROTEIN_METHOD_MACHINE,
                protein_burette_difference,
                protein_formula_display,
                protein_method_from,
            )

            w = _input_num(inputs, "w")
            titrant = protein_titrant_from(inputs)
            method = protein_method_from(inputs)
            norm_key = protein_normality_key(titrant)
            n_titrant = _input_num(inputs, norm_key)
            br_blank = _input_num(inputs, "br_blank")
            br_sample = _input_num(inputs, "br_sample")
            n_factor = _input_num(inputs, "n_factor")
            if None in (w, n_titrant, br_blank, br_sample, n_factor) or w == 0:
                return []
            burette = protein_burette_difference(br_blank, br_sample, method)
            nitrogen = 0.014 * n_titrant * burette * 100.0 / w
            protein = nitrogen * n_factor
            norm_label = protein_normality_label(titrant)
            symbolic = protein_formula_display(titrant, method)
            if method == PROTEIN_METHOD_MACHINE:
                burette_text = f"({_fmt_num(br_sample)} - {_fmt_num(br_blank)})"
            else:
                burette_text = f"({_fmt_num(br_blank)} - {_fmt_num(br_sample)})"
            nitrogen_line = (
                f"{symbolic.split(';')[0].strip()}\n"
                f"0.014 × {_fmt_num(n_titrant)} (N({norm_label})) × "
                f"{burette_text} × 100 / {_fmt_num(w)} "
                f"= {_fmt_num(nitrogen, 2)}"
            )
            protein_line = (
                f"{_fmt_num(nitrogen, 2)} X {_fmt_num(n_factor)} "
                f"= {ans or _fmt_num(protein, 2)}"
            )
            return [nitrogen_line, protein_line]

        if test_key == "acid_insoluble_ash":
            w1 = _input_num(inputs, "w1")
            w2 = _input_num(inputs, "w2")
            w = _input_num(inputs, "w")
            moisture = ctx.get("moisture")
            if moisture is None:
                moisture = _input_num(inputs, "moisture_pct")
            if None in (w1, w2, w) or w == 0 or moisture is None:
                return []
            wet = (w2 - w1) * 100.0 / w
            dry = wet * 100.0 / (100.0 - moisture) if (100.0 - moisture) != 0 else None
            wet_line = (
                f"({_fmt_num(w2)} - {_fmt_num(w1)}) × 100 / {_fmt_num(w)} "
                f"= {_fmt_num(wet, 2)}"
            )
            dry_line = (
                f"{_fmt_num(wet, 2)} × 100 / (100 - {_fmt_num(moisture, 2)}) "
                f"= {ans or _fmt_num(dry, 2)}"
            )
            return [wet_line, dry_line]

        if test_key == "crude_fibre":
            w = _input_num(inputs, "w")
            w1 = _input_num(inputs, "w1")
            w2 = _input_num(inputs, "w2")
            if None in (w, w1, w2) or w == 0:
                return []
            return [f"({_fmt_num(w2)} - {_fmt_num(w1)}) × 100 / {_fmt_num(w)} = {ans}"]

        if test_key == "total_sugar":
            conc = _input_num(inputs, "sugar_conc")
            wt = _input_num(inputs, "sample_wt")
            br = _input_num(inputs, "br")
            moisture = ctx.get("moisture")
            if moisture is None:
                moisture = _input_num(inputs, "moisture_pct")
            if None in (conc, wt, br) or wt == 0 or br == 0 or moisture is None:
                return []
            wet = conc * 250.0 * 100.0 / (wt * br)
            dry = wet * 100.0 / (100.0 - moisture) if (100.0 - moisture) != 0 else None
            return [
                (
                    f"{_fmt_num(conc)} × 250 × 100 / ({_fmt_num(wt)} × {_fmt_num(br)}) "
                    f"= {_fmt_num(wet, 2)}; "
                    f"dry {_fmt_num(wet, 2)} × 100 / (100 - {_fmt_num(moisture, 2)}) "
                    f"= {ans or _fmt_num(dry, 2)}"
                )
            ]

        if test_key == "added_sugar":
            conc = _input_num(inputs, "sugar_conc")
            wt = _input_num(inputs, "sample_wt")
            br = _input_num(inputs, "br")
            moisture = ctx.get("moisture")
            if moisture is None:
                moisture = _input_num(inputs, "moisture_pct")
            invert_dry = _input_num(inputs, "total_sugar_dry")
            if invert_dry is None and ctx.get("total_sugar") is not None:
                invert_dry = float(ctx["total_sugar"])
            if (
                None in (conc, wt, br, moisture, invert_dry)
                or wt == 0
                or br == 0
                or (100.0 - moisture) == 0
            ):
                return []
            wet = conc * 250.0 * 10.0 / (wt * br)
            reducing = round(wet * 100.0 / (100.0 - moisture), 2)
            sucrose = round((float(invert_dry) - reducing) * 0.95, 2)
            return [
                (
                    f"{_fmt_num(conc)} × 250 × 10 / ({_fmt_num(wt)} × {_fmt_num(br)}) "
                    f"= {_fmt_num(wet, 2)}; "
                    f"dry {_fmt_num(wet, 2)} × 100 / (100 - {_fmt_num(moisture, 2)}) "
                    f"= {_fmt_num(reducing, 2)}"
                ),
                (
                    f"({_fmt_num(float(invert_dry), 2)} - {_fmt_num(reducing, 2)}) × 0.95 "
                    f"= {ans or _fmt_num(sucrose, 2)}"
                ),
            ]

        if test_key == "carbohydrate":
            moisture = ctx.get("moisture")
            protein = ctx.get("protein")
            fat = ctx.get("total_fat")
            ash = ctx.get("total_ash_wet")
            for key, val in (
                ("moisture_pct", moisture),
                ("protein_pct", protein),
                ("fat_pct", fat),
                ("ash_pct", ash),
            ):
                if val is None:
                    val = _input_num(inputs, key)
                if key == "moisture_pct":
                    moisture = val
                elif key == "protein_pct":
                    protein = val
                elif key == "fat_pct":
                    fat = val
                else:
                    ash = val
            if None in (moisture, protein, fat, ash):
                return []
            worked = 100.0 - moisture - protein - fat - ash
            return [
                f"100 - {_fmt_num(moisture, 2)} - {_fmt_num(protein, 2)} - "
                f"{_fmt_num(fat, 2)} - {_fmt_num(ash, 2)} "
                f"= {ans or _fmt_num(worked, 2)}"
            ]

        if test_key == "calories":
            protein = ctx.get("protein")
            carb = ctx.get("carbohydrate")
            fat = ctx.get("total_fat")
            if protein is None:
                protein = _input_num(inputs, "protein_pct")
            if carb is None:
                carb = _input_num(inputs, "carb_pct")
            if fat is None:
                fat = _input_num(inputs, "fat_pct")
            if None in (protein, carb, fat):
                return []
            worked = 4.0 * (protein + carb) + 9.0 * fat
            return [
                f"4×({_fmt_num(protein, 2)}+{_fmt_num(carb, 2)}) + 9×{_fmt_num(fat, 2)} "
                f"= {ans or _fmt_num(worked, 1)}"
            ]

        if test_key.startswith("custom_"):
            from services.custom_formulas import get_formula, load_custom_lab_tests
            from services.formula_eval import substitute_and_format

            test = load_custom_lab_tests().get(test_key)
            if test is None:
                return []
            formula_id = int(test_key.replace("custom_", ""))
            rec = get_formula(formula_id)
            if rec is None:
                return []
            field_keys = [i.field_key for i in rec.inputs]
            prior_sources = {
                i.field_key: (i.source_test_key or "").strip()
                for i in rec.inputs
                if (i.source_test_key or "").strip()
            }
            field_labels = {i.field_key: i.label for i in rec.inputs}
            line = substitute_and_format(
                rec.expression,
                inputs,
                field_keys,
                ans,
                ctx=ctx,
                prior_sources=prior_sources,
                field_labels=field_labels,
            )
            return [line] if line else []
    except (TypeError, ValueError, ZeroDivisionError):
        return []
    return []
def _clear_paragraph_drawings(paragraph) -> None:
    """Remove DrawingML / VML shapes from a header paragraph."""
    p = paragraph._p
    for tag in ("w:drawing", "w:pict"):
        for el in p.findall(".//" + qn(tag)):
            parent = el.getparent()
            if parent is not None:
                parent.remove(el)
def _clear_cell_drawings(cell) -> None:
    """Remove DrawingML / VML shapes from every paragraph in a table cell."""
    for paragraph in cell.paragraphs:
        _clear_paragraph_drawings(paragraph)
def _blank_director_approval(doc: Document) -> None:
    """
    Strip hardcoded director name/signature from protocol footers.

    Water / Basic Nutrition templates embed \"Dr. Surendra Nashikkar\" plus a
    signature image in the Approved-by footer. Leave the label blank for
    pen/sign at the client site.
    """
    markers = ("surendra", "nashikkar", "nashikar")

    def _blank_footer(footer) -> None:
        for table in footer.tables:
            for row in table.rows:
                for cell in row.cells:
                    lower = (cell.text or "").lower()
                    if any(m in lower for m in markers) or "director" in lower:
                        _clear_cell_drawings(cell)
                        _set_cell(cell, "")
            for row in table.rows:
                cell_texts = [(cell, (cell.text or "")) for cell in row.cells]
                row_lower = " ".join(t for _, t in cell_texts).lower()
                if "approved" not in row_lower and not any(
                    m in row_lower for m in markers
                ):
                    continue
                for cell, text in cell_texts:
                    lower = text.lower()
                    if "approved" in lower and not any(m in lower for m in markers):
                        _clear_cell_drawings(cell)
                        if "reviewed" in lower and "issued" not in lower:
                            _set_cell(cell, "Reviewed & Approved by:")
                        elif "reviewed" in lower and "issued" in lower:
                            _set_cell(cell, "Reviewed & Issued by:")
                        else:
                            _set_cell(cell, "Approved by:")
                        continue
                    if any(m in lower for m in markers) or "director" in lower:
                        _clear_cell_drawings(cell)
                        _set_cell(cell, "")
                        continue
                    if "prepared" not in lower and "reviewed" not in lower:
                        _clear_cell_drawings(cell)
                        if not any(
                            lab in lower for lab in ("prepared by", "reviewed")
                        ):
                            _set_cell(cell, "")
        for paragraph in footer.paragraphs:
            raw = paragraph.text or ""
            if any(m in raw.lower() for m in markers):
                _clear_paragraph_drawings(paragraph)
                _set_paragraph_text(paragraph, "")

    for section in doc.sections:
        _blank_footer(section.footer)
        if section.different_first_page_header_footer:
            _blank_footer(section.first_page_footer)
def _nutrition_footer_table_xml():
    """Clone the protocol reference approval footer table (Prepared / Reviewed / Approved)."""
    ref_path = _protocol_layout_reference_path()
    if not ref_path.exists():
        return None
    ref = Document(str(ref_path))
    if not ref.sections[0].footer.tables:
        return None
    return deepcopy(ref.sections[0].footer.tables[0]._tbl)
def _apply_standard_protocol_footer(doc: Document) -> None:
    """Replace all section footers with the Basic Nutrition approval table."""
    footer_tbl = _nutrition_footer_table_xml()
    if footer_tbl is None:
        return
    for section in doc.sections:
        footer_el = section.footer._element
        for child in list(footer_el):
            footer_el.remove(child)
        footer_el.append(deepcopy(footer_tbl))
def _is_body_signature_paragraph(text: str) -> bool:
    """True for template body signature lines (not footer approval rows)."""
    stripped = (text or "").strip()
    if not stripped:
        return False
    first = _strip_section_title_number(stripped.split("\n", 1)[0])
    lower = first.lower()
    if lower.startswith("analyzed by") or lower.startswith("analysed by"):
        return True
    if lower.startswith("checked by"):
        return True
    if "technical manager" in lower:
        return True
    if lower.startswith("dated signature"):
        return True
    if first.startswith("Name") and (
        "technical manager" in lower or len(stripped) <= 48
    ):
        return True
    return False
def _remove_body_signature_blocks(doc: Document) -> None:
    """Remove Analyzed By / Checked By body blocks from all protocol templates."""
    for paragraph in list(doc.paragraphs):
        if _is_body_signature_paragraph(paragraph.text or ""):
            _delete_paragraph(paragraph)
def _strip_water_body_signature_blocks(doc: Document) -> None:
    """Water protocols: approval lives in the footer only, not the body."""
    _remove_body_signature_blocks(doc)
def _signature_reference_layout() -> tuple[list[Any], int]:
    """Clone signature paragraph XML and line width from the nutrition template."""
    if not NUTRITION_TEMPLATE_PATH.exists():
        return [], 115
    ref = Document(str(NUTRITION_TEMPLATE_PATH))
    paras = [deepcopy(ref.paragraphs[i]._p) for i in (7, 8, 9)]
    width = len(ref.paragraphs[7].text or "") or 115
    return paras, width
def _two_column_signature_line(left: str, right: str, width: int) -> str:
    """Pad left/right columns to match the printed protocol signature block."""
    pad = max(2, width - len(left) - len(right))
    return f"{left}{' ' * pad}{right}"


WATER_SIGNATURE_RIGHT_TAB_TWIPS = 9000


def _apply_checked_by_signature_line(
    paragraph: Paragraph,
    left: str,
    right: str,
    *,
    tab_twips: int = WATER_SIGNATURE_RIGHT_TAB_TWIPS,
) -> None:
    """Put Checked By text on a right tab so a long analyst name cannot wrap it."""
    p_pr = paragraph._element.get_or_add_pPr()
    tabs = p_pr.find(qn("w:tabs"))
    if tabs is not None:
        p_pr.remove(tabs)
    tabs = OxmlElement("w:tabs")
    tab = OxmlElement("w:tab")
    tab.set(qn("w:val"), "right")
    tab.set(qn("w:pos"), str(int(tab_twips)))
    tabs.append(tab)
    p_pr.append(tabs)
    for child in list(paragraph._element):
        if child.tag.endswith("}r") or child.tag == "r":
            paragraph._element.remove(child)

    def _run(text: str | None = None, *, tab_char: bool = False):
        run = OxmlElement("w:r")
        if tab_char:
            run.append(OxmlElement("w:tab"))
        else:
            node = OxmlElement("w:t")
            node.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
            node.text = text or ""
            run.append(node)
        paragraph._element.append(run)

    _run(left or "")
    _run(tab_char=True)
    _run(right or "")
def _last_worksheet_body_element(doc: Document):
    """Return the body element for the last worksheet / appearance table."""
    last = None
    for child in doc.element.body:
        if not child.tag.endswith("tbl"):
            continue
        table = Table(child, doc)
        if _is_worksheet_table(table) or _is_appearance_only_table(table):
            last = child
    return last


def _last_food_protocol_body_anchor(doc: Document):
    """
    Last body element for food protocols: worksheets, paragraph-only nutrition
    sections (protein / carbohydrate / energy), and tail formula paragraphs.
    """
    seen_observation = False
    last = None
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
                last = child
            elif _is_nutrition_body_formula_paragraph(text):
                last = child
        elif child.tag.endswith("tbl") and seen_observation:
            table = Table(child, doc)
            if _is_summary_table(table) or _is_sample_info_table(table):
                continue
            if _is_repeat_protocol_header_table(table):
                continue
            if (
                _is_worksheet_table(table)
                or _is_appearance_only_table(table)
                or _is_uploaded_formula_layout_table(table)
            ):
                last = child
                for tail_para in _tail_formula_paragraphs_after_table(doc, child):
                    last = tail_para._element
    return last
def _clear_paragraph_tabs(paragraph: Paragraph) -> None:
    """Remove tab stops (dot leaders) from cloned signature paragraphs."""
    p_pr = paragraph._element.get_or_add_pPr()
    tabs = p_pr.find(qn("w:tabs"))
    if tabs is not None:
        p_pr.remove(tabs)
def _insert_blank_paragraph_after(doc: Document, after_el) -> Paragraph:
    """Insert an empty body paragraph after *after_el*."""
    new_p = OxmlElement("w:p")
    after_el.addnext(new_p)
    return Paragraph(new_p, doc)
def _insert_signature_paragraphs_after(
    doc: Document,
    after_el,
    para_xml_list: list[Any],
    texts: list[str],
) -> list[Paragraph]:
    """Insert cloned signature paragraphs after *after_el* and set line text."""
    inserted: list[Paragraph] = []
    current = after_el
    for para_xml, line_text in zip(para_xml_list, texts):
        new_el = deepcopy(para_xml)
        current.addnext(new_el)
        para = Paragraph(new_el, doc)
        _clear_paragraph_numbering(para)
        _clear_paragraph_tabs(para)
        _set_paragraph_text(para, line_text)
        inserted.append(para)
        current = new_el
    return inserted
def _clear_paragraph_keep_with_next(paragraph: Paragraph) -> None:
    p_pr = paragraph._element.get_or_add_pPr()
    keep = p_pr.find(qn("w:keepNext"))
    if keep is not None:
        p_pr.remove(keep)
def _keep_signature_lines_together(sig_paras: list[Paragraph]) -> None:
    """Chain signature lines only — do not glue them to the last worksheet."""
    if not sig_paras:
        return
    for para in sig_paras[:-1]:
        _set_paragraph_keep_with_next(para)
    _clear_paragraph_keep_with_next(sig_paras[-1])
def _nil_table_borders(table) -> None:
    """Remove visible borders so a layout table does not draw a box."""
    tbl_pr = _ensure_table_tbl_pr(table)
    style = tbl_pr.find(qn("w:tblStyle"))
    if style is not None:
        tbl_pr.remove(style)
    existing = tbl_pr.find(qn("w:tblBorders"))
    if existing is not None:
        tbl_pr.remove(existing)
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        element = OxmlElement(f"w:{edge}")
        element.set(qn("w:val"), "nil")
        element.set(qn("w:sz"), "0")
        element.set(qn("w:space"), "0")
        element.set(qn("w:color"), "auto")
        borders.append(element)
    tbl_pr.append(borders)
    layout = tbl_pr.find(qn("w:tblLayout"))
    if layout is None:
        layout = OxmlElement("w:tblLayout")
        tbl_pr.append(layout)
    layout.set(qn("w:type"), "fixed")
def _style_signature_paragraph(paragraph: Paragraph) -> None:
    """Single-spaced, left-aligned signature line with no gap above or below."""
    _clear_paragraph_tabs(paragraph)
    _clear_paragraph_numbering(paragraph)
    paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
    _set_paragraph_single_line_spacing(paragraph, before=0, after=0)
    name, size = TABLE_DATA_FONT
    for run in paragraph.runs:
        _apply_run_font(run, name, size)
def _fill_signature_cell(cell, text: str) -> None:
    _set_cell(cell, text)
    _set_cell_margins(cell, margin_twips=40)
    for para in cell.paragraphs:
        _style_signature_paragraph(para)
def _insert_end_signature_table(doc: Document, after_el, rows: list[tuple[str, str]]):
    """Borderless two-column block: analyst on the left, checker on the right."""
    table = doc.add_table(rows=len(rows), cols=2)
    tbl = table._tbl
    parent = tbl.getparent()
    if parent is not None:
        parent.remove(tbl)
    after_el.addnext(tbl)
    table = Table(tbl, doc)
    for index, (left, right) in enumerate(rows):
        row = table.rows[index]
        _clear_table_row_fixed_height(row)
        _set_row_cant_split(row)
        _fill_signature_cell(row.cells[0], left)
        _fill_signature_cell(row.cells[1], right)
    signature_paras: list[Paragraph] = []
    for row in table.rows:
        for cell in row.cells[:2]:
            for para in cell.paragraphs:
                if (para.text or "").strip():
                    signature_paras.append(para)
    _keep_observation_block_together(signature_paras)
    if table.rows:
        for cell in table.rows[-1].cells:
            for para in cell.paragraphs:
                _clear_paragraph_keep_with_next(para)
    _nil_table_borders(table)
    width, indent = _canonical_food_protocol_outer_frame()
    _set_table_equal_column_widths(
        table, width, enforce_printable_cap=False
    )
    _set_table_tbl_ind(table, indent)
    _make_table_inline(table)
    return table
def _is_end_signature_table(table) -> bool:
    """Body table whose first row is Analysed By | Checked By."""
    if not table.rows or len(table.rows[0].cells) < 2:
        return False
    left = (table.rows[0].cells[0].text or "").strip().lower()
    right = (table.rows[0].cells[1].text or "").strip().lower()
    return (
        left.startswith("analysed by") or left.startswith("analyzed by")
    ) and right.startswith("checked by")


def _remove_existing_end_signature_tables(doc: Document) -> None:
    """Drop a previous end-signature table so a second call does not duplicate it."""
    for table in list(doc.tables):
        if not _is_end_signature_table(table):
            continue
        prev = table._tbl.getprevious()
        if (
            prev is not None
            and prev.tag.endswith("p")
            and not _paragraph_has_page_break(prev)
        ):
            para = Paragraph(prev, doc)
            if not (para.text or "").strip():
                parent = prev.getparent()
                if parent is not None:
                    parent.remove(prev)
        _delete_table(table)


def _apply_protocol_end_signatures(
    doc: Document,
    sample: SampleRecord,
    header: ProtocolHeader,
) -> None:
    """
    End-of-protocol analyst / checker block.

    One short gap after the last worksheet, then a borderless two-column table.
    Left column is Analysed By; right column is Checked By, stacked on one edge.
    """
    _remove_body_signature_blocks(doc)
    _remove_existing_end_signature_tables(doc)

    analyst = _protocol_issued_to(sample, header)
    date_str = _analysis_date_display(header)
    rows = [
        ("Analysed By:", "Checked By:"),
        (analyst or "Name", "Technical Manager:"),
        (date_str or "Dated signature:", "Dated Signature:"),
    ]

    food_anchor = _last_food_protocol_body_anchor(doc)
    anchor = food_anchor if food_anchor is not None else _last_worksheet_body_element(doc)
    if anchor is None:
        anchor = doc.element.body[-1] if len(doc.element.body) else None
    if anchor is None:
        return

    insert_after = anchor
    next_el = insert_after.getnext()
    while next_el is not None and next_el.tag.endswith("p"):
        if _paragraph_blocks_signature_trim(next_el):
            break
        para = Paragraph(next_el, doc)
        if (para.text or "").strip():
            break
        to_remove = next_el
        next_el = next_el.getnext()
        parent = to_remove.getparent()
        if parent is not None:
            parent.remove(to_remove)

    gap = _insert_blank_paragraph_after(doc, insert_after)
    _set_paragraph_single_line_spacing(gap, before=0, after=60)
    _clear_paragraph_keep_with_next(gap)
    _insert_end_signature_table(doc, gap._element, rows)
def _consolidate_to_single_section(doc: Document) -> None:
    """Merge multi-section documents (Jaggery) into one continuous section."""
    body = doc.element.body
    for child in body:
        if not child.tag.endswith("p"):
            continue
        p_pr = child.find(qn("w:pPr"))
        if p_pr is None:
            continue
        sect_pr = p_pr.find(qn("w:sectPr"))
        if sect_pr is not None:
            p_pr.remove(sect_pr)
def _is_summary_table(table) -> bool:
    if not table.rows:
        return False
    hdr = " ".join((c.text or "").strip() for c in table.rows[0].cells).lower()
    has_sr = "sr" in hdr
    has_result = "result" in hdr
    has_name_col = any(
        token in hdr for token in ("parameter", "name of test")
    )
    has_method = "method" in hdr
    return has_sr and has_result and (has_name_col or has_method)
def _find_summary_table(doc: Document):
    for table in doc.tables:
        if _is_summary_table(table):
            return table
    return None
def _is_observation_heading(text: str) -> bool:
    return "observation table" in (text or "").strip().lower()
def _is_appearance_only_table(table) -> bool:
    if len(table.rows) != 1 or len(table.rows[0].cells) != 1:
        return False
    return "appearance" in (table.rows[0].cells[0].text or "").lower()
def _is_worksheet_section_start(doc: Document, element) -> bool:
    tag = element.tag.split("}")[-1]
    if tag == "p":
        text = (Paragraph(element, doc).text or "").strip()
        if not text or text == "Result Table:":
            return False
        if _is_observation_heading(text):
            return True
        first_line = text.split("\n", 1)[0].strip()
        return first_line.endswith(":")
    if tag == "tbl":
        table = Table(element, doc)
        if _is_worksheet_table(table) or _is_appearance_only_table(table):
            return True
    return False
def _insert_page_break_before(element) -> None:
    page_break_p = OxmlElement("w:p")
    run = OxmlElement("w:r")
    br = OxmlElement("w:br")
    br.set(qn("w:type"), "page")
    run.append(br)
    page_break_p.append(run)
    element.addprevious(page_break_p)
def _append_section_break_to_paragraph(paragraph_el) -> None:
    """End the current section and start the next on a new page."""
    for br in paragraph_el.findall(".//" + qn("w:br")):
        if br.get(qn("w:type")) == "page":
            parent = br.getparent()
            if parent is not None:
                parent.remove(br)
    p_pr = paragraph_el.find(qn("w:pPr"))
    if p_pr is None:
        p_pr = OxmlElement("w:pPr")
        paragraph_el.insert(0, p_pr)
    if p_pr.find(qn("w:sectPr")) is not None:
        return
    sect_pr = OxmlElement("w:sectPr")
    sect_type = OxmlElement("w:type")
    sect_type.set(qn("w:val"), "nextPage")
    sect_pr.append(sect_type)
    p_pr.append(sect_pr)
def _insert_section_break_before(element) -> None:
    """Start a new document section on a new page immediately before *element*."""
    prev = element.getprevious()
    if prev is not None and prev.tag.endswith("p"):
        if _paragraph_is_page_break_only(prev):
            _append_section_break_to_paragraph(prev)
            return
        text = "".join(
            (t.text or "")
            for t in prev.findall(".//" + qn("w:t"))
        ).strip()
        if not text:
            _append_section_break_to_paragraph(prev)
            return
    host = OxmlElement("w:p")
    _append_section_break_to_paragraph(host)
    element.addprevious(host)
def _clone_water_header_into_section(section) -> None:
    ref = _water_reference_document()
    if ref is None:
        return
    ref_sec = ref.sections[0]
    ref_hdr_part = ref_sec.header.part
    section.header.is_linked_to_previous = False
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
def _footer_has_water_protocol_table(footer) -> bool:
    for table in footer.tables:
        if _is_water_protocol_footer_table(table):
            return True
    return False
def _footer_has_water_textbox_approval(footer) -> bool:
    """15 Dec sheet: Prepared by / Approved by live in a footer text box."""
    xml = (footer._element.xml or "").lower()
    return "prepared by" in xml and "approved by" in xml
def _clone_water_footer_part(footer, ref_footer_el, ref_footer_part) -> None:
    footer.is_linked_to_previous = False
    ftr_el = footer._element
    for child in list(ftr_el):
        ftr_el.remove(child)
    ftr_map: dict[str, str] = {}
    for child in ref_footer_el:
        new_child = deepcopy(child)
        _remap_embedded_images(
            ref_footer_part, footer.part, new_child, ftr_map
        )
        ftr_el.append(new_child)
def _clone_water_footer_into_section(section) -> None:
    ref = _water_reference_document()
    if ref is None:
        return
    ref_sec = ref.sections[0]
    _clone_water_footer_part(
        section.footer, ref_sec.footer._element, ref_sec.footer.part
    )
    if section.different_first_page_header_footer:
        ref_first = ref_sec.first_page_footer
        if _footer_has_water_protocol_table(ref_first):
            _clone_water_footer_part(
                section.first_page_footer,
                ref_first._element,
                ref_first.part,
            )
        else:
            _clone_water_footer_part(
                section.first_page_footer,
                ref_sec.footer._element,
                ref_sec.footer.part,
            )
def _section_water_footers_complete(section) -> bool:
    def _part_complete(footer) -> bool:
        return _footer_has_water_protocol_table(
            footer
        ) or _footer_has_water_textbox_approval(footer)

    if not _part_complete(section.footer):
        return False
    if section.different_first_page_header_footer:
        if not _part_complete(section.first_page_footer):
            return False
    return True
def _ensure_water_protocol_footers(doc: Document) -> None:
    """Prepared/Reviewed footer with director signature on every section (all pages)."""
    if not doc.sections:
        return
    if len(doc.sections) == 1:
        if not _section_water_footers_complete(doc.sections[0]):
            _clone_water_footer_into_section(doc.sections[0])
        return
    if not _section_water_footers_complete(doc.sections[0]):
        _clone_water_footer_into_section(doc.sections[0])
    for section in doc.sections[1:]:
        section.footer.is_linked_to_previous = True
        if not _section_water_footers_complete(section):
            _clone_water_footer_into_section(section)
def _header_identity_table(section_header):
    """Protocol No row. Prefer the labeled table; else the last six-column table."""
    fallback = None
    for table in section_header.tables:
        if not table.rows or len(table.columns) < 6:
            continue
        fallback = table
        label = (table.rows[0].cells[0].text or "").strip().lower()
        if label.startswith("protocol"):
            return table
    return fallback
def _fill_water_header_identity_row(
    section_header,
    header: ProtocolHeader,
    *,
    issued_to: str,
) -> None:
    if not section_header.tables:
        return
    table = _header_identity_table(section_header)
    if table is None:
        return
    cells = table.rows[0].cells
    _set_cell(cells[1], header.protocol_no or "")
    _set_cell(cells[3], issued_to)
    _set_cell(cells[5], _protocol_issued_by_display(header.issued_by))
def _section_header_has_water_identity_table(section) -> bool:
    if not section.header.tables:
        return False
    table = section.header.tables[-1]
    return bool(table.rows) and len(table.columns) >= 6
def _ensure_water_protocol_section_headers(
    doc: Document,
    sample: SampleRecord,
    header: ProtocolHeader,
    *,
    has_micro: bool,
    micro_standalone: bool = False,
) -> None:
    """Fill letterhead Protocol No / Issued to / Issued by on every section (all pages)."""
    sections = doc.sections
    for si, section in enumerate(sections):
        if micro_standalone or (has_micro and si == len(sections) - 1):
            issued_to = _protocol_micro_analyst(sample, header)
        else:
            issued_to = _protocol_chemical_analyst(sample, header)
        section.header.is_linked_to_previous = False
        if not _section_header_has_water_identity_table(section):
            _clone_water_header_into_section(section)
        _fill_water_header_identity_row(
            section.header,
            header,
            issued_to=issued_to,
        )
        if section.different_first_page_header_footer:
            section.first_page_header.is_linked_to_previous = False
            _fill_water_header_identity_row(
                section.first_page_header,
                header,
                issued_to=issued_to,
            )
        _drop_empty_paragraphs_after_header_tables(section.header)
        if section.different_first_page_header_footer:
            _drop_empty_paragraphs_after_header_tables(section.first_page_header)
def _drop_empty_paragraphs_after_header_tables(section_header) -> None:
    """Keep one blank line under Protocol No. Drop any further empty paragraphs."""
    last_table = None
    for child in section_header._element:
        if child.tag == qn("w:tbl"):
            last_table = child
    if last_table is None:
        return
    element = last_table.getnext()
    kept_blank = False
    while element is not None:
        nxt = element.getnext()
        if element.tag == qn("w:p"):
            text = "".join(node.text or "" for node in element.iter(qn("w:t"))).strip()
            p_pr = element.find(qn("w:pPr"))
            keeps_section = p_pr is not None and p_pr.find(qn("w:sectPr")) is not None
            if not text and not keeps_section:
                if kept_blank:
                    parent = element.getparent()
                    if parent is not None:
                        parent.remove(element)
                else:
                    kept_blank = True
        element = nxt
def _ensure_water_micro_section_header(
    doc: Document,
    sample: SampleRecord,
    header: ProtocolHeader,
) -> None:
    """Micro section margins; identity filled in _ensure_water_protocol_section_headers."""
    if len(doc.sections) < 2:
        return
    micro_section = doc.sections[-1]
    if WATER_POTABILITY_MICRO_APPENDIX_PATH.exists():
        micro_ref = Document(str(WATER_POTABILITY_MICRO_APPENDIX_PATH))
        _copy_section_margins_from_reference(micro_section, micro_ref.sections[0])
    else:
        ref = _water_reference_document()
        if ref is not None:
            _copy_section_margins_from_reference(micro_section, ref.sections[0])
    _ensure_water_protocol_footers(doc)
def _insert_paragraph_before(doc: Document, before_el, text: str) -> Paragraph:
    new_p = OxmlElement("w:p")
    run = OxmlElement("w:r")
    text_el = OxmlElement("w:t")
    text_el.text = text
    run.append(text_el)
    new_p.append(run)
    before_el.addprevious(new_p)
    return Paragraph(new_p, doc)
def _ensure_observation_section_starts_page_2(doc: Document) -> None:
    """Keep page 1 for the result summary; start worksheets on page 2 (food paths)."""
    if _water_repeat_header_tables_in_order(doc):
        return
    summary = _find_summary_table(doc)
    if summary is None:
        return

    body = doc.element.body
    siblings = list(body)
    try:
        start_idx = siblings.index(summary._tbl) + 1
    except ValueError:
        return

    observation_el = None
    worksheet_el = None
    for child in siblings[start_idx:]:
        if child.tag.endswith("p"):
            text = (Paragraph(child, doc).text or "").strip()
            if not text:
                continue
            if _is_observation_heading(text):
                observation_el = child
                break
            if worksheet_el is None and _is_worksheet_section_start(doc, child):
                worksheet_el = child
        elif child.tag.endswith("tbl") and worksheet_el is None:
            if _is_worksheet_section_start(doc, child):
                worksheet_el = child

    if observation_el is None and worksheet_el is None:
        return

    if observation_el is None:
        assert worksheet_el is not None
        observation_el = _insert_paragraph_before(
            doc, worksheet_el, OBSERVATION_TABLE_HEADING
        )._element
    else:
        para = Paragraph(observation_el, doc)
        if (para.text or "").strip() != OBSERVATION_TABLE_HEADING:
            _set_paragraph_text(para, OBSERVATION_TABLE_HEADING)

    if observation_el.getprevious() is None or not _paragraph_has_page_break(
        observation_el.getprevious()
    ):
        _insert_page_break_before(observation_el)
def _paragraph_has_page_break(paragraph_el) -> bool:
    if paragraph_el is None or not paragraph_el.tag.endswith("p"):
        return False
    for br in paragraph_el.findall(".//" + qn("w:br")):
        if br.get(qn("w:type")) == "page":
            return True
    return False
def _paragraph_hosts_section_break(paragraph_el) -> bool:
    if paragraph_el is None or not paragraph_el.tag.endswith("p"):
        return False
    p_pr = paragraph_el.find(qn("w:pPr"))
    if p_pr is None:
        return False
    return p_pr.find(qn("w:sectPr")) is not None
def _paragraph_blocks_signature_trim(paragraph_el) -> bool:
    """Stop empty-paragraph trimming before signatures (keep section breaks, text, page breaks)."""
    if paragraph_el is None or not paragraph_el.tag.endswith("p"):
        return True
    if _paragraph_hosts_section_break(paragraph_el):
        return True
    text = "".join(
        (t.text or "") for t in paragraph_el.findall(".//" + qn("w:t"))
    ).strip()
    if text:
        return True
    return _paragraph_has_page_break(paragraph_el)
