"""
services/formula_eval.py
------------------------
Safe evaluation of Admin-defined math expressions for custom formulas.
"""

from __future__ import annotations

import re
from typing import Any, Optional

from simpleeval import DEFAULT_OPERATORS, simple_eval

_ALLOWED_OPS = dict(DEFAULT_OPERATORS)


def _parse_number(raw: Any, field_key: str) -> float:
    if raw is None or str(raw).strip() == "":
        raise ValueError(f"Missing value: {field_key}")
    try:
        return float(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid number for {field_key}") from exc


def _field_key_map(field_keys: list[str]) -> dict[str, str]:
    """Lowercase key -> canonical field key."""
    return {k.lower(): k for k in field_keys}


def build_numeric_names(
    inputs: dict[str, Any],
    field_keys: list[str],
    *,
    required_only: bool = False,
) -> dict[str, float]:
    """Map expression variable names to numeric values from inputs."""
    key_map = _field_key_map(field_keys)
    names: dict[str, float] = {}
    for raw_key, raw_val in inputs.items():
        canonical = key_map.get(str(raw_key).lower())
        if canonical is None:
            continue
        if raw_val is None or str(raw_val).strip() == "":
            continue
        names[canonical] = _parse_number(raw_val, canonical)
        names[canonical.lower()] = names[canonical]
    if required_only:
        return names
    return names


def moisture_for_dry_basis(
    ctx: dict[str, float],
    inputs: dict[str, Any],
    moisture_input_key: Optional[str] = None,
) -> float:
    """Resolve moisture % from prior results or optional worksheet input."""
    for key in ("moisture", "moisture"):
        val = ctx.get(key)
        if val is not None:
            return float(val)
    if moisture_input_key:
        key = moisture_input_key.strip()
        if key and str(inputs.get(key) or "").strip():
            return _parse_number(inputs.get(key), key)
    if str(inputs.get("moisture_pct") or "").strip():
        return _parse_number(inputs.get("moisture_pct"), "moisture_pct")
    raise ValueError("Moisture result required for dry-basis conversion")


def apply_dry_basis(wet: float, moisture: float) -> float:
    if moisture >= 100.0:
        raise ValueError("Moisture cannot be 100% or more for dry-basis conversion")
    return round(wet * 100.0 / (100.0 - moisture), 2)


def grouping_as_parentheses(expression: str) -> str:
    """Treat square brackets as grouping, the same as parentheses."""
    return (expression or "").replace("[", "(").replace("]", ")")


def evaluate_expression(expression: str, names: dict[str, float]) -> float:
    """Evaluate a math expression with variable names bound to numbers."""
    expr = grouping_as_parentheses((expression or "").strip())
    if not expr:
        raise ValueError("Formula expression is required.")
    try:
        result = simple_eval(expr, names=names, functions={}, operators=_ALLOWED_OPS)
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"Invalid formula expression: {exc}") from exc
    if not isinstance(result, (int, float)):
        raise ValueError("Formula expression must return a number.")
    if result != result:  # NaN
        raise ValueError("Formula result is not a valid number.")
    return float(result)


def _fill_prior_names(
    names: dict[str, float],
    ctx: dict[str, float],
    prior_sources: dict[str, str],
    *,
    required: bool,
    prior_labels: Optional[dict[str, str]] = None,
) -> None:
    """Fill empty prior-result variables from saved test results."""
    labels = prior_labels or {}
    for field_key, source in prior_sources.items():
        source_key = (source or "").strip()
        if not source_key:
            continue
        if field_key in names or str(field_key).lower() in names:
            continue
        raw = ctx.get(source_key)
        if raw is None:
            if required:
                label = labels.get(field_key) or field_key
                raise ValueError(
                    f"{label} is required. Save that test first, or enter the value."
                )
            continue
        number = float(raw)
        names[field_key] = number
        names[str(field_key).lower()] = number


