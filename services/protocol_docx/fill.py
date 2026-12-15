"""Protocol DOCX part 8 (defs only; loaded into shared namespace)."""

def _fill_worksheet_formulas(
    doc: Document,
    sample: SampleRecord,
    by_key: dict[str, TestResultRow],
) -> None:
    """
    Overwrite worksheet formula rows with symbolic formula + worked line,
    and put the final answer in the % / result cell.
    """
    tables = list(doc.tables)
    keys = _keys_for_formulas(sample, by_key)
    if not keys:
        return

    ctx = _result_context(by_key)
    formulas_map = _worksheet_formulas_for(sample)
    is_water = normalize_category(sample.category) == CATEGORY_WATER
    is_food = _is_food_protocol(sample)
    food_bindings = (
        food_worksheet_bindings_for_sample(sample) if not is_water else {}
    )

    for test_key in keys:
        if test_key in NUTRITION_PARAGRAPH_FORMULA_TESTS:
            continue
        if test_key in _FOOD_SUGAR_READING_SKIP_KEYS:
            continue
        spec = formulas_map.get(test_key)
        res = by_key.get(test_key)
        if not spec or not res:
            continue
        try:
            from services.custom_formulas import resolve_lab_test

            test = resolve_lab_test(test_key, res.formula_id)
        except (KeyError, ValueError):
            continue

        if is_water:
            t_idx, row_indices = spec
            if t_idx >= len(tables):
                continue
            table = tables[t_idx]
        else:
            binding = food_bindings.get(test_key)
            if binding is None or not binding.formula_row_indices:
                continue
            table = resolve_food_worksheet_table(doc, binding, tables)
            if table is None:
                continue
            row_indices = list(binding.formula_row_indices)
        if res.formula_id is not None:
            display_formula = test.formula_display or ""
        elif test_key in FOOD_PARAGRAPH_FORMULA_TESTS or (
            test_key in FOOD_FORMULA_DISPLAY and test_key == "protein"
        ):
            display_formula = food_formula_display(test_key, res.inputs or {})
        elif test_key in FOOD_FORMULA_DISPLAY:
            display_formula = test.formula_display or food_formula_display(
                test_key, res.inputs or {}
            )
        else:
            display_formula = test.formula_display or ""
        lines = _formula_lines(display_formula)
        inputs = res.inputs or {}
        primary = primary_inputs(inputs)
        recalc = recalc_inputs(inputs)
        unit = (res.unit or "") or "%"

        column_sets: list[tuple[dict[str, Any], str, int]] = []
        primary_rv = (
            _computed_result_value(test, test_key, primary, ctx)
            if recalc
            else (res.result_value or "").strip()
        )
        column_sets.append((primary, primary_rv, 1))
        if recalc:
            column_sets.append(
                (recalc, (res.result_value or "").strip(), 2)
            )
        if is_water:
            column_sets = column_sets[:1]

        ref_table = None
        if is_water:
            ref_doc = _water_reference_document()
            if ref_doc is not None and t_idx < len(ref_doc.tables):
                ref_table = ref_doc.tables[t_idx]
                for ri in row_indices:
                    if ref_table is not None:
                        _replace_table_row_from_reference(table, ri, ref_table, ri)

        for work_inputs, result_value, reading_col in column_sets:
            worked = worked_formula_lines(
                test_key,
                work_inputs,
                ctx,
                result_value or "",
                formula_id=res.formula_id,
            )
            answer = _answer_from_value(result_value, unit)

            if is_water:
                if not row_indices:
                    continue
                final_ri = row_indices[-1]
                if final_ri >= len(table.rows):
                    continue
                worked_line = worked[0] if worked else ""
                for ri in row_indices[:-1]:
                    if ri < len(table.rows) and len(table.rows[ri].cells) > 2:
                        _set_cell(table.rows[ri].cells[2], "")
                _set_water_calculation_cell(
                    table.rows[final_ri],
                    worked_line,
                    answer,
                    unit,
                    skip_sr_description_split=(
                        test_key == "tds"
                        and final_ri in WATER_TDS_FORMULA_ROW_INDICES
                    ),
                )
                if test_key == "tds" and ref_table is not None:
                    reading_text = _cell_text(table.rows[final_ri].cells[2]).strip()
                    _restore_water_tds_formula_description_layout(
                        table,
                        ref_table,
                        reading_text=reading_text,
                    )
                continue

            for i, ri in enumerate(row_indices):
                if ri >= len(table.rows):
                    continue
                row = table.rows[ri]
                if not row.cells:
                    continue
                symbolic = _water_formula_symbolic_for_row(
                    i, row_indices, lines, display_formula, ref_table, ri
                )
                existing_desc = _cell_text(row.cells[0]).strip()
                if is_food:
                    overwrite = not existing_desc
                    ex_lower = existing_desc.lower()
                    if test_key == "crude_fibre" and (
                        "fat =" in ex_lower or "fat=" in ex_lower
                    ):
                        overwrite = True
                    if len(row_indices) > 1 and i == len(row_indices) - 1:
                        overwrite = True
                    if overwrite:
                        _set_cell(row.cells[0], symbolic)
                elif not is_water:
                    _set_cell(row.cells[0], symbolic)

                worked_line = worked[i] if i < len(worked) else ""
                is_final = len(row_indices) == 1 or i == len(row_indices) - 1

                _set_cell_no_wrap(row.cells[0])
                is_dual_first = len(row_indices) > 1 and i == 0
                reading_text = _formula_readings_text(
                    worked_line,
                    answer if is_final else "",
                    unit,
                    is_final_row=is_final,
                    is_dual_first_row=is_dual_first,
                )
                if reading_text:
                    _set_reading_cell(row, reading_col, reading_text)

        if is_water:
            _apply_water_formula_row_layout(table, row_indices)
            ref_doc = _water_reference_document()
            ref_table = None
            if ref_doc is not None and t_idx < len(ref_doc.tables):
                ref_table = ref_doc.tables[t_idx]
            _ensure_water_worksheet_table_grid(table, ref_table)
        elif len(row_indices) > 1:
            _chain_formula_rows_together(table, row_indices)
