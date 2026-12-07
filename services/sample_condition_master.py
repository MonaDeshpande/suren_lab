"""
services/sample_condition_master.py
-----------------------------------
Master list of sample-condition phrases for reception and reviewer.
"""

from __future__ import annotations

from dataclasses import dataclass

from db.connection import get_db


@dataclass
class SampleConditionOption:
    id: int
    condition_text: str


def _normalized_key(text: str) -> str:
    return (text or "").strip().lower()


def list_sample_conditions(
    *, active_only: bool = True, limit: int = 200
) -> list[SampleConditionOption]:
    """Return saved condition strings for the dropdown."""
    clauses = ["1=1"]
    if active_only:
        clauses.append("is_active = TRUE")
    sql = f"""
        SELECT id, condition_text
          FROM sample_condition_master
         WHERE {' AND '.join(clauses)}
         ORDER BY condition_text
         LIMIT %s
    """
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (max(1, min(limit, 500)),))
                rows = cur.fetchall()
    except Exception:
        return []
    return [
        SampleConditionOption(id=row[0], condition_text=row[1]) for row in rows
    ]


def search_sample_conditions(
    query: str, *, limit: int = 40
) -> list[SampleConditionOption]:
    """Search saved conditions. An empty query returns the alphabetical list."""
    cap = max(1, min(limit, 500))
    q = (query or "").strip()
    if not q:
        return list_sample_conditions(limit=cap)

    pattern = f"%{q}%"
    sql = """
        SELECT id, condition_text
          FROM sample_condition_master
         WHERE is_active = TRUE
           AND condition_text ILIKE %s
         ORDER BY condition_text
         LIMIT %s
    """
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (pattern, cap))
                rows = cur.fetchall()
    except Exception:
        return []
    return [
        SampleConditionOption(id=row[0], condition_text=row[1]) for row in rows
    ]


def get_or_create_sample_condition(text: str) -> SampleConditionOption:
    """Insert a condition when the user types one that is not in the list yet."""
    cleaned = (text or "").strip()
    if not cleaned:
        raise ValueError("Sample condition is required.")
    key = _normalized_key(cleaned)
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, condition_text
                  FROM sample_condition_master
                 WHERE normalized_key = %s AND is_active = TRUE
                """,
                (key,),
            )
            row = cur.fetchone()
            if row:
                return SampleConditionOption(id=row[0], condition_text=row[1])
            cur.execute(
                """
                INSERT INTO sample_condition_master (condition_text, normalized_key)
                VALUES (%s, %s)
                RETURNING id, condition_text
                """,
                (cleaned, key),
            )
            new_row = cur.fetchone()
    return SampleConditionOption(id=new_row[0], condition_text=new_row[1])


def condition_saved_on_sample(sample_id: int) -> str:
    """Condition reception stored on this sample, if any."""
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT COALESCE(verify_sample_condition, '')
                      FROM request_samples
                     WHERE id = %s
                    """,
                    (sample_id,),
                )
                row = cur.fetchone()
    except Exception:
        return ""
    if not row:
        return ""
    return str(row[0] or "").strip()