def calculate_custom(
    expression: str,
    inputs: dict[str, Any],
    ctx: dict[str, float],
    field_keys: list[str],
    *,
    use_dry_basis: bool = False,
    moisture_input_key: Optional[str] = None,
    prior_sources: Optional[dict[str, str]] = None,
    prior_labels: Optional[dict[str, str]] = None,
) -> tuple[str, float]:
    """Run custom formula; optional dry-basis post-step.

    Typed inputs win. Empty prior fields are taken from ctx[source_test_key].
    """
    names = build_numeric_names(inputs, field_keys)
    _fill_prior_names(
        names,
        ctx,
        prior_sources or {},
        required=True,
        prior_labels=prior_labels,
    )
    apply_label_aliases(names, prior_labels or {})
    wet = evaluate_expression(expression, names)
    wet = round(wet, 2)
    if use_dry_basis:
        moisture = moisture_for_dry_basis(ctx, inputs, moisture_input_key)
        final = apply_dry_basis(wet, moisture)
        return f"{final}", final
    return f"{wet}", wet


def _fmt_num(value: float, places: int = 2) -> str:
    if places == 0:
        return str(int(round(value)))
    text = f"{value:.{places}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


_VAR_PATTERN = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\b")
_LABEL_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def is_label_identifier(label: str) -> bool:
    """True when a field label can be used as a math variable name."""
    return bool(_LABEL_NAME.fullmatch((label or "").strip()))


def expression_uses_input(field_key: str, label: str, expression: str) -> bool:
    """True when the expression mentions this field's key or one-word label."""
    used = expression_variable_names(expression)
    used_lower = {name.lower() for name in used}
    if (field_key or "").strip().lower() in used_lower:
        return True
    text = (label or "").strip()
    return bool(text) and is_label_identifier(text) and (
        text in used or text.lower() in used_lower
    )


def apply_label_aliases(names: dict[str, float], field_labels: dict[str, str]) -> None:
    """Copy each numeric value onto its one-word label, such as Protein or Fat."""
    for field_key, label in field_labels.items():
        alias = (label or "").strip()
        if not is_label_identifier(alias):
            continue
        if field_key in names:
            number = names[field_key]
        elif str(field_key).lower() in names:
            number = names[str(field_key).lower()]
        else:
            continue
        current = names.get(alias)
        if current is None:
            names[alias] = number


def expression_variable_names(expression: str) -> set[str]:
    """Variable tokens referenced in a math expression."""
    expr = (expression or "").strip()
    if not expr:
        return set()
    return set(_VAR_PATTERN.findall(expr))


def substitute_and_format(
    expression: str,
    inputs: dict[str, Any],
    field_keys: list[str],
    result_value: str = "",
    ctx: Optional[dict[str, float]] = None,
    prior_sources: Optional[dict[str, str]] = None,
    field_labels: Optional[dict[str, str]] = None,
) -> str:
    """Build a worked formula line by substituting numeric inputs."""
    expr = (expression or "").strip()
    if not expr:
        return ""
    names = build_numeric_names(inputs, field_keys)
    _fill_prior_names(
        names,
        ctx or {},
        prior_sources or {},
        required=False,
    )
    apply_label_aliases(names, field_labels or {})
    key_map = _field_key_map(field_keys)

    def replacer(match: re.Match[str]) -> str:
        token = match.group(0)
        if token in names:
            return _fmt_num(names[token])
        canonical = key_map.get(token.lower())
        if canonical and canonical in names:
            return _fmt_num(names[canonical])
        if token.lower() in names:
            return _fmt_num(names[token.lower()])
        return token

    worked = _VAR_PATTERN.sub(replacer, expr)
    ans = (result_value or "").strip()
    if ans:
        return f"{worked} = {ans}"
    try:
        val = evaluate_expression(expression, names)
        return f"{worked} = {_fmt_num(round(val, 2))}"
    except ValueError:
        return worked
