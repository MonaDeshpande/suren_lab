"""
services/test_report_pdf.py
---------------------------
Customer-facing Test Report PDF (QSF No -7.8.2).

Layout mirrors reference/Test Report Format (1).pdf via ReportLab (A4).
Fills client + protocol data; leaves unavailable metadata blank.
Chemical rows = only tests selected for the sample (excl. appearance).
"""
from __future__ import annotations
import io
import os
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Optional
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (
    Image as RLImage,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from services.branding import (
    LAB_SHORT_NAME,
    LOGO_HEIGHT_IN,
    LOGO_PATH,
    LOGO_WIDTH_IN,
    ORGANIZATION_NAME,
    TEST_REPORT_LETTERHEAD_PT,
)
from services.protocol_store import (
    ProtocolHeader,
    TestResultRow,
    format_analysis_date_range,
)
from services.protocols.test_catalog import (
    CATEGORY_FOOD,
    CATEGORY_MICRO,
    CATEGORY_WATER,
    TEST_CATALOG,
    catalog_keys_for_category,
    get_test,
    normalize_category,
)
from services.samples import (
    REPORT_FORMAT_BOTH,
    REPORT_FORMAT_WITH_LOGO,
    SampleRecord,
    default_report_with_logo,
    default_test_report_no,
    format_report_footer_metadata,
    logo_test_keys,
    no_logo_test_keys,
    normalize_report_format,
    report_keys_for_sample,
    report_page_label,
)
from services.audit import format_stamp_datetime
from services.ulr import generate_ulr_no, lab_code_for_ulr
BORDER = colors.black
FONT = "Helvetica"
FONT_BOLD = "Helvetica-Bold"
_FONTS_REGISTERED = False
PAGE_MARGIN = 15 * mm
FOOTER_BASELINE_Y = 10 * mm
METADATA_COL_FRACS = (0.20, 0.30, 0.20, 0.30)
RESULTS_COL_FRACS = (0.05, 0.35, 0.15, 0.25, 0.20)
def _register_report_fonts() -> None:
    """Load Cambria when available; fall back to Times on other hosts."""
    global FONT, FONT_BOLD, _FONTS_REGISTERED
    if _FONTS_REGISTERED:
        return
    _FONTS_REGISTERED = True
    windir = os.environ.get("WINDIR", r"C:\Windows")
    candidates = [
        Path(windir) / "Fonts" / "cambria.ttc",
        Path(windir) / "Fonts" / "cambriab.ttf",
        Path(windir) / "Fonts" / "Cambria.ttf",
        Path(windir) / "Fonts" / "Cambria Bold.ttf",
    ]
    regular = next((p for p in candidates if p.exists()), None)
    bold = Path(windir) / "Fonts" / "cambriab.ttf"
    if regular:
        try:
            pdfmetrics.registerFont(TTFont("Cambria", str(regular), subfontIndex=0))
            FONT = "Cambria"
        except Exception:
            FONT = "Times-Roman"
    else:
        FONT = "Times-Roman"
    if bold.exists():
        try:
            pdfmetrics.registerFont(TTFont("Cambria-Bold", str(bold)))
            FONT_BOLD = "Cambria-Bold"
        except Exception:
            FONT_BOLD = "Times-Bold"
    else:
        FONT_BOLD = "Times-Bold"
FSSAI_SPECS: dict[str, str] = {
    "moisture": "Not more than 7 %",
    "acid_insoluble_ash": "Not more than 0.5 % on dry wt. basis",
    "added_color": "Shall be Absent",
    "extraneous_matter": "Not more than 2.0 % on dry wt. basis",
    "invert_sugar": "Not less than 90 % on dry wt. basis",
    "reducing_sugar": "Not more than 20 %",
    "sucrose": "Not less than 70 % on dry wt. basis",
    "sulphated_ash": "Not more than 4.0 %",
    "sulphur_dioxide": "Not more than 50 mg/kg",
    # total_ash: blank — not in reference chemical table
}
SPECS_HEADER = (
    "Specifications FSSAI 2006, Rules & Regulations, "
    "Latest Amendments Up to 12/08/2025"
)
REMARK_TEXT = (
    "Remark: The sample given for analysis confirm to the specifications of "
    "FSSAI 2006, Rules and Regulations Latest Amendments Up to 12/08/2025 as per "
    "the above tests processed. The Results are pertaining to the sample sent "
    "for analysis only. The Specifications mentioned are per FSSAI standards "
    "applicable to the sample tested."
)
WATER_REMARK_TEXT = (
    "Remark: The results pertain to the water sample sent for analysis as stated "
    "above. Specifications are not listed unless provided by the customer."
)
NUTRITION_REMARK_TEXT = (
    "Remark: The results pertain to the food sample sent for analysis as stated "
    "above. Nutrition specifications are not listed unless provided by the customer."
)
WATER_SPECS_HEADER = "Specifications (as applicable)"
NUTRITION_SPECS_HEADER = "Specifications (as applicable)"
DEFAULT_TESTS_PROCESSED = "As per customer request"
def format_disclaimer_footer_text(bullets: list[str] | None) -> str:
    """Compact disclaimer string for per-page report footers."""
    parts = [str(b).strip() for b in (bullets or []) if str(b).strip()]
    if not parts:
        parts = list(DISCLAIMER_BULLETS)
    return "  |  ".join(parts)
DISCLAIMER_BULLETS = [
    "Sample submitted by the customer in their own container.",
    "Above analysis result is valid only for specific sample as stated above, "
    "without any bias to its source.",
    "We claim no responsibility for changes made in the report after dispatch "
    "e.g. Use of whitener or eraser.",
    "Above test report cannot be produced as legal evidence without our prior "
    "written permission.",
    "Sample stored for one week and test Report for one year from the date received.",
    "Duplicate copies of Report or Invoice will be charged extra.",
]
@dataclass
class TestReportRow:
    sr_no: int
    test_name: str
    result: str
    specification: str
    method: str
@dataclass
class TestReportData:
    """Mapped fields for one Test Report PDF."""

    customer_name_address: str = ""
    customer_sample_id: str = ""
    batch_no: str = ""
    mfg_date: str = ""
    exp_date: str = ""
    lab_code: str = ""
    date_of_sample_receipt: str = ""
    sample_name: str = ""
    sample_drawn_by: str = ""
    condition_of_sample: str = ""
    test_performance_date: str = ""
    tests_processed: str = ""
    sample_quantity: str = ""
    appearance: str = ""
    date_of_sampling: str = "--"
    sampling_done_by: str = ""
    location_of_sampling: str = "--"
    sampling_method: str = "--"
    ulr_no: str = ""
    report_date: str = ""
    report_no: str = ""
    generated_by: str = ""
    generated_at: str = ""
    rows: list[TestReportRow] = field(default_factory=list)
    remark_text: str = REMARK_TEXT
    specs_header: str = SPECS_HEADER
    is_water: bool = False
    is_nutrition: bool = False
    authorized_signatory: str = ""
    checked_by: str = ""
    authorized_signatory_role: str = ""
    checked_by_role: str = ""
    disclaimer_bullets: list[str] = field(default_factory=list)
def _fmt_date(d: Optional[date]) -> str:
    if d is None:
        return ""
    return d.strftime("%d/%m/%Y")
def _escape(text: str) -> str:
    return (
        (text or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
def _p(text: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(_escape(text).replace("\n", "<br/>"), style)
def _remark_paragraph(text: str, style: ParagraphStyle) -> Paragraph:
    """Render remark with bold label in the Name-of-Test column (reference layout)."""
    body = (text or "").strip()
    if body.lower().startswith("remark:"):
        body = body[7:].lstrip()
    html = f"<b>Remark:</b> {_escape(body)}"
    return Paragraph(html.replace("\n", "<br/>"), style)
def _uses_nutrition_report(sample: SampleRecord) -> bool:
    """Food uses one report remark/spec path; package_type is CTR metadata only."""
    _ = sample
    return False
def _filter_fssai_report_keys(
    chem_keys: list[str],
    sample: SampleRecord,
) -> list[str]:
    """Include all selected food catalog keys regardless of CTR Parameters label."""
    _ = sample
    return chem_keys
def _report_keys(
    sample: SampleRecord,
    row_filter: Optional[set[str]] = None,
) -> list[str]:
    """Selected catalog keys in category order (food excludes appearance)."""
    chem_keys = report_keys_for_sample(sample)
    if row_filter is not None:
        chem_keys = [k for k in chem_keys if k in row_filter]
    return chem_keys
def _default_report_customer_sample_id(sample: SampleRecord, cat: str) -> str:
    from services.reviewer_report_defaults import default_customer_sample_id_for_report

    if cat == CATEGORY_FOOD:
        return default_customer_sample_id_for_report(sample)
    return (sample.parameters or "").strip() or (sample.sample_name or "")
def _default_report_lab_code(sample: SampleRecord) -> str:
    from services.reviewer_report_defaults import default_lab_code_for_report

    return default_lab_code_for_report(sample)


def _default_tests_processed(
    sample: SampleRecord,
    *,
    is_water: bool,
) -> str:
    """CTR Parameters (e.g. FSSAI) on reports; water uses parameters or Drinking Water."""
    from services.test_packages import ctr_parameters_label_for_sample

    label = ctr_parameters_label_for_sample(
        parameters=sample.parameters,
        package_type=sample.package_type,
    )
    if is_water:
        return label or "Drinking Water"
    return label or DEFAULT_TESTS_PROCESSED
def default_checked_by_analysts(sample: SampleRecord) -> str:
    """Full name(s) of assigned analyst(s) for the final report Checked by block."""
    cat = normalize_category(sample.category)
    if cat == CATEGORY_WATER:
        names: list[str] = []
        if (sample.assigned_analyst_name or "").strip():
            names.append(sample.assigned_analyst_name.strip())
        if (sample.assigned_micro_analyst_name or "").strip():
            micro = sample.assigned_micro_analyst_name.strip()
            if micro not in names:
                names.append(micro)
        return "\n".join(names)
    if cat == CATEGORY_MICRO:
        return (sample.assigned_micro_analyst_name or "").strip()
    return (sample.assigned_analyst_name or "").strip()
