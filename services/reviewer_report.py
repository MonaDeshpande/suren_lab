"""
services/reviewer_report.py
---------------------------
Assemble Reviewer form state into generate_final_report() arguments.

Keeps pages/3_Reviewer.py focused on UI; generation stays in test_report_pdf.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any, Callable

import pandas as pd

from services.protocol_store import ProtocolHeader, TestResultRow
from services.report_settings import ReportSettings, signatory_role
from services.samples import SampleRecord
from services.micro_report_catalog import micro_report_key_for_name
from services.test_report_micro_docx import MicroReportFillOptions
from services.test_report_pdf import (
    FinalReportOutput,
    default_checked_by_analysts,
    generate_final_report,
)
from services.test_report_water_docx import WaterReportFillOptions
from services.water_report_catalog import WaterReportLimits


FINAL_REPORT_OFF_BY_DEFAULT = frozenset({"moisture"})


def default_include_on_final_report(test_key: str) -> bool:
    """Moisture stays on the protocol and starts off the customer report."""
    return (test_key or "").strip() not in FINAL_REPORT_OFF_BY_DEFAULT


def catalog_key_for_spec_label(label: str) -> str:
    """Map a reviewer table label to a catalog key. Keys pass through."""
    text = (label or "").strip()
    if not text:
        return ""
    from services.protocols.test_catalog import all_test_keys, get_test

    try:
        get_test(text)
        return text
    except KeyError:
        pass
    from services.micro_report_catalog import micro_report_key_for_name

    micro_key = micro_report_key_for_name(text)
    if micro_key:
        return micro_key
    for key in all_test_keys():
        try:
            if get_test(key).name == text:
                return key
        except KeyError:
            continue
    return text


def _include_is_checked(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes"}
    return bool(value)


LOCKED_RESULT_COLUMNS = ("Sr", "Test", "Key", "Result")


def disabled_result_columns(df: pd.DataFrame | None) -> list[str]:
    """Identity and result columns the reviewer must not type into."""
    if df is None or df.empty:
        return []
    return [name for name in LOCKED_RESULT_COLUMNS if name in df.columns]


def restore_protocol_results(
    df: pd.DataFrame | None,
    by_key: dict[str, str],
) -> pd.DataFrame:
    """Replace Result with the analyst protocol value. Other columns stay as edited."""
    if df is None:
        return pd.DataFrame()
    if df.empty or "Result" not in df.columns or not by_key:
        return df
    values: list[str] = []
    changed = False
    for _, row in df.iterrows():
        key = str(row.get("Key") or "").strip()
        test = str(row.get("Test") or "").strip()
        current = "" if row.get("Result") is None else str(row.get("Result"))
        if key and key in by_key:
            fresh = by_key[key]
        elif test and test in by_key:
            fresh = by_key[test]
        else:
            fresh = current
        fresh = "" if fresh is None else str(fresh)
        if fresh != current:
            changed = True
        values.append(fresh)
    if not changed:
        return df
    out = df.copy()
    out["Result"] = values
    return out


def ensure_report_include_columns(df: pd.DataFrame | None) -> pd.DataFrame:
    """Add Key and Include once. An existing Include choice is left as stored."""
    if df is None:
        return pd.DataFrame()
    if df.empty or ("Key" in df.columns and "Include" in df.columns):
        return df
    out = df.copy()
    if "Key" not in out.columns:
        labels = out["Test"] if "Test" in out.columns else [""] * len(out)
        out["Key"] = [catalog_key_for_spec_label(str(value)) for value in labels]
    if "Include" not in out.columns:
        out.insert(
            0,
            "Include",
            [default_include_on_final_report(str(key)) for key in out["Key"]],
        )
    return out


def included_test_keys_from_specs(df: pd.DataFrame | None) -> set[str] | None:
    """Checked catalog keys. None when the table has no Include column."""
    if df is None or df.empty or "Include" not in df.columns:
        return None
    key_col = "Key" if "Key" in df.columns else "Test"
    keys: set[str] = set()
    for _, row in df.iterrows():
        if not _include_is_checked(row.get("Include")):
            continue
        key = str(row.get(key_col) or "").strip()
        if key:
            keys.add(key)
    return keys


@dataclass
class ReviewerGenerationParams:
    """Keyword arguments for generate_final_report from Reviewer form state."""

    generated_by: str
    generated_at: str
    condition_of_sample: str
    tests_processed: str | None
    customer_request: str | None
    specification_by_test_name: dict[str, str] | None
    water_opts: WaterReportFillOptions | None
    micro_opts: MicroReportFillOptions | None
    ulr_no: str | None
    location_of_sampling: str | None
    sampling_method: str | None
    authorized_signatory: str | None
    checked_by: str | None
    remark_text: str | None
    disclaimer_bullets: list[str] | None
    report_date: date | None
    customer_name_address: str | None
    customer_sample_id: str | None
    batch_no: str | None
    lab_code: str | None
    included_test_keys: set[str] | None = None


def _parse_report_date(value: Any) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        return date.fromisoformat(value.strip())
    return None


def _parse_specs_df(
    specs_df: pd.DataFrame | None,
    *,
    is_water: bool,
    is_micro: bool,
) -> tuple[
    dict[str, WaterReportLimits],
    dict[str, str],
    dict[str, str],
    dict[str, str],
]:
    limit_overrides: dict[str, WaterReportLimits] = {}
    specification_by_test_name: dict[str, str] = {}
    micro_limits: dict[str, str] = {}
    micro_methods: dict[str, str] = {}
    if specs_df is None or specs_df.empty:
        return limit_overrides, specification_by_test_name, micro_limits, micro_methods

    if is_water:
        for _, row in specs_df.iterrows():
            test_key = str(row["Test"])
            limit_overrides[test_key] = WaterReportLimits(
                desirable=str(row.get("Desirable Limit", "") or ""),
                permissible=str(row.get("Permissible limit", "") or ""),
            )
    elif is_micro:
        for _, row in specs_df.iterrows():
            test_key = micro_report_key_for_name(str(row.get("Test", "")))
            if not test_key:
                continue
            limits = str(row.get("Limits", "") or "").strip()
            method = str(row.get("Method", "") or "").strip()
            if limits:
                micro_limits[test_key] = limits
            if method:
                micro_methods[test_key] = method
    else:
        for _, row in specs_df.iterrows():
            specification_by_test_name[str(row["Test"])] = str(
                row.get("Specification", "") or ""
            )
    return limit_overrides, specification_by_test_name, micro_limits, micro_methods


def build_generation_params(
    sample: SampleRecord,
    *,
    is_water: bool,
    is_micro: bool,
    specs_df: pd.DataFrame | None,
    sample_code: str,
    report_settings: ReportSettings,
    generated_by: str,
    generated_at: str,
    get_field: Callable[[str, str], Any],
) -> ReviewerGenerationParams:
    """Map Reviewer widget values to generate_final_report keyword arguments."""
    (
        limit_overrides,
        specification_by_test_name,
        micro_limits,
        micro_methods,
    ) = _parse_specs_df(
        specs_df,
        is_water=is_water,
        is_micro=is_micro,
    )

    auth_name = str(get_field("auth_signatory", sample_code) or "")
    check_name = (
        str(get_field("checked_by", sample_code) or "")
        or default_checked_by_analysts(sample)
    )
    auth_role = signatory_role(auth_name, report_settings)
    check_role = "Analyst" if check_name else "Quality Manager"

    water_opts = None
    micro_opts = None
    if is_water:
        water_opts = WaterReportFillOptions(
            ulr_no=str(get_field("ulr", sample_code) or ""),
            report_no_chemical=str(get_field("report_chem", sample_code) or ""),
            report_no_micro=str(get_field("report_micro", sample_code) or ""),
            condition_of_sample=str(get_field("condition", sample_code) or ""),
            customer_sample_id=str(get_field("customer_sid", sample_code) or ""),
            sample_appearance=str(get_field("appearance", sample_code) or ""),
            testing_conducted_at=str(get_field("testing_at", sample_code) or ""),
            tests_processed=str(get_field("tests_processed", sample_code) or ""),
            customer_request=str(get_field("customer_request", sample_code) or ""),
            limit_overrides=limit_overrides,
            generated_by=generated_by,
            generated_at=generated_at,
            authorized_signatory=auth_name,
            checked_by=check_name,
            authorized_signatory_role=auth_role,
            checked_by_role=check_role,
        )
    elif is_micro:
        micro_opts = MicroReportFillOptions(
            report_no=str(get_field("report_no", sample_code) or ""),
            condition_of_sample=str(get_field("condition", sample_code) or ""),
            customer_sample_id=str(get_field("customer_sid", sample_code) or ""),
            sample_appearance=str(get_field("appearance", sample_code) or ""),
            generated_by=generated_by,
            generated_at=generated_at,
            authorized_signatory=auth_name,
            checked_by=check_name,
            authorized_signatory_role=auth_role,
            checked_by_role=check_role,
            limits_by_test_key=micro_limits,
            method_by_test_key=micro_methods,
            tests_processed=str(get_field("tests_processed", sample_code) or ""),
            customer_request=str(get_field("customer_request", sample_code) or ""),
        )

    disclaimer_raw = str(get_field("disclaimer", sample_code) or "")
    disclaimer_bullets = (
        [ln.strip() for ln in disclaimer_raw.splitlines() if ln.strip()]
        if not is_water and not is_micro
        else None
    )

    food_header = None
    if not is_water and not is_micro:
        food_header = {
            "report_date": _parse_report_date(get_field("report_date", sample_code)),
            "customer_name_address": str(
                get_field("customer_addr", sample_code) or ""
            ),
            "customer_sample_id": str(get_field("customer_sid", sample_code) or ""),
            "batch_no": str(get_field("batch_no", sample_code) or ""),
            "lab_code": str(get_field("lab_code", sample_code) or ""),
        }

    return ReviewerGenerationParams(
        generated_by=generated_by,
        generated_at=generated_at,
        condition_of_sample=str(get_field("condition", sample_code) or ""),
        tests_processed=(
            str(get_field("tests_processed", sample_code) or "")
            if not is_water and not is_micro
            else None
        ),
        customer_request=(
            str(get_field("customer_request", sample_code) or "")
            if not is_water and not is_micro
            else None
        ),
        specification_by_test_name=(
            specification_by_test_name or None
            if not is_water and not is_micro
            else None
        ),
        water_opts=water_opts,
        micro_opts=micro_opts,
        ulr_no=(
            str(get_field("ulr", sample_code) or "")
            if not is_micro
            else None
        ),
        location_of_sampling=(
            str(get_field("location", sample_code) or "")
            if not is_water and not is_micro
            else None
        ),
        sampling_method=(
            str(get_field("sampling_method", sample_code) or "")
            if not is_water and not is_micro
            else None
        ),
        authorized_signatory=auth_name or None,
        checked_by=check_name or None,
        remark_text=(
            str(get_field("remark", sample_code) or "")
            if not is_water and not is_micro
            else None
        ),
        disclaimer_bullets=disclaimer_bullets,
        report_date=food_header["report_date"] if food_header else None,
        customer_name_address=(
            food_header["customer_name_address"] if food_header else None
        ),
        customer_sample_id=(
            food_header["customer_sample_id"] if food_header else None
        ),
        batch_no=food_header["batch_no"] if food_header else None,
        lab_code=food_header["lab_code"] if food_header else None,
        included_test_keys=included_test_keys_from_specs(specs_df),
    )


def generate_reviewer_final_report(
    sample: SampleRecord,
    header: ProtocolHeader,
    results: list[TestResultRow],
    params: ReviewerGenerationParams,
) -> FinalReportOutput:
    """Generate the final report using assembled Reviewer parameters."""
    from services.test_methods import final_report_block_reason

    blocked = final_report_block_reason(sample.id)
    if blocked:
        raise ValueError(blocked)
    return generate_final_report(
        sample,
        header,
        results,
        report_date=params.report_date,
        generated_by=params.generated_by,
        generated_at=params.generated_at,
        condition_of_sample=params.condition_of_sample,
        tests_processed=params.tests_processed,
        customer_request=params.customer_request,
        specification_by_test_name=params.specification_by_test_name,
        water_opts=params.water_opts,
        micro_opts=params.micro_opts,
        ulr_no=params.ulr_no,
        location_of_sampling=params.location_of_sampling,
        sampling_method=params.sampling_method,
        authorized_signatory=params.authorized_signatory,
        checked_by=params.checked_by,
        remark_text=params.remark_text,
        disclaimer_bullets=params.disclaimer_bullets,
        customer_name_address=params.customer_name_address,
        customer_sample_id=params.customer_sample_id,
        batch_no=params.batch_no,
        lab_code=params.lab_code,
        included_test_keys=params.included_test_keys,
    )
