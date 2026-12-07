"""
services/reviewer_draft_store.py
--------------------------------
Persist Reviewer report form drafts per sample (50-day sample retention window).
"""

from __future__ import annotations

import json
from typing import Any

from db.connection import get_db

ENTITY = "reviewer_report_drafts"


def load_reviewer_draft(sample_code: str) -> dict[str, Any] | None:
    code = (sample_code or "").strip()
    if not code:
        return None
    sql = """
        SELECT draft_json
          FROM reviewer_report_drafts
         WHERE sample_code = %s
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (code,))
            row = cur.fetchone()
    if not row or row[0] is None:
        return None
    payload = row[0]
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError:
            return None
    if not isinstance(payload, dict):
        return None
    return payload


def save_reviewer_draft(sample_code: str, draft: dict[str, Any]) -> None:
    code = (sample_code or "").strip()
    if not code:
        return
    sql = """
        INSERT INTO reviewer_report_drafts (sample_code, draft_json, updated_at)
        VALUES (%s, %s::jsonb, NOW())
        ON CONFLICT (sample_code) DO UPDATE SET
            draft_json = EXCLUDED.draft_json,
            updated_at = NOW()
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (code, json.dumps(draft)))


def delete_reviewer_draft(sample_code: str) -> None:
    code = (sample_code or "").strip()
    if not code:
        return
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM reviewer_report_drafts WHERE sample_code = %s",
                (code,),
            )


def delete_drafts_for_missing_samples() -> int:
    """Remove drafts whose sample_code no longer exists in request_samples."""
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                DELETE FROM reviewer_report_drafts d
                 WHERE NOT EXISTS (
                       SELECT 1 FROM request_samples s
                        WHERE s.sample_code = d.sample_code
                          AND s.is_active = TRUE
                 )
                """
            )
            return cur.rowcount
