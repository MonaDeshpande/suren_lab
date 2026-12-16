def generate_test_report_pdf_bytes(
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
) -> bytes:
    """Build the filled Test Report PDF bytes."""
    report_kwargs = {
        "report_date": report_date,
        "generated_by": generated_by,
        "generated_at": generated_at,
        "condition_of_sample": condition_of_sample,
        "tests_processed": tests_processed,
        "customer_request": customer_request,
        "specification_by_test_name": specification_by_test_name,
        "ulr_no": ulr_no,
        "location_of_sampling": location_of_sampling,
        "sampling_method": sampling_method,
        "authorized_signatory": authorized_signatory,
        "checked_by": checked_by,
        "remark_text": remark_text,
        "disclaimer_bullets": disclaimer_bullets,
        "customer_name_address": customer_name_address,
        "customer_sample_id": customer_sample_id,
        "batch_no": batch_no,
        "lab_code": lab_code,
    }
    from services.samples import restrict_report_keys

    fmt = normalize_report_format(sample.report_format)
    if fmt == REPORT_FORMAT_BOTH:
        sections: list[tuple[TestReportData, bool]] = []
        logo_keys = restrict_report_keys(logo_test_keys(sample), included_test_keys)
        no_logo_keys = restrict_report_keys(
            no_logo_test_keys(sample), included_test_keys
        )
        if logo_keys:
            sections.append(
                (
                    build_test_report_data(
                        sample,
                        header,
                        results,
                        row_filter=logo_keys,
                        with_logo=True,
                        **report_kwargs,
                    ),
                    True,
                )
            )
        if no_logo_keys:
            sections.append(
                (
                    build_test_report_data(
                        sample,
                        header,
                        results,
                        row_filter=no_logo_keys,
                        with_logo=False,
                        **report_kwargs,
                    ),
                    False,
                )
            )
        if not sections:
            data = build_test_report_data(
                sample,
                header,
                results,
                **report_kwargs,
            )
            return _render_pdf(data, include_logo=True)
        return _render_pdf_sections(sections)

    include_logo = fmt == REPORT_FORMAT_WITH_LOGO
    single_filter = None
    if included_test_keys is not None:
        single_filter = restrict_report_keys(
            report_keys_for_sample(sample), included_test_keys
        )
    data = build_test_report_data(
        sample,
        header,
        results,
        row_filter=single_filter,
        **report_kwargs,
    )
    return _render_pdf(data, include_logo=include_logo)
def _letterhead_story(usable: float, include_logo: bool) -> list:
    """Top letterhead band — logo or blank spacer matching reference layout."""
    story: list = []
    band = float(TEST_REPORT_LETTERHEAD_PT)
    if include_logo and LOGO_PATH.exists():
        logo_h = usable * (LOGO_HEIGHT_IN / LOGO_WIDTH_IN)
        logo = RLImage(str(LOGO_PATH), width=usable, height=logo_h)
        story.append(logo)
        pad = band - logo_h
        if pad > 2:
            story.append(Spacer(1, pad))
    else:
        story.append(Spacer(1, band))
    return story
def _render_pdf_sections(sections: list[tuple[TestReportData, bool]]) -> bytes:
    """Render one PDF with multiple report sections (e.g. logo + no-logo)."""
    if len(sections) == 1:
        return _render_pdf(sections[0][0], include_logo=sections[0][1])
    buffer = io.BytesIO()
    page_w, _page_h = A4
    left = right = PAGE_MARGIN
    usable = page_w - left - right

    def footer_drawer(canvas, page: int, total: int) -> None:
        section_idx = min(page - 1, len(sections) - 1)
        data, include_logo = sections[section_idx]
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
    story: list = []
    for idx, (data, include_logo) in enumerate(sections):
        if idx > 0:
            story.append(PageBreak())
        story.extend(_build_report_story(data, styles, usable, include_logo))

    doc.build(story)
    return buffer.getvalue()
