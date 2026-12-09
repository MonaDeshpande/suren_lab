"""
services/parameter_master.py
----------------------------
Parameter names reception can print on a sample.

FSSAI, Basic Nutrition, and Detailed Nutrition are stored here with any
custom word reception types. Other is only the on-screen choice for a new word.
"""

from __future__ import annotations

from dataclasses import dataclass

from db.connection import get_db

PARAMETER_OTHER = "Other"
PINNED_PARAMETER_LABELS = (
    "FSSAI",
    "Basic Nutrition",
    "Detailed Nutrition",
)


@dataclass
class ParameterOption:
    id: int
    parameter_text: str


def _normalized_key(text: str) -> str:
    return (text or "").strip().lower()


def is_builtin_parameter(text: str) -> bool:
    """True for the Other choice, which is not a stored parameter name."""
    return _normalized_key(text) == PARAMETER_OTHER.casefold()


def merge_parameter_options(
    saved: list[str],
    *,
    current: str = "",
    other_label: str = PARAMETER_OTHER,
) -> list[str]:
    """
    Pinned names that are saved, then other saved names, then Other.

    A name already listed is not repeated. ``current`` is kept when it is an
    older value that is not in the saved list.
    """
    by_key: dict[str, str] = {}
    extras: list[str] = []
    pinned = {label.casefold() for label in PINNED_PARAMETER_LABELS}
    for label in saved:
        cleaned = (label or "").strip()
        if not cleaned or cleaned.casefold() == other_label.casefold():
            continue
        key = cleaned.casefold()
        if key in by_key:
            continue
        by_key[key] = cleaned
        if key not in pinned:
            extras.append(cleaned)
    head = [
        by_key[label.casefold()]
        for label in PINNED_PARAMETER_LABELS
        if label.casefold() in by_key
    ]
    options = head + extras
    current_text = (current or "").strip()
    if (
        current_text
        and current_text.casefold() not in {item.casefold() for item in options}
        and current_text.casefold() != other_label.casefold()
    ):
        options.append(current_text)
    if other_label and other_label.casefold() not in {item.casefold() for item in options}:
        options.append(other_label)
    return options


def list_parameters(*, active_only: bool = True, limit: int = 200) -> list[ParameterOption]:
    """Return parameter strings for dropdown population."""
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
    """Saved parameter names, excluding the Other sentinel."""
    return [
        row.parameter_text
        for row in list_parameters(limit=limit)
        if not is_builtin_parameter(row.parameter_text)
    ]


def parameter_select_value(label: str | None, options: list[str]) -> tuple[str, str]:
    """Dropdown value and Other text for a stored parameter."""
    text = (label or "").strip()
    direct = [item for item in options if item and item != PARAMETER_OTHER]
    if not text:
        return "", ""
    if text in direct:
        return text, ""
    return PARAMETER_OTHER, text


def parameter_dropdown_options(
    *,
    current: str = "",
    limit: int = 200,
) -> list[str]:
    """Dropdown options from parameter_master, with Other last."""
    saved = custom_parameter_labels(limit=limit)
    return merge_parameter_options(saved, current=current)


def resolved_parameter(
    choice: str | None,
    other_text: str | None,
    stored: str | None,
) -> tuple[str, bool]:
    """
    Return ``(label, invalid)``.

    Other requires typed text. A blank choice keeps a blank parameter.
    When the widget has not been created, the stored label is kept.
    """
    selected = (choice or "").strip()
    typed = (other_text or "").strip()
    saved = (stored or "").strip()
    if selected == PARAMETER_OTHER:
        if not typed:
            return "", True
        return typed, False
    if selected:
        return selected, False
    if choice is None and other_text is None:
        return saved, False
    return "", False


def get_or_create_parameter(text: str) -> ParameterOption:
    """Insert a parameter name. The Other sentinel is rejected."""
    cleaned = (text or "").strip()
    if not cleaned:
        raise ValueError("Parameter text is required.")
    if is_builtin_parameter(cleaned):
        raise ValueError("Other is not a stored parameter name.")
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
    Save a parameter name and return the canonical text.

    Other and blanks are returned unchanged and are not inserted.
    A database error leaves the typed text in place so request save can finish.
    """
    cleaned = (text or "").strip()
    if not cleaned or is_builtin_parameter(cleaned):
        return cleaned
    try:
        return get_or_create_parameter(cleaned).parameter_text
    except Exception:
        return cleaned
