"""
services/document_templates.py
------------------------------
Client-editable Word template paths under reference/.

Four header/footer formats (designed in Word at the client site):

  1. CTR          — body: Customer Test Request form LLP.docx;
                    header only: CTR_template.docx (cloned onto filled body)
  2. Protocol     — header/footer reference: protocol.docx (source layout also kept as protocol_1.docx)
  3. Final report — with-logo template per category
  4. Final report — without-logo template per category (separate .docx file)

Replace or edit these files on the client PC; restart Streamlit to pick up changes.
"""

from __future__ import annotations

import logging
from pathlib import Path

from services.protocols.test_catalog import (
    CATEGORY_MICRO,
    CATEGORY_WATER,
    normalize_category,
)

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REFERENCE = PROJECT_ROOT / "reference"
# Editable Word layouts live outside the project so they can change after the app folder is locked.
STANDARDS_DIR = Path(r"E:\Standards")


def standards_reference_path(filename: str) -> Path:
    """Path of a reference Word file in the Standards folder."""
    safe = Path(filename or "reference.docx").name
    if not safe.lower().endswith(".docx"):
        raise ValueError("The reference file must be a Word .docx file.")
    return STANDARDS_DIR / safe


def write_standards_reference(filename: str, data: bytes) -> Path:
    """Save a yellow-highlight reference where it can be edited outside the project."""
    dest = standards_reference_path(filename)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return dest


def read_standards_reference(filename: str) -> bytes | None:
    """Return the Standards copy when the user has saved or edited that file."""
    try:
        path = standards_reference_path(filename)
    except ValueError:
        return None
    if not path.is_file():
        return None
    return path.read_bytes()

# --- Format 1: CTR ---
CTR_FORM_BODY_PATH = REFERENCE / "Customer Test Request form LLP.docx"
CTR_LETTERHEAD_PATH = REFERENCE / "CTR_template.docx"
REVIEW_REQUEST_FORM_PATH = REFERENCE / "Review of Request_formatted.docx"
# Backward-compatible alias (body template for form tables)
CTR_TEMPLATE_PATH = CTR_FORM_BODY_PATH

# --- Format 2: Protocol (client copies the same header/footer into each file) ---
PROTOCOL_HEADER_FOOTER_PATH = REFERENCE / "protocol.docx"
PROTOCOL_LETTERHEAD_LOGO_PATH = REFERENCE / "surendra_lab_logo.png"
JAGGERY_PROTOCOL_PATH = REFERENCE / "Jaggery Protocol LLP.docx"
NUTRITION_PROTOCOL_PATH = REFERENCE / "Basic Nutrition Protocol 2026.docx"
# Read-only layout master for water protocols (filled in memory; not modified on save).
WATER_PROTOCOL_PATH = REFERENCE / "Water protocol updated_15_DEC_26.docx"
MICRO_PROTOCOL_LAYOUT_PATH = REFERENCE / "Micro Protocol_template.docx"
# Legacy full-body file (unused when layout template exists; fill-in-place uses layout only).
MICRO_PROTOCOL_LEGACY_BODY_PATH = REFERENCE / "Micro Protocol.docx"

if MICRO_PROTOCOL_LAYOUT_PATH.exists():
    MICRO_PROTOCOL_PATH = MICRO_PROTOCOL_LAYOUT_PATH
elif MICRO_PROTOCOL_LEGACY_BODY_PATH.exists():
    logger.warning(
        "Micro protocol layout template missing: %s — using legacy body file %s.",
        MICRO_PROTOCOL_LAYOUT_PATH,
        MICRO_PROTOCOL_LEGACY_BODY_PATH,
    )
    MICRO_PROTOCOL_PATH = MICRO_PROTOCOL_LEGACY_BODY_PATH
else:
    MICRO_PROTOCOL_PATH = MICRO_PROTOCOL_LAYOUT_PATH

# --- Final report header/footer (shared across food, water, micro) ---
FINAL_REPORT_HEADER_FOOTER_PATH = REFERENCE / "final_report_header_footer_template.docx"

# --- Formats 3 & 4: Final test reports (with logo / without logo) ---
# Jaggery chemical report is the food master. The previous two-page file stays
# on disk when Word has it open, and is not used while this copy exists.
FOOD_JAGGERY_REPORT_PATH = REFERENCE / "Food_Final_Report_Jaggery.docx"
FOOD_FINAL_REPORT_TEMPLATE_PATH = (
    FOOD_JAGGERY_REPORT_PATH
    if FOOD_JAGGERY_REPORT_PATH.exists()
    else REFERENCE / "Food_Final_Report_Template.docx"
)
# Legacy split templates (superseded when Food_Final_Report_Template.docx exists).
FOOD_REPORT_WITH_LOGO_PATH = REFERENCE / "Test Report Format.docx"
FOOD_REPORT_WITHOUT_LOGO_PATH = REFERENCE / "Test Report Format (no logo).docx"

WATER_FINAL_REPORT_TEMPLATE_PATH = REFERENCE / "Water test report Blank_final_ref.docx"
WATER_REPORT_WITH_LOGO_PATH = REFERENCE / "Water test report.docx"
WATER_REPORT_WITHOUT_LOGO_PATH = REFERENCE / "Water test report (no logo).docx"

MICRO_FINAL_REPORT_TEMPLATE_PATH = REFERENCE / "Micro reference customised.docx"
MICRO_REPORT_WITH_LOGO_PATH = REFERENCE / "Micro Test Report.docx"
MICRO_REPORT_WITHOUT_LOGO_PATH = REFERENCE / "Micro Test Report (no logo).docx"

