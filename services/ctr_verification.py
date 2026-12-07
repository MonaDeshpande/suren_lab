"""
services/ctr_verification.py
----------------------------
Shared CTR sample-page and verification-checklist helpers for PDF/DOCX output.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Optional

from services.protocols.test_catalog import (
    CATEGORY_FOOD,
    CATEGORY_MICRO,
    CATEGORY_WATER,
    TEST_CATALOG,
    default_test_keys_for_category,
    filter_keys_for_category,
    normalize_category,
)
from services.ctr_symbols import normalize_ctr_display_text, yes_no_remark
from services.requests import SampleRow


@dataclass(frozen=True)
class ChecklistRow:
    sr: int
    particular: str
    remark: str


def verification_yes_no_remark(value: Optional[bool]) -> str:
    """Match checklist Yes ( ✓ ) No (  ) layout."""
    return yes_no_remark(value)


def _fmt_verify_date(d: Optional[date]) -> str:
    if d is None:
        return ""
    return d.strftime("%d/%m/%Y")


def _ctr_display_name(test_key: str) -> str:
    """Name printed on the CTR, including custom formulas outside the built-in catalog."""
    from services.protocols.test_catalog import get_test

    if test_key in TEST_CATALOG:
        name = TEST_CATALOG[test_key].name
    else:
        try:
            name = get_test(test_key).name
        except KeyError:
            return ""
    return normalize_ctr_display_text(name)


def _logo_list_keys_for_sample(sample: SampleRow) -> list[str]:
    """With-logo and/or without-logo keys for the sample's report format."""
    from services.samples import (
        REPORT_FORMAT_BOTH,
        REPORT_FORMAT_WITHOUT_LOGO,
        normalize_report_format,
    )

    fmt = normalize_report_format(sample.report_format)
    wl = [k for k in (sample.tests_with_logo or []) if k]
    nwl = [k for k in (sample.tests_without_logo or []) if k]
    if fmt == REPORT_FORMAT_WITHOUT_LOGO:
        return nwl
    if fmt == REPORT_FORMAT_BOTH:
        merged: list[str] = []
        seen: set[str] = set()
        for key in wl + nwl:
            if key not in seen:
                seen.add(key)
                merged.append(key)
        return merged
    return wl


def _ctr_named_lines(sample: SampleRow) -> list[str]:
    from services.test_methods import format_test_with_method

    lines: list[str] = []
    seen: set[str] = set()
    for item in getattr(sample, "named_pending_tests", None) or []:
        name = str((item or {}).get("name") or "").strip()
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
        lines.append(format_test_with_method(name, str((item or {}).get("method") or "")))
    return lines


def ctr_test_names_for_sample(sample: SampleRow) -> list[str]:
    """Test display names for the tests block below each sample table."""
    cat = normalize_category(sample.category)
    keys = [k for k in (sample.test_keys or []) if k]
    if not keys and cat == CATEGORY_FOOD:
        keys = _logo_list_keys_for_sample(sample)
    if not keys and cat in (CATEGORY_WATER, CATEGORY_MICRO):
        keys = default_test_keys_for_category(cat)
    else:
        allowed = set(filter_keys_for_category(keys, cat))
        # Keep an explicit selection even when it is a custom test the
        # category filter does not list.
        keys = [k for k in keys if k in allowed or k not in TEST_CATALOG]
    chosen = getattr(sample, "chosen_methods", None) or {}
    parameters = getattr(sample, "chosen_parameters", None) or {}
    from services.test_parameters import format_test_with_parameter

    names: list[str] = []
    seen: set[str] = set()
    for key in keys:
        if key in seen:
            continue
        seen.add(key)
        name = _ctr_display_name(key)
        if name:
            names.append(
                format_test_with_parameter(
                    name,
                    str(parameters.get(key) or ""),
                    str(chosen.get(key) or ""),
                )
            )
    names.extend(_ctr_named_lines(sample))
    if names:
        return names
    if cat == CATEGORY_FOOD:
        return []
    param = (sample.parameters or "").strip()
    if param:
        return [part.strip() for part in param.split(",") if part.strip()]
    return []


def verification_checklist_rows(
    sample: SampleRow,
    *,
    storage_temperature: str = "",
) -> list[ChecklistRow]:
    """Sample Verification Checklist rows (table 1 only)."""
    temp = (storage_temperature or sample.storage_temperature or "").strip()
    return [
        ChecklistRow(1, "Review Date", _fmt_verify_date(sample.verify_review_date)),
        ChecklistRow(2, "Lab Code", (sample.verify_lab_code or "").strip()),
        ChecklistRow(
            3,
            "Sample Code",
            (sample.verify_sample_code or sample.sample_code or "").strip(),
        ),
        ChecklistRow(4, "Storage Temperature", temp),
        ChecklistRow(
            5, "Sample condition", (sample.verify_sample_condition or "").strip()
        ),
        ChecklistRow(
            6,
            "Checked for Sample Quantity",
            verification_yes_no_remark(sample.verify_qty_checked),
        ),
        ChecklistRow(
            7,
            "Checked for Availability of Chemical",
            verification_yes_no_remark(sample.verify_chemical_available),
        ),
        ChecklistRow(
            8,
            "Checked for Availability of Methods",
            verification_yes_no_remark(sample.verify_methods_available),
        ),
        ChecklistRow(
            9,
            "Informed testing Methods to Customer",
            verification_yes_no_remark(sample.verify_methods_informed),
        ),
        ChecklistRow(
            10,
            "Informed turnaround time to Customer",
            verification_yes_no_remark(sample.verify_tat_informed),
        ),
        ChecklistRow(
            11,
            "Sample is ready to issue",
            verification_yes_no_remark(sample.verify_ready_to_issue),
        ),
        ChecklistRow(
            12,
            "About statement of conformity:",
            verification_yes_no_remark(sample.verify_conformity_statement),
        ),
    ]


CHECKLIST_TITLE = "Sample Verification Checklist"
SAMPLE_SECTION_HEADING = "Sample Description & tests to be performed:"
SAMPLE_TABLE_HEADERS = (
    "Sr. No",
    "Name of sample",
    "Code/batch no.",
    "Sample qty.",
    "Parameters",
)

CUSTOMER_SIGNATURE_LABEL = "Customer Signature & date:"
RECEIVER_SIGNATURE_LABEL = "Receiver's Sign and Date"


def ctr_signature_date(
    generated_at: str = "",
    request_date: date | None = None,
) -> str:
    """Date shown on page-1 Receiver block (save time, else request date, else today)."""
    stamp = (generated_at or "").strip()
    if stamp and " " in stamp:
        iso = stamp.split()[0]
        try:
            parsed = date.fromisoformat(iso)
            return parsed.strftime("%d/%m/%Y")
        except ValueError:
            return iso
    if stamp:
        return stamp
    if request_date is not None:
        return request_date.strftime("%d/%m/%Y")
    return date.today().strftime("%d/%m/%Y")
