"""
services/protocol_store.py
--------------------------
Persist protocol header + per-test results for any sample.

Tests are identified by shared catalog test_key (moisture, …) so the same
worksheet applies no matter what the sample is named.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Optional

from db.connection import get_db
from services.audit import log_from_user
from services.input_store import SKIPPED_KEY, inputs_for_calculation, merge_saved_inputs
from services.number_format import format_final_number
from services.custom_formulas import get_formula, resolve_lab_test
from services.protocols.test_catalog import (
    TEST_CATALOG,
    excess_decimal_inputs,
    get_test,
    missing_required_inputs,
)

PROTOCOL_DISCLAIMER_BULLETS: list[str] = [
    "Sample submitted by the customer in their own container.",
    "Above analysis result is valid only for specific sample as stated above, "
    "without any bias to its source.",
    "We claim no responsibility for changes made in the report after dispatch. "
    "e.g. Use of whitener or eraser.",
    "Sample stored for one Week and test Report for one year from the date received.",
    "Duplicate copies of Report or Invoice will be charged extra.",
]


def default_protocol_disclaimer_text() -> str:
    """Default multi-line protocol disclaimer for Analyst editing."""
    lines = ["Disclaimer:"]
    for index, bullet in enumerate(PROTOCOL_DISCLAIMER_BULLETS, start=1):
        lines.append(f"{index}. {bullet}")
    return "\n".join(lines)


def format_protocol_disclaimer_paragraphs(text: str | None) -> list[str]:
    """Split stored disclaimer into non-empty lines for DOCX rendering."""
    raw = (text or "").strip()
    if not raw:
        raw = default_protocol_disclaimer_text()
    return [line.strip() for line in raw.splitlines() if line.strip()]


@dataclass
class ProtocolHeader:
    sample_id: int
    protocol_no: str = ""
    issued_to: str = ""
    issued_by: str = ""
    sample_received_on: Optional[date] = None
    date_of_analysis: Optional[date] = None
    date_of_analysis_from: Optional[date] = None
    date_of_analysis_to: Optional[date] = None
    appearance_text: str = ""
    protocol_disclaimer_text: str = ""


def _fmt_analysis_date(d: Optional[date]) -> str:
    if d is None:
        return ""
    return d.strftime("%d/%m/%Y")


def format_analysis_date_range(
    date_from: Optional[date],
    date_to: Optional[date],
    *,
    legacy_single: Optional[date] = None,
) -> str:
    """Render analysis dates as DD/MM/YYYY or DD/MM/YYYY to DD/MM/YYYY."""
    start = date_from or legacy_single
    end = date_to or legacy_single or start
    if start is None and end is None:
        return ""
    if start is None:
        return _fmt_analysis_date(end)
    if end is None or start == end:
        return _fmt_analysis_date(start)
    return f"{_fmt_analysis_date(start)} to {_fmt_analysis_date(end)}"


def validate_analysis_date_range(
    date_from: Optional[date],
    date_to: Optional[date],
) -> list[str]:
    """Return validation errors when analysis end precedes start."""
    if date_from is None or date_to is None:
        return []
    if date_to < date_from:
        return ["Analysis Date To must be on or after Analysis Date From."]
    return []


@dataclass
class TestResultRow:
    test_key: str
    test_name: str
    method: str
    unit: str
    inputs: dict[str, Any]
    result_value: str
    result_numeric: Optional[float]
    calculated_at: Optional[datetime] = None
    formula_id: Optional[int] = None


def skip_confirmation_accepted(text: str | None) -> bool:
    """True only when the analyst typed yes (any case, surrounding spaces ignored)."""
    return (text or "").strip().lower() == "yes"


def result_is_skipped(row: Any) -> bool:
    """True when the analyst confirmed this test is not required."""
    inputs = getattr(row, "inputs", None)
    if isinstance(row, dict):
        nested = row.get("inputs")
        inputs = nested if isinstance(nested, dict) else row
    if not isinstance(inputs, dict):
        return False
    flag = inputs.get(SKIPPED_KEY)
    if isinstance(flag, str):
        return flag.strip().lower() in {"true", "yes", "1"}
    return bool(flag)


def result_is_complete_for_protocol(row: Any) -> bool:
    """Saved worksheet or an explicit skip. Either one unblocks the protocol."""
    if result_is_skipped(row):
        return True
    if (getattr(row, "result_value", "") or "").strip():
        return True
    inputs = getattr(row, "inputs", None) or {}
    if not isinstance(inputs, dict):
        return False
    return any(
        str(value).strip()
        for key, value in inputs.items()
        if key != SKIPPED_KEY
    )


def sync_reception_protocol_header(
    sample_id: int,
    *,
    protocol_no: str,
    issued_to: str,
    issued_by: str,
    sample_received_on: Optional[date] = None,
    appearance_text: Optional[str] = None,
    actor=None,
) -> None:
    """
    Set reception-owned protocol header fields.

    Preserves analyst-entered date_of_analysis. Appearance is replaced only
    when Reception sends text; a blank value keeps the saved appearance.
    """
    existing = get_protocol_header(sample_id)
    provided_appearance = (appearance_text or "").strip()
    kept_appearance = (existing.appearance_text if existing else "") or ""
    header = ProtocolHeader(
        sample_id=sample_id,
        protocol_no=protocol_no,
        issued_to=issued_to,
        issued_by=issued_by,
        sample_received_on=(
            sample_received_on
            if sample_received_on is not None
            else (existing.sample_received_on if existing else None)
        ),
        date_of_analysis=existing.date_of_analysis if existing else None,
        date_of_analysis_from=(
            existing.date_of_analysis_from if existing else None
        ),
        date_of_analysis_to=(
            existing.date_of_analysis_to if existing else None
        ),
        appearance_text=provided_appearance or kept_appearance,
        protocol_disclaimer_text=(
            existing.protocol_disclaimer_text if existing else ""
        ),
    )
    upsert_protocol_header(header, actor=actor)


def upsert_protocol_header(header: ProtocolHeader, actor=None) -> None:
    """Insert or update the 2-row protocol header + appearance for a sample."""
    analysis_from = header.date_of_analysis_from or header.date_of_analysis
    analysis_to = header.date_of_analysis_to or header.date_of_analysis or analysis_from
    legacy_single = analysis_from if analysis_from == analysis_to else header.date_of_analysis
    sql = """
        INSERT INTO sample_protocols (
            sample_id, protocol_no, issued_to, issued_by,
            sample_received_on, date_of_analysis,
            date_of_analysis_from, date_of_analysis_to,
            appearance_text, protocol_disclaimer_text, updated_at
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
        ON CONFLICT (sample_id) DO UPDATE SET
            protocol_no = EXCLUDED.protocol_no,
            issued_to = EXCLUDED.issued_to,
            issued_by = EXCLUDED.issued_by,
            sample_received_on = EXCLUDED.sample_received_on,
            date_of_analysis = EXCLUDED.date_of_analysis,
            date_of_analysis_from = EXCLUDED.date_of_analysis_from,
            date_of_analysis_to = EXCLUDED.date_of_analysis_to,
            appearance_text = EXCLUDED.appearance_text,
            protocol_disclaimer_text = EXCLUDED.protocol_disclaimer_text,
            updated_at = NOW()
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                sql,
                (
                    header.sample_id,
                    (header.protocol_no or "").strip() or None,
                    (header.issued_to or "").strip() or None,
                    (header.issued_by or "").strip() or None,
                    header.sample_received_on,
                    legacy_single or analysis_from,
                    analysis_from,
                    analysis_to,
                    (header.appearance_text or "").strip() or None,
                    (header.protocol_disclaimer_text or "").strip() or None,
                ),
            )
    log_from_user(
        actor,
        "protocol.upsert",
        "sample_protocols",
        header.sample_id,
        details=(header.protocol_no or "").strip() or None,
    )


