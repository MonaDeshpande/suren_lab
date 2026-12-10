"""
services/custom_formulas.py
---------------------------
Admin-defined custom formulas stored in PostgreSQL, merged into runtime catalog.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

from db.connection import get_db
from services.audit import log_from_user
from services.formula_eval import calculate_custom
from services.sample_categories import normalize_sample_category
from services.protocols.test_catalog import (
    CATEGORY_FOOD,
    InputField,
    LabTest,
)
from services.test_packages import (
    PACKAGE_TYPES,
    normalize_package_type,
)
from services.versions import save_version, validate_edit_reason

ENTITY_TABLE = "custom_formulas"

FORMULA_KIND_EXPRESSION = "expression"
FORMULA_KIND_SINGLE_VALUE = "single_value"
FORMULA_KIND_STATUS = "status"
FORMULA_KINDS = (
    FORMULA_KIND_EXPRESSION,
    FORMULA_KIND_SINGLE_VALUE,
    FORMULA_KIND_STATUS,
)

VALIDATION_TRIAL_COUNT = 6
MODE_CALCULATOR_FIRST = "calculator_first"
MODE_APP_FIRST = "app_first"

_KEY_SLUG_RE = re.compile(r"[^a-z0-9_]+")


@dataclass
class CustomFormulaInput:
    field_key: str
    label: str
    unit: str = ""
    required: bool = True
    field_type: str = "number"
    choices: list[str] = field(default_factory=list)
    sort_order: int = 0
    source_test_key: str = ""


@dataclass
class FormulaOption:
    """One selectable worksheet version for an assigned test."""

    formula_id: Optional[int]
    label: str
    is_inbuilt: bool = False


@dataclass
class CustomFormula:
    id: int
    test_key: str
    name: str
    method: str
    unit: str
    category: str
    package_type: Optional[str]
    formula_display: str
    expression: str
    formula_kind: str
    version_label: str
    base_test_key: str
    use_dry_basis: bool
    moisture_input_key: Optional[str]
    is_active: bool
    is_validated: bool
    current_version_no: int
    validation_trials: list[dict[str, Any]] = field(default_factory=list)
    inputs: list[CustomFormulaInput] = field(default_factory=list)

    @property
    def is_draft(self) -> bool:
        return not self.is_validated

    @property
    def status_label(self) -> str:
        if self.is_validated and self.is_active:
            return "Validated (active)"
        if self.is_validated and not self.is_active:
            return "Deactivated"
        return "Draft (validating)"

    @property
    def package_type_label(self) -> str:
        if not self.package_type:
            return ""
        return PACKAGE_TYPES.get(self.package_type, self.package_type)


_cache: dict[str, LabTest] | None = None


def invalidate_cache() -> None:
    global _cache  # noqa: PLW0603
    _cache = None


_FORMULA_SELECT = """
        id, test_key, name, method, unit, category, package_type,
        formula_display, expression, use_dry_basis, moisture_input_key,
        is_active, current_version_no,
        is_validated, validation_trials_json,
        formula_kind, version_label, base_test_key
