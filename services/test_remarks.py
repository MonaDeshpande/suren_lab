"""
services/test_remarks.py
------------------------
Optional remark reception typed for one sample and one test.
Nothing here is a default for the next sample of the same product.
"""

from __future__ import annotations

from typing import Any

from db.connection import get_db


def persist_sample_remarks(
    cur,
    sample_id: int,
    chosen_remarks: dict[str, str] | None,
) -> None:
    """Replace this sample's catalog-test remarks. Blank text is stored too."""
    chosen = {
        str(key).strip(): str(value or "").strip()
        for key, value in (chosen_remarks or {}).items()
        if str(key).strip()
    }
    cur.execute(
        "DELETE FROM request_sample_test_remarks WHERE sample_id = %s",
        (sample_id,),
    )
    for test_key, remark_text in chosen.items():
        cur.execute(
            """
            INSERT INTO request_sample_test_remarks
                (sample_id, test_key, remark_text)
            VALUES (%s, %s, %s)
            """,
            (sample_id, test_key, remark_text),
        )


def attach_remarks_to_samples(samples: list[Any]) -> None:
    """Fill chosen_remarks on loaded sample rows."""
    ids = [int(s.id) for s in samples if getattr(s, "id", None) is not None]
    if not ids:
        return
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT sample_id, test_key, remark_text
                  FROM request_sample_test_remarks
                 WHERE sample_id = ANY(%s)
                """,
                (ids,),
            )
            rows = cur.fetchall()
    by_sample: dict[int, dict[str, str]] = {}
    for sample_id, test_key, remark_text in rows:
        by_sample.setdefault(int(sample_id), {})[str(test_key)] = str(remark_text or "")
    for sample in samples:
        sid = getattr(sample, "id", None)
        if sid is None:
            continue
        sample.chosen_remarks = by_sample.get(int(sid), {})
