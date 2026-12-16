def _make_numbered_canvas_class(footer_drawer):
    """Two-pass canvas so every page can show ``page X of Y``."""

    class NumberedCanvas(rl_canvas.Canvas):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._saved_page_states: list[dict] = []

        def showPage(self):
            self._saved_page_states.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._saved_page_states)
            for page_num, state in enumerate(self._saved_page_states, 1):
                self.__dict__.update(state)
                footer_drawer(self, page_num, total)
                super().showPage()
            super().save()

    return NumberedCanvas
def _draw_report_pdf_footer(
    canvas,
    data: TestReportData,
    page: int,
    total: int,
    *,
    include_logo: bool,
    page_w: float,
    left: float,
    right: float,
) -> None:
    """Draw disclaimer, footer metadata (left), and page label (right) on each page."""
    canvas.saveState()
    disclaimer = format_disclaimer_footer_text(data.disclaimer_bullets)
    if disclaimer:
        canvas.setFont(FONT, 7)
        canvas.drawString(left, FOOTER_BASELINE_Y + 4 * mm, disclaimer[:240])
    canvas.setFont(FONT, 8)
    meta = format_report_footer_metadata(data.generated_by, data.generated_at)
    if meta:
        canvas.drawString(left, FOOTER_BASELINE_Y, meta)
    page_line = report_page_label(with_logo=include_logo, page=page, total=total)
    canvas.drawRightString(page_w - right, FOOTER_BASELINE_Y, page_line)
    canvas.restoreState()
