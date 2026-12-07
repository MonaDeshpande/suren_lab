def _report_styles() -> dict:
    _register_report_fonts()
    styles = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "TRTitle",
            parent=styles["Normal"],
            fontName=FONT_BOLD,
            fontSize=16,
            alignment=TA_CENTER,
            leading=18,
        ),
        "qsf": ParagraphStyle(
            "TRQsf",
            parent=styles["Normal"],
            fontName=FONT_BOLD,
            fontSize=10,
            alignment=TA_CENTER,
            leading=12,
        ),
        "label": ParagraphStyle(
            "TRLabel",
            parent=styles["Normal"],
            fontName=FONT_BOLD,
            fontSize=10,
            leading=12,
            alignment=TA_LEFT,
        ),
        "value": ParagraphStyle(
            "TRValue",
            parent=styles["Normal"],
            fontName=FONT,
            fontSize=10,
            leading=12,
            alignment=TA_LEFT,
        ),
        "section": ParagraphStyle(
            "TRSection",
            parent=styles["Normal"],
            fontName=FONT_BOLD,
            fontSize=14,
            alignment=TA_CENTER,
            leading=13,
            spaceBefore=6,
            spaceAfter=4,
        ),
        "th": ParagraphStyle(
            "TRTh",
            parent=styles["Normal"],
            fontName=FONT_BOLD,
            fontSize=7,
            leading=9,
            alignment=TA_CENTER,
        ),
        "td": ParagraphStyle(
            "TRTd",
            parent=styles["Normal"],
            fontName=FONT,
            fontSize=10,
            leading=12,
            alignment=TA_LEFT,
        ),
        "td_center": ParagraphStyle(
            "TRTdC",
            parent=styles["Normal"],
            fontName=FONT,
            fontSize=10,
            leading=12,
            alignment=TA_CENTER,
        ),
        "remark": ParagraphStyle(
            "TRRemark",
            parent=styles["Normal"],
            fontName=FONT,
            fontSize=10,
            leading=12,
            alignment=TA_LEFT,
        ),
        "small": ParagraphStyle(
            "TRSmall",
            parent=styles["Normal"],
            fontName=FONT,
            fontSize=8,
            leading=10,
            alignment=TA_LEFT,
        ),
        "sign": ParagraphStyle(
            "TRSign",
            parent=styles["Normal"],
            fontName=FONT,
            fontSize=10,
            leading=12,
            alignment=TA_LEFT,
        ),
        "end": ParagraphStyle(
            "TREnd",
            parent=styles["Normal"],
            fontName=FONT_BOLD,
            fontSize=9,
            alignment=TA_CENTER,
            leading=11,
        ),
    }
def metadata_col_widths(usable: float) -> list[float]:
    """Four-column metadata grid: label/value pairs at 20/30/20/30%."""
    return [usable * frac for frac in METADATA_COL_FRACS]
def results_col_widths(usable: float) -> list[float]:
    """Five-column results table: Sr/Name/Result/Specs/Method."""
    return [usable * frac for frac in RESULTS_COL_FRACS]
