"""
services/parameter_master.py
----------------------------
Master list of custom parameter names typed at Reception.

Built-in labels (FSSAI, nutrition packages, Potability, Other) stay in code
and are never inserted here.
"""

from __future__ import annotations

from dataclasses import dataclass

from db.connection import get_db

PARAMETER_OTHER = "Other"
BUILTIN_PARAMETER_LABELS = frozenset(
    {
        "FSSAI",
        "Basic Nutrition",
        "Detailed Nutrition",
        "Potability",
        PARAMETER_OTHER,
    }
)
_BUILTIN_KEYS = frozenset(label.casefold() for label in BUILTIN_PARAMETER_LABELS)


@dataclass
class ParameterOption:
    id: int
    parameter_text: str


def _normalized_key(text: str) -> str:
    return (text or "").strip().lower()


def is_builtin_parameter(text: str) -> bool:
    """True for fixed labels that must not be stored in parameter_master."""
    return _normalized_key(text) in _BUILTIN_KEYS


def merge_parameter_options(
    builtins: list[str],
    saved: list[str],
    *,
    other_label: str = PARAMETER_OTHER,
) -> list[str]:
    """
    Built-in labels first, then saved custom names, with Other last.

    A saved name that matches a built-in is not repeated.
    """
    head: list[str] = []
    seen: set[str] = set()
    for label in builtins:
        cleaned = (label or "").strip()
        if not cleaned or cleaned == other_label:
            continue
        key = cleaned.casefold()
        if key in seen:
            continue
        seen.add(key)
        head.append(cleaned)
    customs: list[str] = []
    for label in saved:
        cleaned = (label or "").strip()
        if not cleaned or is_builtin_parameter(cleaned):
            continue
        key = cleaned.casefold()
        if key in seen:
            continue
        seen.add(key)
        customs.append(cleaned)
    options = head + customs
    if other_label and other_label.casefold() not in seen:
        options.append(other_label)
    return options


def list_parameters(*, active_only: bool = True, limit: int = 200) -> list[ParameterOption]:
    """Return custom parameter strings for dropdown population."""
    clauses = ["1=1"]
    if active_only:
        clauses.append("is_active = TRUE")
    sql = f"""
        SELECT id, parameter_text
          FROM parameter_master
         WHERE {' AND '.join(clauses)}
         ORDER BY parameter_text
         LIMIT %s
    """
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (max(1, min(limit, 500)),))
                rows = cur.fetchall()
    except Exception:
        return []
    return [ParameterOption(id=row[0], parameter_text=row[1]) for row in rows]


def custom_parameter_labels(*, limit: int = 200) -> list[str]:
    """Saved custom names, excluding any built-in that slipped into the table."""
    return [
        row.parameter_text
        for row in list_parameters(limit=limit)
        if not is_builtin_parameter(row.parameter_text)
    ]


def parameter_select_value(label: str | None, options: list[str]) -> tuple[str, str]:
    """Dropdown value and Other text for a stored custom parameter."""
    text = (label or "").strip()
    direct = [item for item in options if item and item != PARAMETER_OTHER]
    if not text:
        return "", ""
    if text in direct:
        return text, ""
    return PARAMETER_OTHER, text


def parameter_dropdown_options(
    builtins: list[str],
    *,
    current: str = "",
    limit: int = 200,
) -> list[str]:
    """Dropdown options: built-ins, saved customs, Other, plus the current value."""
    options = merge_parameter_options(builtins, custom_parameter_labels(limit=limit))
    current_text = (current or "").strip()
    if (
        current_text
        and current_text not in options
        and not is_builtin_parameter(current_text)
    ):
        other = PARAMETER_OTHER if PARAMETER_OTHER in options else ""
        head = [item for item in options if item != PARAMETER_OTHER]
        options = head + [current_text] + ([other] if other else [])
    return options


def get_or_create_parameter(text: str) -> ParameterOption:
    """Insert a custom parameter. Built-in labels are rejected."""
    cleaned = (text or "").strip()
    if not cleaned:
        raise ValueError("Parameter text is required.")
    if is_builtin_parameter(cleaned):
        raise ValueError("Built-in parameter labels are not stored.")
    key = _normalized_key(cleaned)
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, parameter_text
                  FROM parameter_master
                 WHERE normalized_key = %s AND is_active = TRUE
                """,
                (key,),
            )
            row = cur.fetchone()
            if row:
                return ParameterOption(id=row[0], parameter_text=row[1])
            cur.execute(
                """
                INSERT INTO parameter_master (parameter_text, normalized_key)
                VALUES (%s, %s)
                RETURNING id, parameter_text
                """,
                (cleaned, key),
            )
            new_row = cur.fetchone()
    return ParameterOption(id=new_row[0], parameter_text=new_row[1])


def remember_custom_parameter(text: str) -> str:
    """
    Save a custom parameter name and return the canonical text.

    Built-in labels and blanks are returned unchanged and are not inserted.
    A database error leaves the typed text in place so request save can finish.
    """
    cleaned = (text or "").strip()
    if not cleaned or is_builtin_parameter(cleaned):
        return cleaned
    try:
        return get_or_create_parameter(cleaned).parameter_text
    except Exception:
        return cleaned
