"""
services/test_specifications.py
-------------------------------
Specification lines a reviewer has saved for a catalog test.

Several active lines can exist for one test. The reviewer picks one of them
when making a food report. Admin deactivates a line that was typed by mistake.
"""

from __future__ import annotations

from db.connection import get_db


def list_active_specifications(test_key: str) -> list[str]:
    """Active specification lines for one test, oldest first."""
    key = (test_key or "").strip()
    if not key:
        return []
    sql = """
        SELECT specification_text
          FROM test_specifications
         WHERE test_key = %s
           AND is_active = TRUE
         ORDER BY id
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (key,))
            rows = cur.fetchall()
    return [str(row[0]).strip() for row in rows if str(row[0] or "").strip()]


def _find_active_id(cur, test_key: str, specification_text: str) -> int | None:
    cur.execute(
        """
        SELECT id
          FROM test_specifications
         WHERE test_key = %s
           AND lower(trim(specification_text)) = lower(trim(%s))
           AND is_active = TRUE
        """,
        (test_key, specification_text),
    )
    row = cur.fetchone()
    return int(row[0]) if row else None


def add_specification(test_key: str, specification_text: str) -> str:
    """Save a specification on a test. The same active text is not stored twice."""
    key = (test_key or "").strip()
    text = (specification_text or "").strip()
    if not key:
        raise ValueError("Test is required.")
    if not text:
        raise ValueError("Specification text is required.")
    with get_db() as conn:
        with conn.cursor() as cur:
            if _find_active_id(cur, key, text) is None:
                cur.execute(
                    """
                    INSERT INTO test_specifications (test_key, specification_text)
                    VALUES (%s, %s)
                    """,
                    (key, text),
                )
    return text


def deactivate_specification(test_key: str, specification_text: str) -> None:
    """Hide a saved specification. The test itself stays available."""
    key = (test_key or "").strip()
    text = (specification_text or "").strip()
    if not key or not text:
        raise ValueError("Choose a saved specification to deactivate.")
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE test_specifications
                   SET is_active = FALSE
                 WHERE test_key = %s
                   AND lower(trim(specification_text)) = lower(trim(%s))
                   AND is_active = TRUE
                """,
                (key, text),
            )
            if cur.rowcount == 0:
                raise ValueError("That specification is not saved for this test.")