"""


def _normalize_formula_kind(kind: str) -> str:
    k = (kind or FORMULA_KIND_EXPRESSION).strip().lower()
    if k not in FORMULA_KINDS:
        raise ValueError(f"Invalid formula kind: {kind}")
    return k


def _validate_kind_inputs(
    formula_kind: str,
    expression: str,
    inputs: list[CustomFormulaInput],
    *,
    use_dry_basis: bool,
) -> None:
    kind = _normalize_formula_kind(formula_kind)
    expr = (expression or "").strip()
    if kind == FORMULA_KIND_EXPRESSION:
        if not expr:
            raise ValueError("Formula expression is required for math expressions.")
        if use_dry_basis and not inputs:
            raise ValueError("Add input fields before enabling dry-basis conversion.")
        return
    if expr:
        raise ValueError("Math expression must be empty for single-value and status formulas.")
    if kind == FORMULA_KIND_SINGLE_VALUE:
        if len(inputs) != 1:
            raise ValueError("Single-value formulas need exactly one input field.")
        return
    if kind == FORMULA_KIND_STATUS:
        if len(inputs) != 1:
            raise ValueError("Status formulas need exactly one choice field.")
        inp = inputs[0]
        if (inp.field_type or "number") != "choice":
            raise ValueError("Status field must be type choice.")
        if len(inp.choices or []) < 2:
            raise ValueError("Status field needs at least two choices.")
        return


def _slugify(name: str) -> str:
    slug = _KEY_SLUG_RE.sub("_", (name or "").strip().lower())
    slug = slug.strip("_")
    return slug or "formula"


def _validate_inputs(
    inputs: list[CustomFormulaInput],
    *,
    own_test_key: str = "",
) -> list[CustomFormulaInput]:
    if not inputs:
        raise ValueError("Add at least one input field.")
    seen: set[str] = set()
    seen_sources: set[str] = set()
    own = (own_test_key or "").strip().lower()
    cleaned: list[CustomFormulaInput] = []
    for idx, inp in enumerate(inputs):
        label = (inp.label or "").strip()
        source = (inp.source_test_key or "").strip()
        if source:
            if own and source.lower() == own:
                raise ValueError(
                    f"Input “{label or source}” cannot use this formula’s own saved result."
                )
            if source.lower() in seen_sources:
                raise ValueError(
                    f"Previously calculated test “{source}” is already used on another input."
                )
            seen_sources.add(source.lower())
            key = source
        else:
            key = (inp.field_key or "").strip()
        if not key:
            if source:
                raise ValueError(
                    f"Input field #{idx + 1}: select a previously calculated test."
                )
            raise ValueError(f"Input field #{idx + 1}: key is required.")
        if not label:
            raise ValueError(f"Input field #{idx + 1}: label is required.")
        lower = key.lower()
        if lower in seen:
            raise ValueError(f"Duplicate input field key: {key}")
        seen.add(lower)
        cleaned.append(
            CustomFormulaInput(
                field_key=key,
                label=label,
                unit=(inp.unit or "").strip(),
                required=bool(inp.required),
                field_type=(inp.field_type or "number").strip() or "number",
                choices=list(inp.choices or []),
                sort_order=inp.sort_order if inp.sort_order else idx,
                source_test_key=source,
            )
        )
    return cleaned


def _validate_scope(category: str, package_type: Optional[str] = None) -> tuple[str, None]:
    """Category-only scope; package_type is ignored (legacy CTR metadata)."""
    from services.sample_categories import normalize_sample_category

    _ = package_type
    cat = normalize_sample_category(category)
    return cat, None


def _row_to_input(row: tuple) -> CustomFormulaInput:
    choices_raw = row[6] if len(row) > 6 else "[]"
    try:
        choices = json.loads(choices_raw or "[]")
        if not isinstance(choices, list):
            choices = []
    except json.JSONDecodeError:
        choices = []
    source = row[8] if len(row) > 8 and row[8] else ""
    return CustomFormulaInput(
        field_key=row[1],
        label=row[2],
        unit=row[3] or "",
        required=bool(row[4]),
        field_type=row[5] or "number",
        choices=[str(c) for c in choices],
        sort_order=int(row[7]) if len(row) > 7 else 0,
        source_test_key=str(source or ""),
    )


def answers_match(admin_answer: str, app_answer: float) -> bool:
    """True when calculator and app answers match after 2-decimal rounding."""
    try:
        admin = round(float(str(admin_answer).strip()), 2)
    except (TypeError, ValueError):
        return False
    return admin == round(float(app_answer), 2)


def trial_mode_for_index(trial_no: int) -> str:
    """Trials 1–3 calculator first; 4–6 app answer shown first."""
    if 1 <= trial_no <= 3:
        return MODE_CALCULATOR_FIRST
    if 4 <= trial_no <= 6:
        return MODE_APP_FIRST
    raise ValueError(f"Invalid trial number: {trial_no}")


def _load_validation_trials(raw: str | None) -> list[dict[str, Any]]:
    try:
        data = json.loads(raw or "[]")
        return data if isinstance(data, list) else []
    except json.JSONDecodeError:
        return []


def _formula_field_keys(rec: CustomFormula) -> list[str]:
    keys = [i.field_key for i in rec.inputs]
    if rec.use_dry_basis:
        has_moisture = any(
            (i.field_key or "").lower() in ("moisture_pct", (rec.moisture_input_key or "").lower())
            for i in rec.inputs
        )
        if not has_moisture and not rec.moisture_input_key:
            keys.append("moisture_pct")
    return keys


def _insert_formula_input(cur, formula_id: int, inp: CustomFormulaInput, order: int) -> None:
    cur.execute(
        """
        INSERT INTO custom_formula_inputs (
            formula_id, field_key, label, unit, required, field_type,
            choices_json, sort_order, source_test_key
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            formula_id,
            inp.field_key,
            inp.label,
            inp.unit,
            inp.required,
            inp.field_type,
            json.dumps(inp.choices),
            order,
            (inp.source_test_key or "").strip(),
        ),
    )


def prior_binding(
    inputs: list[CustomFormulaInput],
) -> tuple[dict[str, str], dict[str, str]]:
    """Map expression variables to saved test keys and analyst labels."""
    sources: dict[str, str] = {}
    labels: dict[str, str] = {}
    for inp in inputs:
        labels[inp.field_key] = inp.label or inp.field_key
        source = (inp.source_test_key or "").strip()
        if source:
            sources[inp.field_key] = source
    return sources, labels


def compute_app_answer(
    rec: CustomFormula,
    inputs: dict[str, Any],
    ctx: Optional[dict[str, float]] = None,
) -> tuple[str, float]:
    """Run the formula and return display + numeric result (expression kind only)."""
    if _normalize_formula_kind(rec.formula_kind) != FORMULA_KIND_EXPRESSION:
        raise ValueError("Validation trials apply only to math expression formulas.")
    field_keys = _formula_field_keys(rec)
    prior_sources, prior_labels = prior_binding(rec.inputs)
    display, numeric = calculate_custom(
        rec.expression,
        inputs,
        ctx or {},
        field_keys,
        use_dry_basis=rec.use_dry_basis,
        moisture_input_key=rec.moisture_input_key,
        prior_sources=prior_sources,
        prior_labels=prior_labels,
    )
    if numeric is None:
        raise ValueError("Formula did not produce a numeric result.")
    return display, float(numeric)