def _fill_jaggery_header_and_summary(
    tables,
    sample: SampleRecord,
    header: ProtocolHeader,
    by_key: dict[str, TestResultRow],
) -> None:
    # Table 0 — Protocol No | Sample Issued to | Sample Issued by
    if len(tables) >= 1:
        t0 = tables[0]
        cells = t0.rows[0].cells
        if len(cells) >= 6:
            _set_cell(cells[0], "Protocol No")
            _set_cell(cells[1], header.protocol_no or "")
            _set_cell(cells[2], "Sample Issued to")
            _set_cell(cells[3], header.issued_to or "")
            _set_cell(cells[5], header.issued_by or "")

    # Table 1 — Sample Name / Received On / Lab Code / Date of Analysis
    # Layout: Label | Value | Label | Value
    if len(tables) >= 2:
        t1 = tables[1]
        if len(t1.rows) >= 2 and len(t1.rows[0].cells) >= 4:
            _set_cell(t1.rows[0].cells[0], "Sample Name:")
            _set_cell(t1.rows[0].cells[1], sample.sample_name or "")
            _set_cell(t1.rows[0].cells[2], "Sample Received On:")
            _set_cell(t1.rows[0].cells[3], _fmt_date(header.sample_received_on))
            _set_cell(t1.rows[1].cells[0], "Lab Code No")
            _set_cell(
                t1.rows[1].cells[1],
                sample.lab_code or sample.sample_code or "",
            )
            _set_cell(t1.rows[1].cells[2], "Date of Analysis:")
            _set_cell(t1.rows[1].cells[3], _analysis_date_display(header))