def get_protocol_header(sample_id: int) -> Optional[ProtocolHeader]:
    sql = """
        SELECT sample_id, COALESCE(protocol_no,''), COALESCE(issued_to,''),
               COALESCE(issued_by,''), sample_received_on, date_of_analysis,
               date_of_analysis_from, date_of_analysis_to,
               COALESCE(appearance_text,''),
               COALESCE(protocol_disclaimer_text,'')
          FROM sample_protocols
         WHERE sample_id = %s AND is_active = TRUE
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (sample_id,))
            row = cur.fetchone()
    if not row:
        return None
    return ProtocolHeader(
        sample_id=row[0],
        protocol_no=row[1],
        issued_to=row[2],
        issued_by=row[3],
        sample_received_on=row[4],
        date_of_analysis=row[5],
        date_of_analysis_from=row[6],
        date_of_analysis_to=row[7],
        appearance_text=row[8],
        protocol_disclaimer_text=row[9] or "",
    )


def saved_test_inputs(sample_id: int, test_key: str) -> dict[str, Any]:
    """Inputs stored on the active result for one test, or an empty dict."""
    sql = """
        SELECT COALESCE(inputs_json, '{}')
          FROM sample_test_results
         WHERE sample_id = %s AND test_key = %s AND is_active = TRUE
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (int(sample_id), (test_key or "").strip()))
            row = cur.fetchone()
    if not row or not row[0]:
        return {}
    try:
        parsed = json.loads(row[0])
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def get_result_context(sample_id: int) -> dict[str, float]:
    """Numeric results already saved for this sample (for dry-basis formulas)."""
    sql = """
        SELECT test_key, result_numeric
          FROM sample_test_results
         WHERE sample_id = %s AND is_active = TRUE AND result_numeric IS NOT NULL
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (sample_id,))
            rows = cur.fetchall()
    return {r[0]: float(r[1]) for r in rows}


def list_results(sample_id: int) -> list[TestResultRow]:
    sql = """
        SELECT test_key, test_name, COALESCE(method,''), COALESCE(unit,''),
               COALESCE(inputs_json,'{}'), COALESCE(result_value,''),
               result_numeric, calculated_at, formula_id
          FROM sample_test_results
         WHERE sample_id = %s AND is_active = TRUE
         ORDER BY id
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (sample_id,))
            rows = cur.fetchall()
    out = []
    for r in rows:
        try:
            inputs = json.loads(r[4] or "{}")
        except json.JSONDecodeError:
            inputs = {}
        out.append(
            TestResultRow(
                test_key=r[0],
                test_name=r[1],
                method=r[2],
                unit=r[3],
                inputs=inputs,
                result_value=r[5],
                result_numeric=r[6],
                calculated_at=r[7],
                formula_id=int(r[8]) if r[8] is not None else None,
            )
        )
    return out