def _definition_changed(
    existing: CustomFormula,
    formula_display: str,
    expression: str,
    inputs: list[CustomFormulaInput],
    use_dry_basis: bool,
    moisture_input_key: Optional[str],
    *,
    formula_kind: Optional[str] = None,
) -> bool:
    if (existing.formula_display or "").strip() != (formula_display or "").strip():
        return True
    if (existing.expression or "").strip() != (expression or "").strip():
        return True
    if formula_kind is not None and _normalize_formula_kind(existing.formula_kind) != _normalize_formula_kind(
        formula_kind
    ):
        return True
    if bool(existing.use_dry_basis) != bool(use_dry_basis):
        return True
    if (existing.moisture_input_key or "").strip() != (moisture_input_key or "").strip():
        return True
    old_sig = sorted(
        (
            i.field_key,
            i.label,
            i.unit,
            i.field_type,
            tuple(i.choices or []),
            (i.source_test_key or ""),
        )
        for i in existing.inputs
    )
    new_sig = sorted(
        (
            i.field_key,
            i.label,
            i.unit,
            i.field_type,
            tuple(i.choices or []),
            (i.source_test_key or ""),
        )
        for i in inputs
    )
    return old_sig != new_sig


def _header_to_formula(row: tuple, inputs: list[CustomFormulaInput]) -> CustomFormula:
    trials_raw = row[14] if len(row) > 14 else "[]"
    kind = row[15] if len(row) > 15 else FORMULA_KIND_EXPRESSION
    version_label = (row[16] if len(row) > 16 else "Default") or "Default"
    base_key = (row[17] if len(row) > 17 else None) or row[1]
    return CustomFormula(
        id=int(row[0]),
        test_key=row[1],
        name=row[2],
        method=row[3] or "",
        unit=row[4] or "",
        category=row[5],
        package_type=row[6],
        formula_display=row[7],
        expression=row[8] or "",
        formula_kind=_normalize_formula_kind(kind),
        version_label=version_label,
        base_test_key=base_key,
        use_dry_basis=bool(row[9]),
        moisture_input_key=row[10],
        is_active=bool(row[11]),
        is_validated=bool(row[13]) if len(row) > 13 else False,
        current_version_no=int(row[12]),
        validation_trials=_load_validation_trials(trials_raw),
        inputs=inputs,
    )


def _load_inputs(formula_id: int) -> list[CustomFormulaInput]:
    sql = """
        SELECT id, field_key, label, unit, required, field_type, choices_json, sort_order,
               source_test_key
          FROM custom_formula_inputs
         WHERE formula_id = %s
         ORDER BY sort_order, field_key
    """
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (formula_id,))
                rows = cur.fetchall()
    except Exception:  # noqa: BLE001
        return []
    return [_row_to_input(r) for r in rows]


def get_formula(formula_id: int) -> Optional[CustomFormula]:
    sql = f"""
        SELECT {_FORMULA_SELECT.strip()}
          FROM custom_formulas
         WHERE id = %s
    """
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (formula_id,))
                row = cur.fetchone()
    except Exception:  # noqa: BLE001
        return None
    if not row:
        return None
    inputs = _load_inputs(int(row[0]))
    return _header_to_formula(row, inputs)


def list_formulas(
    *,
    category: Optional[str] = None,
    package_type: Optional[str] = None,
    active_only: bool = True,
    limit: int = 500,
) -> list[CustomFormula]:
    clauses: list[str] = []
    params: list[Any] = []
    if active_only:
        clauses.append("is_active = TRUE")
        clauses.append("is_validated = TRUE")
    if category:
        clauses.append("category = %s")
        params.append(normalize_sample_category(category))
    ptype = normalize_package_type(package_type) if package_type else None
    if ptype:
        clauses.append("package_type = %s")
        params.append(ptype)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    lim = max(1, min(int(limit), 1000))
    sql = f"""
        SELECT {_FORMULA_SELECT.strip()}
          FROM custom_formulas
         {where}
         ORDER BY lower(base_test_key), lower(version_label), id
         LIMIT %s
    """
    params.append(lim)
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, tuple(params))
                rows = cur.fetchall()
    except Exception:  # noqa: BLE001
        return []
    formulas: list[CustomFormula] = []
    for row in rows:
        fid = int(row[0])
        formulas.append(_header_to_formula(row, _load_inputs(fid)))
    return formulas


def is_catalog_custom_primary(rec: CustomFormula) -> bool:
    """True when this row is the assignable custom test (not an alternate version row)."""
    base = rec.base_test_key or rec.test_key
    return base.startswith("custom_") and rec.test_key == base