def _fill_water_header_and_summary(
    tables,
    sample: SampleRecord,
    header: ProtocolHeader,
    by_key: dict[str, TestResultRow],
) -> None:
    if len(tables) >= 1:
        meta = tables[0]
        if len(meta.rows) >= 4 and len(meta.rows[0].cells) >= 8:
            _fill_water_eight_column_identity_table(meta, sample, header)
        elif len(meta.rows) >= 3 and len(meta.rows[0].cells) >= 6:
            _fill_water_meta_grid_table(meta, sample, header)
        elif len(meta.rows) >= 2 and len(meta.rows[0].cells) >= 4:
            _fill_water_compact_identity_table(meta, sample, header)
        elif len(meta.rows) >= 1 and len(meta.rows[0].cells) >= 7:
            if len(meta.rows) >= 4 and len(meta.rows[2].cells) >= 8:
                _fill_water_eight_column_identity_table(meta, sample, header)
            else:
                cells = meta.rows[0].cells
                _set_cell(cells[1], header.protocol_no or "")
                _set_cell(
                    cells[4],
                    _protocol_chemical_analyst(sample, header),
                )
                _fill_water_issued_by_cell(cells[5], header.issued_by)
        _normalize_water_page1_sample_table(table=meta)
def _insert_table_row_at(table, index: int):
    """Insert a shallow copy of the row at ``index`` (preserves column count)."""
    src = table.rows[index]._tr
    new_tr = deepcopy(src)
    table._tbl.insert(index, new_tr)
    return table.rows[index]
def _fill_nutrition_protocol_identity_row(table, header: ProtocolHeader) -> None:
    """Prepend protocol / issued-to / issued-by rows to the nutrition header table."""
    if not table.rows:
        return
    _insert_table_row_at(table, 0)
    _insert_table_row_at(table, 0)
    if len(table.rows[0].cells) >= 4:
        _set_cell(table.rows[0].cells[0], "Protocol No")
        _set_cell(table.rows[0].cells[1], header.protocol_no or "")
        _set_cell(table.rows[0].cells[2], "Sample Issued to")
        _set_cell(table.rows[0].cells[3], header.issued_to or "")
    if len(table.rows[1].cells) >= 2:
        _set_cell(table.rows[1].cells[0], "Sample Issued by")
        _set_cell(table.rows[1].cells[1], header.issued_by or "")
        if len(table.rows[1].cells) >= 4:
            _set_cell(table.rows[1].cells[2], "")
            _set_cell(table.rows[1].cells[3], "")
def _fill_nutrition_header_and_summary(
    tables,
    sample: SampleRecord,
    header: ProtocolHeader,
    by_key: dict[str, TestResultRow],
) -> None:
    if len(tables) >= 1 and len(tables[0].rows) >= 2:
        t0 = tables[0]
        _fill_nutrition_protocol_identity_row(t0, header)
        if len(t0.rows) >= 4 and len(t0.rows[2].cells) >= 4:
            _set_cell(t0.rows[2].cells[0], "Sample Name")
            _set_cell(t0.rows[2].cells[1], sample.sample_name or "")
            _set_cell(t0.rows[2].cells[2], "Sample Received on")
            _set_cell(t0.rows[2].cells[3], _fmt_date(header.sample_received_on))
            _set_cell(t0.rows[3].cells[0], "Lab Code")
            _set_cell(
                t0.rows[3].cells[1],
                sample.lab_code or sample.sample_code or "",
            )
            _set_cell(t0.rows[3].cells[2], "Date of Analysis")
            _set_cell(t0.rows[3].cells[3], _analysis_date_display(header))
WATER_MICRO_OBSERVATION_ROWS: list[tuple[str, str, str]] = [
    ("1", "water_total_coliform", "Total Coliform"),
    ("2", "water_e_coli", "E. coli"),
]
WATER_DIRECTOR_NAME = "Dr. Surendra Nashikkar"
WATER_DIRECTOR_ROLE = "Director"


def _fill_water_page1_value_cells(
    tables,
    sample: SampleRecord,
    header: ProtocolHeader,
) -> None:
    """Write sample/date values into table 0; leave label cells untouched."""
    if len(tables) < 1:
        return
    meta = tables[0]
    if len(meta.rows) < 2 or len(meta.rows[0].cells) < 2:
        return
    r0, r1 = meta.rows[0], meta.rows[1]
    _set_cell(r0.cells[1], sample.sample_name or "")
    if len(r0.cells) > 3:
        _set_cell(r0.cells[3], _fmt_date(header.sample_received_on))
    _set_cell(
        r1.cells[1],
        sample.lab_code or sample.sample_code or "",
    )
    if len(r1.cells) > 3:
        _set_cell(r1.cells[3], _analysis_date_display(header))


