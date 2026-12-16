def build_test_report_data(
    sample: SampleRecord,
    header: ProtocolHeader,
    results: list[TestResultRow],
    report_date: Optional[date] = None,
    generated_by: str = "",
    generated_at: str = "",
    row_filter: Optional[set[str]] = None,
    condition_of_sample: str | None = None,
    tests_processed: str | None = None,
    customer_request: str | None = None,
    specification_by_test_name: dict[str, str] | None = None,
    with_logo: bool | None = None,
    ulr_no: str | None = None,
    location_of_sampling: str | None = None,
    sampling_method: str | None = None,
    authorized_signatory: str | None = None,
    checked_by: str | None = None,
    remark_text: str | None = None,
    disclaimer_bullets: list[str] | None = None,
    customer_name_address: str | None = None,
    customer_sample_id: str | None = None,
    batch_no: str | None = None,
    lab_code: str | None = None,
) -> TestReportData:
    """Collate client + protocol into Test Report fields."""
    results_by_key = {r.test_key: r for r in results}
    cat = normalize_category(sample.category)
    is_water = cat == CATEGORY_WATER
    is_nutrition = not is_water and _uses_nutrition_report(sample)
    chem_keys = _filter_fssai_report_keys(
        _report_keys(sample, row_filter=row_filter),
        sample,
    )
    from services.protocol_store import result_is_skipped

    skipped = {row.test_key for row in results if result_is_skipped(row)}
    chem_keys = [key for key in chem_keys if key not in skipped]

    if customer_name_address is not None:
        name_address = customer_name_address.strip()
    else:
        name_addr_parts = [sample.customer_name or ""]
        if (sample.customer_address or "").strip():
            name_addr_parts.append(sample.customer_address.strip())
        name_address = "\n".join(p for p in name_addr_parts if p)

    from services.sampling_labels import report_sample_drawn_by, report_sampling_done_by

    sampling_done = report_sampling_done_by(sample.sampling_by_lab)
    drawn_by = report_sample_drawn_by(
        getattr(sample, "sample_drawn_by", ""),
        sample.sampling_by_lab,
    )

    from services.samples import coalesce_report_field

    loc_sampling = coalesce_report_field(
        "--" if location_of_sampling is None else location_of_sampling,
        getattr(sample, "sampling_location", ""),
    )
    samp_method = coalesce_report_field(
        "--" if sampling_method is None else sampling_method,
        getattr(sample, "sampling_method", ""),
    )
    if sample.sampling_by_lab is True and samp_method == "--":
        samp_method = "Laboratory sampling"
    sampling_on = _fmt_date(getattr(sample, "sampling_date", None)) or "--"
    condition = (
        condition_of_sample.strip()
        if condition_of_sample is not None
        else ""
    )
    if not condition:
        condition = (getattr(sample, "verify_sample_condition", "") or "").strip()

    rows: list[TestReportRow] = []
    for i, key in enumerate(chem_keys, start=1):
        try:
            lab_test = get_test(key)
        except KeyError:
            continue
        saved = results_by_key.get(key)
        result_val = ""
        if saved and (saved.result_value or "").strip():
            from services.number_format import format_report_number

            result_val = format_report_number(saved.result_value.strip())
            if saved.unit and saved.unit not in result_val:
                result_val = f"{result_val} {saved.unit}".strip()
        method = (saved.method if saved and saved.method else lab_test.method) or ""
        if is_water or key not in FSSAI_SPECS:
            spec = ""
        else:
            spec = FSSAI_SPECS.get(key, "")
        rows.append(
            TestReportRow(
                sr_no=i,
                test_name=lab_test.name,
                result=result_val,
                specification=spec,
                method=method,
            )
        )

    if specification_by_test_name:
        for row in rows:
            if row.test_name in specification_by_test_name:
                row.specification = specification_by_test_name[row.test_name]

    rd = report_date or date.today()
    stamp_at = (generated_at or "").strip() or format_stamp_datetime()
    logo_flag = default_report_with_logo(sample) if with_logo is None else with_logo
    report_no = default_test_report_no(sample, with_logo=logo_flag)
    if is_water:
        remark = WATER_REMARK_TEXT
        specs_hdr = WATER_SPECS_HEADER
    elif is_nutrition:
        remark = NUTRITION_REMARK_TEXT
        specs_hdr = NUTRITION_SPECS_HEADER
    else:
        remark = REMARK_TEXT
        specs_hdr = SPECS_HEADER
    ulr = (ulr_no or "").strip()
    if not ulr:
        ulr = generate_ulr_no(
            lab_code_for_ulr(sample.lab_code, sample.sample_code)
        )
    from services.report_settings import (
        default_authorized_signatory,
        load_report_settings,
        signatory_role,
    )

    settings = load_report_settings()
    auth_name = (authorized_signatory or "").strip() or default_authorized_signatory(
        settings
    )
    check_name = (checked_by or "").strip() or default_checked_by_analysts(sample)
    auth_role = signatory_role(auth_name, settings) or "Director"
    check_role = "Analyst" if check_name else "Quality Manager"
    bullets = (
        list(disclaimer_bullets)
        if disclaimer_bullets
        else list(settings.disclaimer_bullets or DISCLAIMER_BULLETS)
    )
    if (remark_text or "").strip():
        final_remark = remark_text.strip()
    elif not is_water and not is_nutrition:
        final_remark = settings.default_remark_text or remark
    else:
        final_remark = remark
    if customer_sample_id is not None:
        sid = customer_sample_id.strip()
    else:
        sid = _default_report_customer_sample_id(sample, cat)
    if batch_no is not None:
        batch = batch_no.strip()
    else:
        batch = sample.batch_code or ""
    if lab_code is not None:
        lab = lab_code.strip()
    else:
        lab = _default_report_lab_code(sample)

    return TestReportData(
        customer_name_address=name_address,
        customer_sample_id=sid,
        batch_no=batch,
        lab_code=lab,
        date_of_sample_receipt=_fmt_date(header.sample_received_on),
        sample_name=sample.sample_name or "",
        sample_drawn_by=drawn_by,
        test_performance_date=format_analysis_date_range(
            header.date_of_analysis_from,
            header.date_of_analysis_to,
            legacy_single=header.date_of_analysis,
        ),
        condition_of_sample=condition,
        tests_processed=(
            tests_processed
            if tests_processed is not None
            else _default_tests_processed(sample, is_water=is_water)
        ),
        customer_request=(customer_request or "").strip() or DEFAULT_TESTS_PROCESSED,
        sample_quantity=sample.quantity or "",
        appearance=(header.appearance_text or "").strip() if not is_water else "",
        date_of_sampling=sampling_on,
        sampling_done_by=sampling_done,
        location_of_sampling=loc_sampling,
        sampling_method=samp_method,
        ulr_no=ulr,
        report_date=_fmt_date(rd),
        report_no=report_no,
        generated_by=(generated_by or "").strip(),
        generated_at=stamp_at,
        rows=rows,
        remark_text=final_remark,
        specs_header=specs_hdr,
        is_water=is_water,
        is_nutrition=is_nutrition,
        authorized_signatory=auth_name,
        checked_by=check_name,
        authorized_signatory_role=auth_role,
        checked_by_role=check_role,
        disclaimer_bullets=bullets,
    )
def suggest_test_report_filename(sample: SampleRecord) -> str:
    """Filesystem-safe download name."""

    def _safe(text: str) -> str:
        cleaned = "".join(
            ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in text
        )
        while "__" in cleaned:
            cleaned = cleaned.replace("__", "_")
        return cleaned.strip("_")

    name = _safe(sample.sample_name or "sample")[:40] or "sample"
    code = _safe(sample.sample_code or "")[:30]
    parts = ["TestReport", name]
    if code:
        parts.append(code)
    return "_".join(parts) + ".pdf"