def list_versions_for_base(base_test_key: str, *, active_only: bool = True) -> list[CustomFormula]:
    """Active formula versions attached to an assigned test key."""
    bk = (base_test_key or "").strip()
    if not bk:
        return []
    clauses = ["base_test_key = %s"]
    params: list[Any] = [bk]
    if active_only:
        clauses.append("is_active = TRUE")
        clauses.append("is_validated = TRUE")
    where = " AND ".join(clauses)
    sql = f"""
        SELECT {_FORMULA_SELECT.strip()}
          FROM custom_formulas
         WHERE {where}
         ORDER BY lower(version_label), id
    """
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, tuple(params))
                rows = cur.fetchall()
    except Exception:  # noqa: BLE001
        return []
    out: list[CustomFormula] = []
    for row in rows:
        fid = int(row[0])
        out.append(_header_to_formula(row, _load_inputs(fid)))
    return out


def list_formula_options(test_key: str) -> list[FormulaOption]:
    """Options shown to the analyst for one assigned test."""
    from services.protocols.test_catalog import TEST_CATALOG

    tk = (test_key or "").strip()
    options: list[FormulaOption] = []
    if tk in TEST_CATALOG:
        options.append(FormulaOption(None, "Inbuilt", is_inbuilt=True))
    for rec in list_versions_for_base(tk, active_only=True):
        label = (rec.version_label or rec.name or f"Formula #{rec.id}").strip()
        options.append(FormulaOption(rec.id, label, is_inbuilt=False))
    if not options and tk.startswith("custom_"):
        primary = get_formula_by_test_key(tk)
        if primary is not None and primary.is_active and primary.is_validated:
            label = (primary.version_label or primary.name).strip()
            options.append(FormulaOption(primary.id, label, is_inbuilt=False))
    return options


def get_formula_by_test_key(test_key: str) -> Optional[CustomFormula]:
    """Load a custom formula row by its unique test_key."""
    sql = f"""
        SELECT {_FORMULA_SELECT.strip()}
          FROM custom_formulas
         WHERE test_key = %s
         LIMIT 1
    """
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, ((test_key or "").strip(),))
                row = cur.fetchone()
    except Exception:  # noqa: BLE001
        return None
    if not row:
        return None
    return _header_to_formula(row, _load_inputs(int(row[0])))


def resolve_lab_test(test_key: str, formula_id: Optional[int] = None) -> LabTest:
    """Worksheet definition for an assigned test and optional selected formula version."""
    from services.protocols.test_catalog import TEST_CATALOG, get_test

    tk = (test_key or "").strip()
    if formula_id is not None:
        rec = get_formula(formula_id)
        if rec is None:
            raise ValueError(f"Formula #{formula_id} was not found.")
        base = rec.base_test_key or rec.test_key
        if base != tk:
            raise ValueError(f"Formula #{formula_id} does not apply to test {tk}.")
        return build_lab_test(rec, assignment_key=tk)
    if tk in TEST_CATALOG:
        return get_test(tk)
    return get_test(tk)


def custom_formulas_for_scope(category: str) -> list[CustomFormula]:
    """Active custom tests assignable at Reception (one row per custom base key)."""
    cat = normalize_sample_category(category)
    return [
        f for f in list_formulas(category=cat, active_only=True) if is_catalog_custom_primary(f)
    ]


def formula_snapshot(formula_id: int) -> dict[str, Any]:
    rec = get_formula(formula_id)
    if rec is None:
        return {}
    return {
        "formula_id": rec.id,
        "test_key": rec.test_key,
        "name": rec.name,
        "method": rec.method,
        "unit": rec.unit,
        "category": rec.category,
        "package_type": rec.package_type,
        "formula_display": rec.formula_display,
        "expression": rec.expression,
        "formula_kind": rec.formula_kind,
        "version_label": rec.version_label,
        "base_test_key": rec.base_test_key,
        "use_dry_basis": rec.use_dry_basis,
        "moisture_input_key": rec.moisture_input_key,
        "version_no": rec.current_version_no,
        "is_active": rec.is_active,
        "is_validated": rec.is_validated,
        "validation_trials": list(rec.validation_trials),
        "inputs": [
            {
                "field_key": i.field_key,
                "label": i.label,
                "unit": i.unit,
                "required": i.required,
                "field_type": i.field_type,
                "choices": list(i.choices),
                "sort_order": i.sort_order,
                "source_test_key": i.source_test_key,
            }
            for i in rec.inputs
        ],
    }