def _fill_water_micro_metadata_values(
    table,
    sample: SampleRecord,
    header: ProtocolHeader,
) -> None:
    if len(table.rows) < 2 or len(table.rows[0].cells) < 4:
        return
    r0, r1 = table.rows[0], table.rows[1]
    _set_cell(r0.cells[1], sample.sample_name or "")
    _set_cell(r0.cells[3], _fmt_date(header.sample_received_on))
    _set_cell(r1.cells[1], sample.lab_code or sample.sample_code or "")
    _set_cell(r1.cells[3], _analysis_date_display(header))


def _fill_water_micro_observation_inplace(
    table,
    by_key: dict[str, TestResultRow],
) -> None:
    """Fill Procedure/Result only; keep template row count and test names."""
    for row_idx, (_sr_no, test_key, _display_name) in enumerate(
        WATER_MICRO_OBSERVATION_ROWS, start=1
    ):
        if row_idx >= len(table.rows):
            break
        row = table.rows[row_idx]
        res = by_key.get(test_key)
        if not res:
            continue
        procedure = str((res.inputs or {}).get("procedure") or "").strip()
        result = str(res.result_value or "").strip()
        if not result:
            result = str((res.inputs or {}).get("result_obs") or "").strip()
        if len(row.cells) > 2 and procedure:
            if "\n" in procedure:
                _set_cell_multiline(row.cells[2], procedure)
            else:
                _set_cell(row.cells[2], procedure)
        if len(row.cells) > 3 and result:
            _set_cell(row.cells[3], result)


def _fill_water_section_headers_inplace(
    doc: Document,
    sample: SampleRecord,
    header: ProtocolHeader,
) -> None:
    has_micro = _water_sample_includes_micro(sample)
    sections = doc.sections
    for si, section in enumerate(sections):
        if has_micro and si == len(sections) - 1:
            issued_to = _protocol_micro_analyst(sample, header)
        else:
            issued_to = _protocol_chemical_analyst(sample, header)
        _fill_water_header_identity_row(
            section.header, header, issued_to=issued_to
        )
        if section.different_first_page_header_footer:
            _fill_water_header_identity_row(
                section.first_page_header,
                header,
                issued_to=issued_to,
            )


def _fill_water_footer_signature_inplace(doc: Document, *, analyst: str) -> None:
    """Fill Analyzed By / name / date when the template footer already has those lines."""
    analyst = (analyst or "").strip() or "Name"
    today = _protocol_signature_date_today()
    for section in doc.sections:
        footers = [section.footer]
        if section.different_first_page_header_footer:
            footers.append(section.first_page_footer)
        for footer in footers:
            if _footer_has_analyzed_by_block(footer):
                _fill_water_footer_signature_part(
                    footer, analyst=analyst, today=today
                )


def _fill_worksheet_formulas_water_inplace(
    doc: Document,
    sample: SampleRecord,
    by_key: dict[str, TestResultRow],
) -> None:
    """Put final calculated answers in Readings cells only; keep Description text."""
    tables = list(doc.tables)
    keys = _keys_for_formulas(sample, by_key)
    if not keys:
        return
    ctx = _result_context(by_key)
    formulas_map = _worksheet_formulas_for(sample)

    for test_key in keys:
        spec = formulas_map.get(test_key)
        try:
            test = get_test(test_key)
        except KeyError:
            continue
        res = by_key.get(test_key)
        if not spec or not res:
            continue
        t_idx, row_indices = spec
        if t_idx >= len(tables):
            continue
        table = tables[t_idx]
        if not row_indices:
            continue
        final_ri = row_indices[-1]
        if final_ri >= len(table.rows):
            continue
        unit = (res.unit or "") or "%"
        primary = primary_inputs(res.inputs or {})
        recalc = recalc_inputs(res.inputs or {})
        primary_rv = (
            _computed_result_value(test, test_key, primary, ctx)
            if recalc
            else (res.result_value or "").strip()
        )
        answer = _answer_from_value(primary_rv, unit)
        if not answer:
            continue
        row = table.rows[final_ri]
        if len(row.cells) > 2:
            _set_cell(row.cells[2], answer)


