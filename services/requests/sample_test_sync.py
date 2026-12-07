"""Sync reception test soft-remove / hard purge with sample_test_results."""

from __future__ import annotations

import json


def sync_sample_test_results(
    cur,
    sample_id: int,
    *,
    inactive_keys: list[str],
    purge_keys: list[str],
    active_keys: list[str],
) -> None:
    """Soft-deactivate removed tests; hard-delete purged keys; reactivate restored tests."""
    purge = [k for k in purge_keys if k]
    if purge:
        cur.execute(
            """
            DELETE FROM sample_test_results
             WHERE sample_id = %s AND test_key = ANY(%s)
            """,
            (sample_id, purge),
        )

    inactive = {k for k in inactive_keys if k}
    active = {k for k in active_keys if k}
    for key in inactive:
        cur.execute(
            """
            UPDATE sample_test_results
               SET is_active = FALSE
             WHERE sample_id = %s AND test_key = %s
            """,
            (sample_id, key),
        )
    for key in active:
        if key in inactive:
            continue
        cur.execute(
            """
            UPDATE sample_test_results
               SET is_active = TRUE
             WHERE sample_id = %s AND test_key = %s
            """,
            (sample_id, key),
        )


def tests_inactive_json_for_save(sample) -> str:
    return json.dumps(list(getattr(sample, "tests_inactive", None) or []))


def inactive_keys_from_json(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return []
    if not isinstance(parsed, list):
        return []
    return [str(k).strip() for k in parsed if str(k).strip()]