def build_lab_test(rec: CustomFormula, *, assignment_key: Optional[str] = None) -> LabTest:
    """Convert a DB record into a runtime LabTest with dynamic calculator."""
    kind = _normalize_formula_kind(rec.formula_kind)
    input_fields = [
        InputField(
            key=i.field_key,
            label=i.label,
            unit=i.unit,
            required=i.required,
            field_type=i.field_type,
            choices=list(i.choices),
            source_test_key=(i.source_test_key or "").strip(),
        )
        for i in rec.inputs
    ]
    field_keys = [i.field_key for i in rec.inputs]
    if kind == FORMULA_KIND_EXPRESSION and rec.use_dry_basis:
        has_moisture_field = any(
            (i.field_key or "").lower() in ("moisture_pct", rec.moisture_input_key or "")
            for i in rec.inputs
        )
        if not has_moisture_field and not rec.moisture_input_key:
            input_fields.append(
                InputField(
                    "moisture_pct",
                    "Moisture % (if not already saved)",
                    "%",
                    False,
                )
            )

    expression = rec.expression
    use_dry = rec.use_dry_basis
    moisture_key = rec.moisture_input_key
    all_keys = [f.key for f in input_fields]
    prior_sources, prior_labels = prior_binding(rec.inputs)
    catalog_key = (assignment_key or rec.base_test_key or rec.test_key).strip()

    def _calculate_expression(
        inputs: dict[str, Any],
        ctx: dict[str, float],
    ) -> tuple[str, Optional[float]]:
        display, numeric = calculate_custom(
            expression,
            inputs,
            ctx,
            all_keys,
            use_dry_basis=use_dry,
            moisture_input_key=moisture_key,
            prior_sources=prior_sources,
            prior_labels=prior_labels,
        )
        return display, numeric

    def _calculate_single_value(
        inputs: dict[str, Any],
        _ctx: dict[str, float],
    ) -> tuple[str, Optional[float]]:
        if not rec.inputs:
            raise ValueError("Formula has no input field.")
        key = rec.inputs[0].field_key
        raw = inputs.get(key)
        if raw is None or str(raw).strip() == "":
            raise ValueError(f"Missing value: {key}")
        val = str(raw).strip()
        if (rec.inputs[0].field_type or "number") == "number":
            from services.number_format import parse_comparison_result

            shown = parse_comparison_result(val)
            if shown is not None:
                return shown, None
            try:
                return val, float(val)
            except ValueError as exc:
                raise ValueError("Enter a number or a limit such as <1") from exc
        return val, None

    def _calculate_status(
        inputs: dict[str, Any],
        _ctx: dict[str, float],
    ) -> tuple[str, Optional[float]]:
        if not rec.inputs:
            raise ValueError("Formula has no status field.")
        key = rec.inputs[0].field_key
        val = str(inputs.get(key) or "").strip()
        if not val:
            raise ValueError(f"Missing value: {key}")
        allowed = list(rec.inputs[0].choices or [])
        if allowed and val not in allowed:
            raise ValueError(f"Invalid choice for {key}")
        return val, None

    if kind == FORMULA_KIND_SINGLE_VALUE:
        calc_fn = _calculate_single_value
    elif kind == FORMULA_KIND_STATUS:
        calc_fn = _calculate_status
    else:
        calc_fn = _calculate_expression

    number_single_value = (
        kind == FORMULA_KIND_SINGLE_VALUE
        and bool(rec.inputs)
        and (rec.inputs[0].field_type or "number") == "number"
    )
    return LabTest(
        key=catalog_key,
        name=rec.name,
        method=rec.method,
        unit=rec.unit,
        formula_display=rec.formula_display,
        inputs=input_fields,
        calculate=calc_fn,
        categories=[rec.category],
        accepts_comparison=number_single_value,
    )


def load_custom_lab_tests() -> dict[str, LabTest]:
    """Load assignable custom tests (primary rows only) as LabTest objects (cached)."""
    global _cache  # noqa: PLW0603
    if _cache is not None:
        return _cache
    tests: dict[str, LabTest] = {}
    for rec in list_formulas(active_only=True):
        if not is_catalog_custom_primary(rec):
            continue
        base = rec.base_test_key or rec.test_key
        tests[base] = build_lab_test(rec, assignment_key=base)
    _cache = tests
    return tests


def validation_state(formula_id: int) -> dict[str, Any]:
    """Current validation progress for a draft formula."""
    rec = get_formula(formula_id)
    if rec is None:
        raise ValueError(f"Custom formula #{formula_id} was not found.")
    trials = list(rec.validation_trials)
    matched = [t for t in trials if t.get("matched")]
    completed = len(matched)
    if completed >= VALIDATION_TRIAL_COUNT:
        current_trial = VALIDATION_TRIAL_COUNT
    else:
        current_trial = completed + 1
    can_activate = completed >= VALIDATION_TRIAL_COUNT and all(
        t.get("matched") for t in trials[:VALIDATION_TRIAL_COUNT]
    )
    next_mode = (
        trial_mode_for_index(current_trial)
        if completed < VALIDATION_TRIAL_COUNT
        else trial_mode_for_index(VALIDATION_TRIAL_COUNT)
    )
    return {
        "current_trial": current_trial,
        "completed_matches": completed,
        "trials": trials,
        "can_activate": can_activate,
        "next_mode": next_mode,
        "total_trials": VALIDATION_TRIAL_COUNT,
    }