def save_test_result(
    sample_id: int,
    test_key: str,
    inputs: dict[str, Any],
    actor=None,
    *,
    formula_id: Optional[int] = None,
    save_mode: str = "replace",
) -> TestResultRow:
    """
    Validate inputs, run shared catalog formula, upsert result.

    Raises
    ------
    ValueError
        If required fields are empty or calculation fails.
    """
    tk = (test_key or "").strip()
    if not tk:
        raise ValueError("test_key is required.")
    try:
        test = resolve_lab_test(tk, formula_id)
    except KeyError as exc:
        raise ValueError(f"Unknown test_key: {tk}") from exc
    form_inputs = {k: v for k, v in inputs.items() if k != "recalc"}
    from services.worksheet_inputs import apply_composite_defaults

    form_inputs = apply_composite_defaults(tk, form_inputs)
    if tk == "added_sugar":
        from services.worksheet_inputs import borrow_added_sugar_inputs

        form_inputs = borrow_added_sugar_inputs(
            form_inputs,
            saved_test_inputs(sample_id, "total_sugar"),
        )
    ctx = get_result_context(sample_id)
    missing = missing_required_inputs(test, form_inputs, ctx)
    if missing:
        # Caller shows popup; we still raise with a clear marker
        raise ValueError("MISSING:" + "|".join(missing))

    excess = excess_decimal_inputs(test, form_inputs)
    if excess:
        raise ValueError("DECIMALS:" + "|".join(excess))

    existing_inputs: dict[str, Any] = {}
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT inputs_json
                  FROM sample_test_results
                 WHERE sample_id = %s AND test_key = %s
                """,
                (sample_id, test_key),
            )
            row = cur.fetchone()
            if row and row[0]:
                try:
                    existing_inputs = json.loads(row[0])
                except json.JSONDecodeError:
                    existing_inputs = {}

    stored_inputs = merge_saved_inputs(
        existing_inputs,
        form_inputs,
        save_mode=save_mode,
    )
    calc_inputs = inputs_for_calculation(stored_inputs)

    display, numeric = test.calculate(calc_inputs, ctx)
    if numeric is not None:
        display = format_final_number(numeric)

    unit = test.unit or ""
    from services.protocols.test_catalog import MICRO_TEST_KEYS

    if test_key in MICRO_TEST_KEYS:
        spec = None
        try:
            from services.catalog_specs import get_spec

            spec = get_spec(test_key)
        except Exception:  # noqa: BLE001
            spec = None
        micro_mode = str(form_inputs.get("answer_mode") or "value").strip().lower()
        if micro_mode == "qualitative":
            unit = ""
        else:
            entered_unit = str(form_inputs.get("result_unit") or "").strip()
            if entered_unit:
                unit = entered_unit
            elif spec is not None and spec.default_unit:
                unit = spec.default_unit
        entered_method = str(form_inputs.get("method_override") or "").strip()
        if entered_method:
            method_override = entered_method
        else:
            from services.test_methods import sample_method_snapshot

            reception_method = sample_method_snapshot(sample_id, test_key)
            if reception_method:
                method_override = reception_method
            elif spec is not None and spec.method_of_analysis:
                method_override = spec.method_of_analysis
            else:
                method_override = test.method
    else:
        entered_method = str(form_inputs.get("method_override") or "").strip()
        if entered_method:
            method_override = entered_method
        else:
            from services.test_methods import sample_method_snapshot

            reception_method = sample_method_snapshot(sample_id, test_key)
            if reception_method:
                method_override = reception_method
            else:
                method_override = test.method
                try:
                    from services.catalog_specs import get_spec

                    spec = get_spec(test_key)
                    if spec is not None and spec.method_of_analysis:
                        method_override = spec.method_of_analysis
                except Exception:  # noqa: BLE001
                    pass

    sql = """
        INSERT INTO sample_test_results (
            sample_id, test_key, test_name, method, unit,
            inputs_json, result_value, result_numeric, formula_id, calculated_at
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
        ON CONFLICT (sample_id, test_key) DO UPDATE SET
            test_name = EXCLUDED.test_name,
            method = EXCLUDED.method,
            unit = EXCLUDED.unit,
            inputs_json = EXCLUDED.inputs_json,
            result_value = EXCLUDED.result_value,
            result_numeric = EXCLUDED.result_numeric,
            formula_id = EXCLUDED.formula_id,
            calculated_at = NOW()
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                sql,
                (
                    sample_id,
                    tk,
                    test.name,
                    method_override,
                    unit,
                    json.dumps(stored_inputs),
                    display,
                    numeric,
                    formula_id,
                ),
            )

    log_from_user(
        actor,
        "result.save",
        "sample_test_results",
        sample_id,
        details=f"{test.key}={display}",
    )
    if "parameter_override" in form_inputs:
        from services.test_parameters import record_analyst_parameter

        record_analyst_parameter(
            sample_id,
            tk,
            test.name,
            str(form_inputs.get("parameter_override") or ""),
        )
    return TestResultRow(
        test_key=tk,
        test_name=test.name,
        method=method_override,
        unit=unit,
        inputs=stored_inputs,
        result_value=display,
        result_numeric=numeric,
        formula_id=formula_id,
    )


