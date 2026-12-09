"""
services/water_parameters.py
----------------------------
Potability / Other parameter for water samples only.
"""

from __future__ import annotations

WATER_PARAMETER_POTABILITY = "Potability"
WATER_PARAMETER_OTHER = "Other"
WATER_PARAMETER_OPTIONS = (
    WATER_PARAMETER_POTABILITY,
    WATER_PARAMETER_OTHER,
)


def resolved_water_parameter(
    choice: str | None,
    other_text: str | None,
    stored: str | None,
) -> tuple[str, bool]:
    """
    Return ``(label, invalid)``.

    Potability is the fixed choice. Other requires typed text.
    When no widget choice is present, a stored label other than Potability
    is that typed Other value.
    """
    selected = (choice or "").strip()
    typed = (other_text or "").strip()
    saved = (stored or "").strip()
    if selected == WATER_PARAMETER_OTHER:
        if not typed:
            return "", True
        return typed, False
    if selected == WATER_PARAMETER_POTABILITY:
        return WATER_PARAMETER_POTABILITY, False
    if selected:
        return selected, False
    if saved and saved != WATER_PARAMETER_POTABILITY and saved != WATER_PARAMETER_OTHER:
        return saved, False
    if saved == WATER_PARAMETER_OTHER:
        return "", True
    return WATER_PARAMETER_POTABILITY, False


def water_parameter_choice(
    label: str | None,
    *,
    known: list[str] | None = None,
) -> tuple[str, str]:
    """Dropdown value and Other text for a stored label."""
    text = (label or "").strip()
    known_labels = {
        (item or "").strip()
        for item in (known or [])
        if (item or "").strip() and (item or "").strip() != WATER_PARAMETER_OTHER
    }
    if not text or text == WATER_PARAMETER_POTABILITY:
        return WATER_PARAMETER_POTABILITY, ""
    if text == WATER_PARAMETER_OTHER:
        return WATER_PARAMETER_OTHER, ""
    if text in known_labels:
        return text, ""
    return WATER_PARAMETER_OTHER, text


def sync_water_sample_parameter(cur, sample_id: int, category: str, label: str) -> None:
    """Replace the water-parameter row, or delete it when the sample is not water."""
    from services.protocols.test_catalog import CATEGORY_WATER, normalize_category

    if normalize_category(category) != CATEGORY_WATER:
        cur.execute(
            "DELETE FROM water_sample_parameters WHERE sample_id = %s",
            (sample_id,),
        )
        return
    clean = (label or "").strip()
    if not clean:
        cur.execute(
            "DELETE FROM water_sample_parameters WHERE sample_id = %s",
            (sample_id,),
        )
        return
    is_other = clean.casefold() != WATER_PARAMETER_POTABILITY.casefold()
    cur.execute(
        """
        INSERT INTO water_sample_parameters (
            sample_id, parameter_label, is_other
        )
        VALUES (%s, %s, %s)
        ON CONFLICT (sample_id) DO UPDATE
           SET parameter_label = EXCLUDED.parameter_label,
               is_other = EXCLUDED.is_other,
               updated_at = NOW()
        """,
        (sample_id, clean, is_other),
    )