def reset_validation(formula_id: int, actor=None) -> None:
    """Clear all validation trials and return formula to draft."""
    sql = """
        UPDATE custom_formulas
           SET validation_trials_json = '[]',
               is_validated = FALSE,
               is_active = FALSE,
               updated_at = NOW()
         WHERE id = %s
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (formula_id,))
    invalidate_cache()
    log_from_user(
        actor,
        "custom_formula.validation_reset",
        ENTITY_TABLE,
        formula_id,
        details="validation trials cleared",
    )


def record_validation_trial(
    formula_id: int,
    inputs: dict[str, Any],
    admin_answer: str,
    *,
    moisture_pct: Optional[str] = None,
    actor=None,
) -> dict[str, Any]:
    """
    Check one validation trial. On match, append trial; on mismatch, reset all trials.
    """
    rec = get_formula(formula_id)
    if rec is None:
        raise ValueError(f"Custom formula #{formula_id} was not found.")
    if _normalize_formula_kind(rec.formula_kind) != FORMULA_KIND_EXPRESSION:
        raise ValueError("Validation trials apply only to math expression formulas.")
    if rec.is_validated and rec.is_active:
        raise ValueError("Formula is already validated and active.")

    trials = list(rec.validation_trials)
    if len(trials) >= VALIDATION_TRIAL_COUNT:
        raise ValueError("All 6 validation trials are already complete.")

    trial_no = len(trials) + 1
    mode = trial_mode_for_index(trial_no)
    trial_inputs = dict(inputs)
    if moisture_pct and str(moisture_pct).strip():
        trial_inputs["moisture_pct"] = moisture_pct

    ctx: dict[str, float] = {}
    if rec.use_dry_basis and str(trial_inputs.get("moisture_pct") or "").strip():
        ctx["moisture"] = float(trial_inputs["moisture_pct"])

    app_display, app_numeric = compute_app_answer(rec, trial_inputs, ctx)

    if not answers_match(admin_answer, app_numeric):
        reset_validation(formula_id, actor=actor)
        raise ValueError(
            f"Answers do not match (calculator: {admin_answer}, "
            f"app: {app_display}). All validation trials have been reset."
        )

    trial_record = {
        "trial_no": trial_no,
        "mode": mode,
        "inputs": {k: str(v) for k, v in trial_inputs.items()},
        "admin_answer": str(admin_answer).strip(),
        "app_answer": app_numeric,
        "app_display": app_display,
        "matched": True,
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }
    trials.append(trial_record)

    sql = """
        UPDATE custom_formulas
           SET validation_trials_json = %s,
               updated_at = NOW()
         WHERE id = %s
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (json.dumps(trials), formula_id))

    log_from_user(
        actor,
        "custom_formula.validation_trial",
        ENTITY_TABLE,
        formula_id,
        details=f"trial {trial_no} matched",
    )
    return validation_state(formula_id)


def activate_formula(formula_id: int, actor=None) -> CustomFormula:
    """Activate a formula (6 trials for expressions; direct for other kinds)."""
    rec = get_formula(formula_id)
    if rec is None:
        raise ValueError(f"Custom formula #{formula_id} was not found.")
    if _normalize_formula_kind(rec.formula_kind) == FORMULA_KIND_EXPRESSION:
        return activate_validated_formula(formula_id, actor=actor)
    return _activate_non_expression_formula(formula_id, actor=actor)


def _activate_non_expression_formula(formula_id: int, actor=None) -> CustomFormula:
    rec = get_formula(formula_id)
    if rec is None:
        raise ValueError(f"Custom formula #{formula_id} was not found.")
    if rec.is_validated and rec.is_active:
        return rec
    _ensure_unique_active_version_label(rec.base_test_key, rec.version_label, exclude_id=formula_id)
    sql = """
        UPDATE custom_formulas
           SET is_validated = TRUE,
               is_active = TRUE,
               updated_at = NOW()
         WHERE id = %s
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (formula_id,))
    invalidate_cache()
    activated = get_formula(formula_id)
    if activated is None:
        raise RuntimeError("Formula activation succeeded but reload failed.")
    log_from_user(
        actor,
        "custom_formula.activate",
        ENTITY_TABLE,
        formula_id,
        details=f"{activated.base_test_key} / {activated.version_label}",
    )
    return activated


def _ensure_unique_active_version_label(
    base_test_key: str,
    version_label: str,
    *,
    exclude_id: Optional[int] = None,
) -> None:
    label = (version_label or "").strip()
    if not label:
        raise ValueError("Version label is required.")
    sql = """
        SELECT id FROM custom_formulas
         WHERE base_test_key = %s
           AND lower(trim(version_label)) = lower(trim(%s))
           AND is_active = TRUE
           AND is_validated = TRUE
    """
    params: list[Any] = [base_test_key, label]
    if exclude_id is not None:
        sql += " AND id <> %s"
        params.append(exclude_id)
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, tuple(params))
            row = cur.fetchone()
    if row:
        raise ValueError(
            f"An active formula version labeled “{label}” already exists for {base_test_key}."
        )


def activate_validated_formula(formula_id: int, actor=None) -> CustomFormula:
    """Activate expression formula after 6 successful validation trials."""
    rec = get_formula(formula_id)
    if rec is not None and _normalize_formula_kind(rec.formula_kind) != FORMULA_KIND_EXPRESSION:
        raise ValueError("Use activate_formula for non-expression formulas.")
    state = validation_state(formula_id)
    if not state["can_activate"]:
        raise ValueError(
            f"Complete {VALIDATION_TRIAL_COUNT} matching validation trials first "
            f"({state['completed_matches']}/{VALIDATION_TRIAL_COUNT} done)."
        )
    if rec is not None:
        _ensure_unique_active_version_label(
            rec.base_test_key,
            rec.version_label,
            exclude_id=formula_id,
        )
    sql = """
        UPDATE custom_formulas
           SET is_validated = TRUE,
               is_active = TRUE,
               updated_at = NOW()
         WHERE id = %s
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (formula_id,))
    invalidate_cache()
    rec = get_formula(formula_id)
    if rec is None:
        raise RuntimeError("Formula activation succeeded but reload failed.")
    log_from_user(
        actor,
        "custom_formula.activate",
        ENTITY_TABLE,
        formula_id,
        details=rec.test_key,
    )
    return rec