def fill_water_protocol_docx_bytes(
    sample: SampleRecord,
    header: ProtocolHeader,
    results: list[TestResultRow],
    generated_by: str = "",
    generated_at: str = "",
    include_water_micro: bool | None = None,
) -> bytes:
    """Water protocol: template fill + layout finalize (same as fill_protocol_docx_bytes)."""
    return fill_protocol_docx_bytes(
        sample,
        header,
        results,
        generated_by=generated_by,
        generated_at=generated_at,
        include_water_micro=include_water_micro,
    )


def append_protocol_disclaimer(doc: Document, header: ProtocolHeader) -> None:
    """Append analyst-editable disclaimer below the protocol body."""
    lines = format_protocol_disclaimer_paragraphs(header.protocol_disclaimer_text)
    if not lines:
        return
    for line in lines:
        para = doc.add_paragraph(line)
        is_title = line.strip().lower().startswith("disclaimer")
        if is_title:
            for run in para.runs:
                run.bold = True
        # 2 pt after each line; single spacing, no gap above.
        _set_paragraph_single_line_spacing(para, before=0, after=40)
def fill_protocol_docx_bytes(
    sample: SampleRecord,
    header: ProtocolHeader,
    results: list[TestResultRow],
    generated_by: str = "",
    generated_at: str = "",
    include_water_micro: bool | None = None,
) -> bytes:
    """
    Produce a filled protocol .docx for download.

    Water: reference/Water protocol updated_15_DEC_26.docx + value fill + _finalize_water_protocol_doc.
    Food/nutrition use the food layout builder below.
    PDF: generate_protocol_documents() in services/protocol_pdf.py.
    """
    is_water = normalize_category(sample.category) == CATEGORY_WATER
    header.issued_to = _protocol_issued_to(sample, header)

    template = _template_path(sample)
    if not template.exists():
        raise FileNotFoundError(f"Protocol template missing: {template}")

    doc = Document(io.BytesIO(template.read_bytes()))
    tables = doc.tables
    results, included = _filter_results_for_protocol(sample, results)
    by_key = {r.test_key: r for r in results}
    is_food = _is_food_protocol(sample)
    is_food_house_style = not is_water

    if is_water:
        _fill_water_header_and_summary(tables, sample, header, by_key)
    elif is_food:
        _fill_nutrition_header_and_summary(tables, sample, header, by_key)

    # Worksheet readings + formula / worked / answer (conducted tests only)
    _fill_worksheet_readings(doc, sample, by_key)
    _fill_worksheet_formulas(doc, sample, by_key)
    if is_food:
        tables_after = list(doc.tables)
        food_bindings = food_worksheet_bindings_for_sample(sample)
        keys_for_fill = _keys_for_formulas(sample, by_key) | {
            k for k in by_key if k in food_bindings
        }
        _fill_supplemental_worksheet_readings(
            doc, sample, by_key, food_bindings, tables_after, keys_for_fill
        )
        _fill_worksheet_result_cells(tables, by_key)

    conducted = included
    summary_rows = _summary_rows_for_protocol(sample, header, results, by_key)
    if is_water and len(tables) >= 2:
        _fill_water_summary_in_place(tables[1], by_key)
    elif is_food and len(tables) >= 2:
        _rebuild_summary_table(tables[1], summary_rows)

    if is_water:
        _remove_orphan_page_break_paragraphs(doc, drop_stray_empty_between_tables=True)
    elif is_food:
        _ensure_missing_worksheet_section_titles(doc, conducted)
        _promote_inline_worksheet_section_titles(doc, conducted)
        _prune_worksheet_tables(doc, FOOD_PRUNE_BLOCKS, conducted)
        _prune_food_paragraph_sections(doc, conducted)
        _remove_orphan_page_break_paragraphs(
            doc, drop_stray_empty_between_tables=True
        )

    if is_food_house_style:
        _remove_repeat_protocol_headers(doc)
    if not is_water:
        _consolidate_to_single_section(doc)
    letterhead_applied = False
    if is_food_house_style:
        _replace_page1_body_with_reference_layout(doc, sample, header)
        if normalize_report_format(sample.report_format) != REPORT_FORMAT_WITHOUT_LOGO:
            letterhead_applied = _apply_repeating_protocol_header(doc, header)
        if not letterhead_applied:
            _normalize_food_protocol_section_header_spacing(doc)
        summary = _find_summary_table(doc)
        if summary is not None:
            _rebuild_summary_table(summary, summary_rows)
    _fill_appearance_worksheet_block(doc, header, by_key)
    _clean_bare_unit_placeholders(doc)
    if is_food_house_style:
        _apply_reference_page_margins(doc)
    if is_food_house_style:
        _normalize_food_worksheet_headers(doc, sample)
    _keep_page1_block_together(doc)
    if not is_water:
        _ensure_observation_section_starts_page_2(doc)
    if is_food_house_style:
        _remove_body_signature_blocks(doc)
    if is_food:
        _fill_nutrition_paragraph_formulas(doc, by_key, _result_context(by_key))
    if not is_water:
        _renumber_worksheet_section_titles(doc, conducted)
        _tighten_food_observation_section_titles(doc)
        _enable_suppress_spacing_at_top_of_page(doc)
    if is_food_house_style:
        _apply_worksheet_page_layout(doc)
        _remove_orphan_page_break_paragraphs(
            doc, drop_stray_empty_between_tables=True
        )
        _remove_consecutive_page_break_paragraphs(doc)
    if is_food:
        _apply_nutrition_formula_paragraph_layout(doc, by_key)
    if is_food_house_style:
        _remove_food_worksheet_template_signatures(doc)
    if is_food_house_style:
        _normalize_food_protocol_table_widths(doc)
        _normalize_food_protocol_visual_layout(doc)
        _apply_standard_protocol_footer(doc)
        _normalize_food_protocol_footer_layout(doc)
    if is_food_house_style:
        _ensure_blank_line_before_result_table(doc, sample)
        _normalize_protocol_typography(doc, sample)
        _bold_protocol_test_names(doc)
        _right_align_food_worksheet_readings(doc)
    if not is_water and not is_food_house_style:
        _blank_director_approval(doc)
    if not is_water:
        _remove_existing_disclaimer_blocks(doc)
    _remove_trailing_empty_paragraphs(doc)
    if not is_water:
        _remove_orphan_breaks_before_end_blocks(doc)
    if is_water:
        _finalize_water_protocol_doc(
            doc,
            sample,
            header,
            by_key,
            generated_by=generated_by,
            generated_at=generated_at,
            include_water_micro=include_water_micro,
        )
    else:
        if is_food:
            from services.formula_layout_fill import apply_layouts_for_results

            apply_layouts_for_results(doc, sample, by_key, _result_context(by_key))
            _apply_observation_test_keep_together(doc)
            _apply_blank_line_after_observation_tests(doc)
            _apply_protocol_end_signatures(doc, sample, header)
            _apply_standard_protocol_footer(doc)
            _normalize_food_protocol_footer_layout(doc)
        _apply_protocol_table_borders(doc, water=False)
        append_protocol_disclaimer(doc, header)
        _bold_protocol_test_names(doc)

    if not is_water:
        from services.docx_layout import finalize_docx_document

        finalize_docx_document(doc, set_qsf=False)

    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()
def suggest_protocol_filename(sample: SampleRecord) -> str:
    safe = "".join(
        ch if ch.isalnum() or ch in "-_" else "_"
        for ch in (sample.sample_name or sample.sample_code or "sample")
    )
    return f"Protocol_{safe}_{sample.sample_code}.docx"
def unsaved_selected_test_names(
    sample: SampleRecord,
    results: list[TestResultRow],
) -> list[str]:
    """
    Catalog test names selected for the sample but missing a saved result.

    Used as a generate-time warning so worksheet Readings are not left blank.
    """
    from services.protocol_store import result_is_complete_for_protocol

    saved: set[str] = set()
    for row in results:
        if result_is_complete_for_protocol(row):
            saved.add(row.test_key)
    from services.protocols.test_catalog import catalog_keys_for_category, work_test_keys

    missing: list[str] = []
    required = work_test_keys(
        sample.selected_test_keys(),
        catalog_keys_for_category(sample.category),
    )
    for key in required:
        if key not in TEST_CATALOG:
            continue
        if key not in saved:
            missing.append(test_unsaved_display_name(key))
    return missing