def skip_test_result(
    sample_id: int,
    test_key: str,
    actor=None,
) -> TestResultRow:
    """
    Mark an assigned catalog test as not required.

    Does not run the formula. A later Calculate & save overwrites this row.
    """
    tk = (test_key or "").strip()
    if not tk:
        raise ValueError("test_key is required.")
    try:
        test = get_test(tk)
    except KeyError as exc:
        raise ValueError(f"Unknown test_key: {tk}") from exc

    method = test.method or ""
    try:
        from services.test_methods import sample_method_snapshot

        reception_method = sample_method_snapshot(int(sample_id), tk)
        if reception_method:
            method = reception_method
    except Exception:  # noqa: BLE001
        pass

    stored_inputs = {SKIPPED_KEY: True}
    sql = """
        INSERT INTO sample_test_results (
            sample_id, test_key, test_name, method, unit,
            inputs_json, result_value, result_numeric, formula_id, calculated_at
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
        ON CONFLICT (sample_id, test_key) DO UPDATE SET
            test_name = EXCLUDED.test_name,
            method = EXCLUDED.method,
            unit = EXCLUDED.unit,
            inputs_json = EXCLUDED.inputs_json,
            result_value = EXCLUDED.result_value,
            result_numeric = EXCLUDED.result_numeric,
            formula_id = EXCLUDED.formula_id,
            is_active = TRUE,
            calculated_at = NOW()
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                sql,
                (
                    int(sample_id),
                    tk,
                    test.name,
                    method,
                    "",
                    json.dumps(stored_inputs),
                    "",
                    None,
                    None,
                ),
            )

    log_from_user(
        actor,
        "result.skip",
        "sample_test_results",
        sample_id,
        details=f"{tk}=skipped",
    )
    return TestResultRow(
        test_key=tk,
        test_name=test.name,
        method=method,
        unit="",
        inputs=stored_inputs,
        result_value="",
        result_numeric=None,
        formula_id=None,
    )


def _reference_columns(kind: str) -> tuple[str, str, str]:
    """Fixed column names and audit action for a protocol or final-report file."""
    if kind == "report":
        return (
            "report_reference_filename",
            "report_reference_docx",
            "report.reference",
        )
    return ("reference_filename", "reference_docx", "protocol.reference")


def _reference_filename(sample_id: int, kind: str) -> str:
    filename_col, blob_col, _action = _reference_columns(kind)
    sql = f"""
        SELECT COALESCE({filename_col}, '')
          FROM sample_protocols
         WHERE sample_id = %s
           AND is_active = TRUE
           AND {blob_col} IS NOT NULL
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (sample_id,))
            row = cur.fetchone()
    if not row:
        return ""
    return row[0] or ""