def create_formula(
    name: str,
    method: str,
    unit: str,
    category: str,
    package_type: Optional[str],
    formula_display: str,
    expression: str,
    inputs: list[CustomFormulaInput],
    *,
    use_dry_basis: bool = False,
    moisture_input_key: Optional[str] = None,
    formula_kind: str = FORMULA_KIND_EXPRESSION,
    version_label: str = "Default",
    base_test_key: Optional[str] = None,
    actor=None,
) -> CustomFormula:
    """Create a new custom formula draft (not active until validated or activated)."""
    title = (name or "").strip()
    if not title:
        raise ValueError("Test name is required.")
    display = (formula_display or "").strip()
    expr = (expression or "").strip()
    if not display:
        raise ValueError("Formula display text is required.")
    kind = _normalize_formula_kind(formula_kind)
    label = (version_label or "Default").strip() or "Default"
    cat, ptype = _validate_scope(category, package_type)
    attach_base = (base_test_key or "").strip()
    cleaned_inputs = _validate_inputs(inputs, own_test_key=attach_base)
    _validate_kind_inputs(kind, expr, cleaned_inputs, use_dry_basis=use_dry_basis)

    insert_formula = """
        INSERT INTO custom_formulas (
            test_key, name, method, unit, category, package_type,
            formula_display, expression, formula_kind, version_label, base_test_key,
            use_dry_basis, moisture_input_key,
            current_version_no, is_active, is_validated,
            validation_trials_json
        )
        VALUES (
            'pending', %s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending',
            %s, %s, 1, FALSE, FALSE, '[]'
        )
        RETURNING id
    """
    update_keys = """
        UPDATE custom_formulas
           SET test_key = %s,
               base_test_key = %s
         WHERE id = %s
    """

    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                insert_formula,
                (
                    title,
                    (method or "").strip(),
                    (unit or "").strip(),
                    cat,
                    ptype,
                    display,
                    expr if kind == FORMULA_KIND_EXPRESSION else "",
                    kind,
                    label,
                    bool(use_dry_basis) if kind == FORMULA_KIND_EXPRESSION else False,
                    (moisture_input_key or "").strip() or None,
                ),
            )
            row = cur.fetchone()
            formula_id = int(row[0])
            test_key = f"custom_{formula_id}"
            resolved_base = attach_base or test_key
            if attach_base:
                from services.protocols.test_catalog import TEST_CATALOG

                if attach_base not in TEST_CATALOG and not attach_base.startswith("custom_"):
                    raise ValueError(f"Unknown base test key: {attach_base}")
            cur.execute(update_keys, (test_key, resolved_base, formula_id))
            for order, inp in enumerate(cleaned_inputs):
                _insert_formula_input(cur, formula_id, inp, order)

    invalidate_cache()
    log_from_user(
        actor,
        "custom_formula.create",
        ENTITY_TABLE,
        formula_id,
        details=f"{test_key} / {title}",
    )
    created = get_formula(formula_id)
    if created is None:
        raise RuntimeError("Custom formula created but reload failed.")
    return created