# Backward-compatible alias — prefer unified food final report template.
if FOOD_FINAL_REPORT_TEMPLATE_PATH.exists():
    FOOD_REPORT_TEMPLATE_PATH = FOOD_FINAL_REPORT_TEMPLATE_PATH
else:
    FOOD_REPORT_TEMPLATE_PATH = FOOD_REPORT_WITH_LOGO_PATH


def food_final_report_template_path() -> Path:
    """Word master for food chemical final reports (jaggery layout, one page)."""
    if FOOD_JAGGERY_REPORT_PATH.exists():
        return FOOD_JAGGERY_REPORT_PATH
    if FOOD_FINAL_REPORT_TEMPLATE_PATH.exists():
        return FOOD_FINAL_REPORT_TEMPLATE_PATH
    return FOOD_REPORT_WITH_LOGO_PATH


def micro_final_report_template_path() -> Path:
    """Single Word master for micro final test reports (layout fixed in template)."""
    if MICRO_FINAL_REPORT_TEMPLATE_PATH.exists():
        return MICRO_FINAL_REPORT_TEMPLATE_PATH
    return MICRO_REPORT_WITH_LOGO_PATH


def water_final_report_template_path() -> Path:
    """Word master used for every water final test report."""
    return WATER_FINAL_REPORT_TEMPLATE_PATH


WATER_REPORT_TEMPLATE_PATH = water_final_report_template_path()
MICRO_REPORT_TEMPLATE_PATH = micro_final_report_template_path()


def final_report_template_path(category: str, *, with_logo: bool) -> Path:
    """
    Return the Word template for a final test report section.

    When *with_logo* is False and the without-logo file is missing, falls back
    to the with-logo template and logs a warning (client should add the file).
    """
    cat = normalize_category(category)
    if cat == CATEGORY_WATER:
        unified = water_final_report_template_path()
        if unified == WATER_FINAL_REPORT_TEMPLATE_PATH:
            return unified
        with_path = WATER_REPORT_WITH_LOGO_PATH
        without_path = WATER_REPORT_WITHOUT_LOGO_PATH
    elif cat == CATEGORY_MICRO:
        unified = micro_final_report_template_path()
        if unified == MICRO_FINAL_REPORT_TEMPLATE_PATH:
            return unified
        with_path = MICRO_REPORT_WITH_LOGO_PATH
        without_path = MICRO_REPORT_WITHOUT_LOGO_PATH
    else:
        unified = food_final_report_template_path()
        if unified == FOOD_FINAL_REPORT_TEMPLATE_PATH:
            return unified
        with_path = FOOD_REPORT_WITH_LOGO_PATH
        without_path = FOOD_REPORT_WITHOUT_LOGO_PATH

    if with_logo:
        return with_path

    if without_path.exists():
        return without_path

    logger.warning(
        "Without-logo final report template missing: %s — using with-logo template. "
        "Add a separate (no logo).docx at the client site for a different header/footer.",
        without_path,
    )
    return with_path


def client_template_manifest() -> list[dict[str, str]]:
    """Human-readable list of client-editable template files."""
    return [
        {"format": "CTR (form body)", "role": "body", "path": str(CTR_FORM_BODY_PATH)},
        {"format": "CTR (letterhead)", "role": "header", "path": str(CTR_LETTERHEAD_PATH)},
        {
            "format": "Review of Request",
            "role": "body",
            "path": str(REVIEW_REQUEST_FORM_PATH),
        },
        {
            "format": "Protocol header/footer reference",
            "role": "header/footer",
            "path": str(PROTOCOL_HEADER_FOOTER_PATH),
        },
        {
            "format": "Protocol (Food / FSSAI panel)",
            "role": "header/footer",
            "path": str(JAGGERY_PROTOCOL_PATH),
        },
        {
            "format": "Protocol (Food Nutrition)",
            "role": "header/footer",
            "path": str(NUTRITION_PROTOCOL_PATH),
        },
        {
            "format": "Protocol (Water)",
            "role": "header/footer",
            "path": str(WATER_PROTOCOL_PATH),
        },
        {
            "format": "Protocol (Micro)",
            "role": "header/footer",
            "path": str(MICRO_PROTOCOL_PATH),
        },
        {
            "format": "Final report (Food — unified with/without logo pages)",
            "role": "body",
            "path": str(FOOD_FINAL_REPORT_TEMPLATE_PATH),
        },
        {
            "format": "Final report with logo (Food, legacy)",
            "role": "header/footer",
            "path": str(FOOD_REPORT_WITH_LOGO_PATH),
        },
        {
            "format": "Final report without logo (Food, legacy)",
            "role": "header/footer",
            "path": str(FOOD_REPORT_WITHOUT_LOGO_PATH),
        },
        {
            "format": "Final report (Water)",
            "role": "body",
            "path": str(WATER_FINAL_REPORT_TEMPLATE_PATH),
        },
        {
            "format": "Final report (Micro)",
            "role": "body",
            "path": str(MICRO_FINAL_REPORT_TEMPLATE_PATH),
        },
        {
            "format": "Final report with logo (Micro, legacy)",
            "role": "header/footer",
            "path": str(MICRO_REPORT_WITH_LOGO_PATH),
        },
        {
            "format": "Final report without logo (Micro)",
            "role": "header/footer",
            "path": str(MICRO_REPORT_WITHOUT_LOGO_PATH),
        },
    ]