def _load_reference(sample_id: int, kind: str) -> Optional[tuple[str, bytes]]:
    filename_col, blob_col, _action = _reference_columns(kind)
    sql = f"""
        SELECT COALESCE({filename_col}, ''), {blob_col}
          FROM sample_protocols
         WHERE sample_id = %s
           AND is_active = TRUE
           AND {blob_col} IS NOT NULL
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (sample_id,))
            row = cur.fetchone()
    if not row or row[1] is None:
        return None
    return (row[0] or "reference.docx"), bytes(row[1])


def _save_reference(
    sample_id: int,
    filename: str,
    docx_bytes: bytes,
    kind: str,
    actor=None,
) -> None:
    filename_col, blob_col, action = _reference_columns(kind)
    name = (filename or "reference.docx").strip() or "reference.docx"
    sql = f"""
        INSERT INTO sample_protocols (
            sample_id, {filename_col}, {blob_col}, updated_at
        )
        VALUES (%s, %s, %s, NOW())
        ON CONFLICT (sample_id) DO UPDATE SET
            {filename_col} = EXCLUDED.{filename_col},
            {blob_col} = EXCLUDED.{blob_col},
            updated_at = NOW()
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (sample_id, name, docx_bytes))
    log_from_user(
        actor,
        action,
        "sample_protocols",
        sample_id,
        details=name,
    )


def get_protocol_reference_filename(sample_id: int) -> str:
    """Filename of the protocol Word layout saved for this sample, or empty."""
    return _reference_filename(sample_id, "protocol")


def load_protocol_reference(sample_id: int) -> Optional[tuple[str, bytes]]:
    """Return (filename, docx bytes) saved for this sample's protocol."""
    return _load_reference(sample_id, "protocol")


def save_protocol_reference(
    sample_id: int,
    filename: str,
    docx_bytes: bytes,
    actor=None,
) -> None:
    """Keep this protocol Word file for the next time the same sample is opened."""
    _save_reference(sample_id, filename, docx_bytes, "protocol", actor=actor)


def get_report_reference_filename(sample_id: int) -> str:
    """Filename of the final-report Word layout saved for this sample, or empty."""
    return _reference_filename(sample_id, "report")


def load_report_reference(sample_id: int) -> Optional[tuple[str, bytes]]:
    """Return (filename, docx bytes) saved for this sample's final report."""
    return _load_reference(sample_id, "report")


def save_report_reference(
    sample_id: int,
    filename: str,
    docx_bytes: bytes,
    actor=None,
) -> None:
    """Keep this final-report Word file for the next time the same sample is opened."""
    _save_reference(sample_id, filename, docx_bytes, "report", actor=actor)
