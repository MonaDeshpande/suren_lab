def _render_pdf(data: TestReportData, *, include_logo: bool = True) -> bytes:
    buffer = io.BytesIO()
    page_w, _page_h = A4
    left = right = PAGE_MARGIN
    usable = page_w - left - right

    def footer_drawer(canvas, page: int, total: int) -> None:
        _draw_report_pdf_footer(
            canvas,
            data,
            page,
            total,
            include_logo=include_logo,
            page_w=page_w,
            left=left,
            right=right,
        )

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=left,
        rightMargin=right,
        topMargin=PAGE_MARGIN,
        bottomMargin=PAGE_MARGIN,
        title="Test Report",
        author=ORGANIZATION_NAME,
        canvasmaker=_make_numbered_canvas_class(footer_drawer),
    )
    styles = _report_styles()
    story = _build_report_story(data, styles, usable, include_logo)
    doc.build(story)
    return buffer.getvalue()
@dataclass
class FinalReportOutput:
    """Generated final report artifacts (food = PDF; water/micro = DOCX + optional PDF)."""

    docx_bytes: bytes | None = None
    pdf_bytes: bytes | None = None
    docx_filename: str = ""
    pdf_filename: str = ""
    is_water: bool = False
    is_micro: bool = False
def generate_final_report(
    sample: SampleRecord,
    header: ProtocolHeader,
    results: list[TestResultRow],
    report_date: Optional[date] = None,
    generated_by: str = "",
    generated_at: str = "",
    condition_of_sample: str | None = None,
    tests_processed: str | None = None,
    customer_request: str | None = None,
    specification_by_test_name: dict[str, str] | None = None,
    *,
    water_opts: object | None = None,
    micro_opts: object | None = None,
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
    included_test_keys: set[str] | None = None,
) -> FinalReportOutput:
    """
    Route final report generation by sample category.

    Food samples use ReportLab PDF. Water and Micro samples use Word fillers.
    """
    cat = normalize_category(sample.category)
    if cat == CATEGORY_WATER:
        from services.test_report_water_docx import (
            WaterReportFillOptions,
            generate_water_test_report_pdf_bytes,
            suggest_water_test_report_filename,
        )

        opts = (
            water_opts
            if isinstance(water_opts, WaterReportFillOptions)
            else WaterReportFillOptions()
        )
        if generated_by:
            opts.generated_by = generated_by
        if generated_at:
            opts.generated_at = generated_at
        if condition_of_sample is not None:
            opts.condition_of_sample = condition_of_sample
        if report_date is not None:
            opts.report_date = report_date
        docx_bytes, pdf_bytes = generate_water_test_report_pdf_bytes(
            sample,
            header,
            results,
            opts=opts,
            included_test_keys=included_test_keys,
        )
        return FinalReportOutput(
            docx_bytes=docx_bytes,
            pdf_bytes=pdf_bytes,
            docx_filename=suggest_water_test_report_filename(sample, extension="docx"),
            pdf_filename=suggest_water_test_report_filename(sample, extension="pdf"),
            is_water=True,
        )

    if cat == CATEGORY_MICRO:
        from services.test_report_micro_docx import (
            MicroReportFillOptions,
            generate_micro_test_report_pdf_bytes,
            suggest_micro_test_report_filename,
        )

        opts = (
            micro_opts
            if isinstance(micro_opts, MicroReportFillOptions)
            else MicroReportFillOptions()
        )
        if generated_by:
            opts.generated_by = generated_by
        if generated_at:
            opts.generated_at = generated_at
        if condition_of_sample is not None:
            opts.condition_of_sample = condition_of_sample
        if report_date is not None:
            opts.report_date = report_date
        docx_bytes, pdf_bytes = generate_micro_test_report_pdf_bytes(
            sample,
            header,
            results,
            opts=opts,
            included_test_keys=included_test_keys,
        )
        return FinalReportOutput(
            docx_bytes=docx_bytes,
            pdf_bytes=pdf_bytes,
            docx_filename=suggest_micro_test_report_filename(sample, extension="docx"),
            pdf_filename=suggest_micro_test_report_filename(sample, extension="pdf"),
            is_micro=True,
        )

    # Food — Word template matching reference/Test Report Format (1).pdf
    from services.test_report_food_docx import (
        generate_food_test_report_pdf_bytes,
        suggest_food_test_report_docx_filename,
    )

    docx_bytes, pdf_bytes = generate_food_test_report_pdf_bytes(
        sample,
        header,
        results,
        report_date=report_date,
        generated_by=generated_by,
        generated_at=generated_at,
        condition_of_sample=condition_of_sample,
        tests_processed=tests_processed,
        customer_request=customer_request,
        specification_by_test_name=specification_by_test_name,
        ulr_no=ulr_no,
        location_of_sampling=location_of_sampling,
        sampling_method=sampling_method,
        authorized_signatory=authorized_signatory,
        checked_by=checked_by,
        remark_text=remark_text,
        disclaimer_bullets=disclaimer_bullets,
        customer_name_address=customer_name_address,
        customer_sample_id=customer_sample_id,
        batch_no=batch_no,
        lab_code=lab_code,
        included_test_keys=included_test_keys,
    )
    pdf_name = suggest_test_report_filename(sample)
    return FinalReportOutput(
        docx_bytes=docx_bytes,
        pdf_bytes=pdf_bytes or generate_test_report_pdf_bytes(
            sample,
            header,
            results,
            report_date=report_date,
            generated_by=generated_by,
            generated_at=generated_at,
            condition_of_sample=condition_of_sample,
            tests_processed=tests_processed,
            customer_request=customer_request,
            specification_by_test_name=specification_by_test_name,
            ulr_no=ulr_no,
            location_of_sampling=location_of_sampling,
            sampling_method=sampling_method,
            authorized_signatory=authorized_signatory,
            checked_by=checked_by,
            remark_text=remark_text,
            disclaimer_bullets=disclaimer_bullets,
            customer_name_address=customer_name_address,
            customer_sample_id=customer_sample_id,
            batch_no=batch_no,
            lab_code=lab_code,
            included_test_keys=included_test_keys,
        ),
        docx_filename=suggest_food_test_report_docx_filename(sample),
        pdf_filename=pdf_name,
        is_water=False,
    )
