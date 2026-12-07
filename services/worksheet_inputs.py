"""
services/worksheet_inputs.py
----------------------------
Composite worksheet field defaults (e.g. dish + sample weights).
"""

from __future__ import annotations

from typing import Any


def _parse_num(value: Any) -> float | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _is_blank(value: Any) -> bool:
    return not str(value or "").strip()


def _sum_if_blank(
    target_key: str,
    inputs: dict[str, Any],
    component_keys: tuple[str, ...],
) -> dict[str, Any]:
    """Fill *target_key* with sum of components when target is empty."""
    out = dict(inputs)
    if not _is_blank(out.get(target_key)):
        return out
    parts = [_parse_num(out.get(k)) for k in component_keys]
    if any(p is None for p in parts):
        return out
    total = sum(parts)  # type: ignore[arg-type]
    out[target_key] = str(total)
    return out


_ADDED_SUGAR_FROM_TOTAL = ("sample_wt", "sugar_conc")


def borrow_added_sugar_inputs(
    inputs: dict[str, Any],
    total_sugar_inputs: dict[str, Any] | None,
) -> dict[str, Any]:
    """Copy blank sample weight and concentration from the saved Total Sugar test.

    Fehling and B.R. stay on Added Sugar: those readings are the reducing-sugar pair.
    """
    out = dict(inputs or {})
    source = total_sugar_inputs or {}
    for key in _ADDED_SUGAR_FROM_TOTAL:
        if str(out.get(key) or "").strip():
            continue
        borrowed = source.get(key)
        if borrowed is not None and str(borrowed).strip():
            out[key] = borrowed
    return out


def apply_composite_defaults(test_key: str, inputs: dict[str, Any]) -> dict[str, Any]:
    """
    Auto-fill composite weight fields from helper inputs.

    Analyst may edit the computed value; saved values are not overwritten.
    """
    out = dict(inputs or {})
    if test_key == "moisture":
        out = _sum_if_blank("w1", out, ("empty_dish", "w"))
        out = _sum_if_blank("w2", out, ("after_dry",))
    elif test_key in (
        "total_ash_wet",
        "total_ash",
        "acid_insoluble_ash",
        "sulphated_ash",
    ):
        out = _sum_if_blank("before_ign", out, ("w1", "w"))
        out = _sum_if_blank("w2", out, ("after_ign",))
    return out