def _build_report_story(
    data: TestReportData,
    styles: dict,
    usable: float,
    include_logo: bool,
) -> list:
    title_style = styles["title"]
    qsf_style = styles["qsf"]
    label_style = styles["label"]
    value_style = styles["value"]
    section_style = styles["section"]
    th_style = styles["th"]
    td_style = styles["td"]
    td_center = styles["td_center"]
    remark_style = styles["remark"]
    small = styles["small"]
    sign_style = styles["sign"]
    end_style = styles["end"]

    story: list = []
    story.extend(_letterhead_story(usable, include_logo))

    # ----- Header bar -----
    header_tbl = Table(
        [
            [
                _p("", value_style),
                _p("TEST REPORT", title_style),
                _p("QSF No -7.8.2", qsf_style),
            ]
        ],
        colWidths=[usable * 0.28, usable * 0.44, usable * 0.28],
    )
    header_tbl.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 1, BORDER),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(header_tbl)
    story.append(Spacer(1, 4))

    # ----- ULR / Date / Report No -----
    if include_logo:
        id_rows = [
            [_p(f"ULR No: {data.ulr_no}", small)],
            [
                _p(f"Date: {data.report_date or '--/--/----'}", small),
                _p(f"Report No: {data.report_no or '---/26/---/--/--'}", small),
            ],
        ]
        id_style = [
            ("SPAN", (0, 0), (1, 0)),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 1),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
            ("ALIGN", (1, 1), (1, 1), "RIGHT"),
        ]
    else:
        id_rows = [
            [
                _p(f"Date: {data.report_date or '--/--/----'}", small),
                _p(f"Report No: {data.report_no or '---/26/---/--/--'}", small),
            ],
        ]
        id_style = [
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 1),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
            ("ALIGN", (1, 0), (1, 0), "RIGHT"),
        ]
    id_tbl = Table(id_rows, colWidths=[usable * 0.5, usable * 0.5])
    id_tbl.setStyle(TableStyle(id_style))
    story.append(id_tbl)
    story.append(Spacer(1, 4))

    # ----- Sample / customer info (label | value | label | value) -----
    lw, vw, lw2, vw2 = metadata_col_widths(usable)

    def _pair(l1: str, v1: str, l2: str, v2: str) -> list:
        return [
            _p(l1, label_style),
            _p(v1, value_style),
            _p(l2, label_style),
            _p(v2, value_style),
        ]

    info_rows = [
        [
            _p("Customer Name & Address", label_style),
            _p(data.customer_name_address, value_style),
            _p("", value_style),
            _p("", value_style),
        ],
        _pair(
            "Customer Sample ID",
            data.customer_sample_id,
            "Batch No.",
            data.batch_no,
        ),
        _pair(
            "Lab Code",
            data.lab_code,
            "Date of Sample Receipt",
            data.date_of_sample_receipt,
        ),
        _pair(
            "Sample Name",
            data.sample_name,
            "Sample Drawn By",
            data.sample_drawn_by,
        ),
        _pair(
            "Condition Of Sample",
            data.condition_of_sample,
            "Test Performance Date",
            data.test_performance_date,
        ),
        _pair(
            "Tests processed",
            data.tests_processed,
            "Sample quantity",
            data.sample_quantity,
        ),
        [
            _p("Appearance", label_style),
            _p(data.appearance, value_style),
            _p("", value_style),
            _p("", value_style),
        ],
        _pair(
            "Date of Sampling",
            data.date_of_sampling,
            "Sampling Done by",
            data.sampling_done_by,
        ),
        _pair(
            "Location of sampling",
            data.location_of_sampling,
            "Sampling Method",
            data.sampling_method,
        ),
    ]

    info_tbl = Table(info_rows, colWidths=[lw, vw, lw2, vw2])
    info_tbl.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 1, BORDER),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 3),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ("SPAN", (1, 0), (3, 0)),  # customer name/address
                ("SPAN", (0, 6), (3, 6)),  # as per customer request
                ("SPAN", (1, 7), (3, 7)),  # appearance
            ]
        )
    )
    story.append(info_tbl)
    story.append(Spacer(1, 8))
    story.append(Paragraph("CHEMICAL TEST REPORT", section_style))

    # ----- Results table (5/35/15/25/20%) -----
    col_sr, col_name, col_result, col_spec, col_method = results_col_widths(usable)

    result_header = [
        _p("Sr. No", th_style),
        _p("Name of Test", th_style),
        _p("Result", th_style),
        _p(data.specs_header, th_style),
        _p("Method of Analysis", th_style),
    ]
    body = [result_header]
    for row in data.rows:
        body.append(
            [
                _p(str(row.sr_no), td_center),
                _p(row.test_name, td_style),
                _p(row.result, td_center),
                _p(row.specification, td_style),
                _p(row.method, td_style),
            ]
        )

    # Remark as final merged row spanning all five columns
    body.append(
        [
            _remark_paragraph(data.remark_text, remark_style),
            _p("", td_style),
            _p("", td_style),
            _p("", td_style),
            _p("", td_style),
        ]
    )

    results_tbl = Table(
        body,
        colWidths=[col_sr, col_name, col_result, col_spec, col_method],
        repeatRows=1,
    )
    last = len(body) - 1
    results_tbl.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 1, BORDER),
                ("INNERGRID", (0, 0), (-1, last - 1), 0.5, BORDER),
                ("LINEBELOW", (0, last - 1), (-1, last - 1), 0.5, BORDER),
                ("BOX", (0, last), (-1, last), 1, BORDER),
                ("SPAN", (0, last), (-1, last)),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BACKGROUND", (0, 0), (-1, 0), colors.Color(0.95, 0.95, 0.95)),
                ("LEFTPADDING", (0, 0), (-1, -1), 3),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    story.append(results_tbl)
    story.append(Spacer(1, 14))

    # ----- Signature block -----
    auth = (data.authorized_signatory or "xxx").strip()
    checked = (data.checked_by or "").strip()
    sign_left = (
        f"{auth}<br/>"
        "Director<br/>"
        "Authorized signatory"
    )
    sign_right = (
        f"Checked by: {checked}<br/>"
        f"For, {ORGANIZATION_NAME}"
        if checked
        else f"For, {ORGANIZATION_NAME}"
    )
    sign_tbl = Table(
        [
            [
                Paragraph(sign_left, sign_style),
                Paragraph(sign_right, sign_style),
            ]
        ],
        colWidths=[usable * 0.5, usable * 0.5],
    )
    sign_tbl.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    story.append(sign_tbl)
    story.append(Spacer(1, 12))

    story.append(Paragraph("End of Report", end_style))
    return story