def update_formula(
    formula_id: int,
    name: str,
    method: str,
    unit: str,
    formula_display: str,
    expression: str,
    inputs: list[CustomFormulaInput],
    edit_reason: str,
    *,
    use_dry_basis: bool = False,
    moisture_input_key: Optional[str] = None,
    formula_kind: Optional[str] = None,
    version_label: Optional[str] = None,
    actor=None,
) -> CustomFormula:
    """Update custom formula; archives prior state as a new version when validated."""
    existing = get_formula(formula_id)
    if existing is None:
        raise ValueError(f"Custom formula #{formula_id} was not found.")
    if existing.is_validated and not existing.is_active:
        raise ValueError("Cannot update a deactivated formula. Reactivate is not supported.")

    if existing.is_validated:
        validate_edit_reason(edit_reason)
    elif not (edit_reason or "").strip():
        edit_reason = "Draft definition update"

    title = (name or "").strip()
    if not title:
        raise ValueError("Test name is required.")
    display = (formula_display or "").strip()
    expr = (expression or "").strip()
    if not display:
        raise ValueError("Formula display is required.")
    kind = _normalize_formula_kind(formula_kind or existing.formula_kind)
    label = (version_label or existing.version_label or "Default").strip() or "Default"
    own_key = (existing.base_test_key or existing.test_key or "").strip()
    cleaned_inputs = _validate_inputs(inputs, own_test_key=own_key)
    _validate_kind_inputs(kind, expr, cleaned_inputs, use_dry_basis=use_dry_basis)
    if kind != FORMULA_KIND_EXPRESSION:
        expr = ""
        use_dry_basis = False
        moisture_input_key = None

    definition_changed = _definition_changed(
        existing,
        display,
        expr,
        cleaned_inputs,
        use_dry_basis,
        moisture_input_key,
        formula_kind=kind,
    )

    if existing.is_validated:
        save_version(
            ENTITY_TABLE,
            formula_id,
            formula_snapshot(formula_id),
            edit_reason,
            actor=actor,
        )
        new_version = existing.current_version_no + 1

        if definition_changed:
            deactivate_sql = """
                UPDATE custom_formulas
                   SET is_active = FALSE, updated_at = NOW()
                 WHERE id = %s
            """
            insert_formula = """
                INSERT INTO custom_formulas (
                    test_key, name, method, unit, category, package_type,
                    formula_display, expression, formula_kind, version_label, base_test_key,
                    use_dry_basis, moisture_input_key,
                    current_version_no, is_active, is_validated,
                    validation_trials_json
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE, TRUE, %s)
                RETURNING id
            """
            base = existing.base_test_key or existing.test_key
            primary_row = existing.test_key == base
            with get_db() as conn:
                with conn.cursor() as cur:
                    cur.execute(deactivate_sql, (formula_id,))
                    cur.execute(
                        insert_formula,
                        (
                            "pending",
                            title,
                            (method or "").strip(),
                            (unit or "").strip(),
                            existing.category,
                            None,
                            display,
                            expr,
                            kind,
                            label,
                            base,
                            bool(use_dry_basis),
                            (moisture_input_key or "").strip() or None,
                            new_version,
                            json.dumps(existing.validation_trials),
                        ),
                    )
                    new_row = cur.fetchone()
                    new_formula_id = int(new_row[0])
                    new_test_key = base if primary_row else f"custom_{new_formula_id}"
                    cur.execute(
                        "UPDATE custom_formulas SET test_key = %s WHERE id = %s",
                        (new_test_key, new_formula_id),
                    )
                    for order, inp in enumerate(cleaned_inputs):
                        _insert_formula_input(cur, new_formula_id, inp, order)
            from services.formula_layouts import copy_formula_layout

            copy_formula_layout(formula_id, new_formula_id)
            invalidate_cache()
            log_from_user(
                actor,
                "custom_formula.update",
                ENTITY_TABLE,
                new_formula_id,
                details=f"v{new_version} from #{formula_id}",
                edit_reason=edit_reason,
            )
            updated = get_formula(new_formula_id)
            if updated is None:
                raise RuntimeError("Formula update succeeded but reload failed.")
            return updated
    else:
        new_version = existing.current_version_no

    update_sql = """
        UPDATE custom_formulas
           SET name = %s,
               method = %s,
               unit = %s,
               formula_display = %s,
               expression = %s,
               formula_kind = %s,
               version_label = %s,
               use_dry_basis = %s,
               moisture_input_key = %s,
               current_version_no = %s,
               updated_at = NOW()
         WHERE id = %s
    """
    delete_inputs = "DELETE FROM custom_formula_inputs WHERE formula_id = %s"
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                update_sql,
                (
                    title,
                    (method or "").strip(),
                    (unit or "").strip(),
                    display,
                    expr,
                    kind,
                    label,
                    bool(use_dry_basis),
                    (moisture_input_key or "").strip() or None,
                    new_version,
                    formula_id,
                ),
            )
            cur.execute(delete_inputs, (formula_id,))
            for order, inp in enumerate(cleaned_inputs):
                _insert_formula_input(cur, formula_id, inp, order)

    if definition_changed:
        reset_validation(formula_id, actor=actor)

    invalidate_cache()
    log_from_user(
        actor,
        "custom_formula.update",
        ENTITY_TABLE,
        formula_id,
        details=f"v{new_version} / {existing.test_key}",
        edit_reason=edit_reason,
    )
    updated = get_formula(formula_id)
    if updated is None:
        raise RuntimeError("Custom formula update succeeded but reload failed.")
    return updated


def deactivate_formula(formula_id: int, actor=None) -> None:
    existing = get_formula(formula_id)
    if existing is None:
        raise ValueError(f"Custom formula #{formula_id} was not found.")
    sql = """
        UPDATE custom_formulas
           SET is_active = FALSE, updated_at = NOW()
         WHERE id = %s
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (formula_id,))
    invalidate_cache()
    log_from_user(
        actor,
        "custom_formula.deactivate",
        ENTITY_TABLE,
        formula_id,
        details=existing.test_key,
    )


def custom_formula_select_label(rec: CustomFormula) -> str:
    """Label for Reception multiselect. The method stays off the name."""
    return (rec.name or "").strip() or (rec.test_key or "").strip()


def custom_formula_select_map(formulas: list[CustomFormula]) -> dict[str, str]:
    """Map a display label to its test key. A repeated name keeps the key."""
    names = [custom_formula_select_label(rec) for rec in formulas]
    counts: dict[str, int] = {}
    for name in names:
        counts[name] = counts.get(name, 0) + 1
    mapped: dict[str, str] = {}
    for rec, name in zip(formulas, names):
        label = name if counts.get(name, 0) == 1 else f"{name} ({rec.test_key})"
        mapped[label] = rec.test_key
    return mapped
