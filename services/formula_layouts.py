"""
services/formula_layouts.py
---------------------------
Store the Word observation block an admin uploads for a formula.

One row is either a custom formula version (formula_id) or an inbuilt catalog
test (test_key). Protocol generation reads the bytes and fills placeholders.
"""

from __future__ import annotations

import io
import logging
from typing import Optional

import psycopg2
from docx import Document
from psycopg2 import Binary

from db.connection import get_db

logger = logging.getLogger(__name__)

MAX_LAYOUT_BYTES = 8_000_000


def validate_layout_docx(data: bytes) -> None:
    """Reject anything that is not a small .docx package."""
    if not data or len(data) < 64 or not data.startswith(b"PK"):
        raise ValueError("Upload a .docx Word file.")
    if len(data) > MAX_LAYOUT_BYTES:
        raise ValueError("Word layout must be under 8 MB.")
    try:
        Document(io.BytesIO(data))
    except Exception as exc:  # noqa: BLE001
        raise ValueError("That file is not a readable Word document.") from exc


def save_formula_layout(formula_id: int, filename: str, data: bytes) -> None:
    """Replace the Word block stored for a custom formula version."""
    validate_layout_docx(data)
    name = (filename or "layout.docx").strip() or "layout.docx"
    sql = """
        INSERT INTO formula_layouts (formula_id, test_key, filename, docx, updated_at)
        VALUES (%s, NULL, %s, %s, NOW())
        ON CONFLICT (formula_id) DO UPDATE
            SET filename = EXCLUDED.filename,
                docx = EXCLUDED.docx,
                updated_at = NOW()
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (int(formula_id), name, Binary(data)))


def save_inbuilt_layout(test_key: str, filename: str, data: bytes) -> None:
    """Replace the Word block used when the analyst keeps the inbuilt formula."""
    key = (test_key or "").strip()
    if not key:
        raise ValueError("Choose an inbuilt test.")
    validate_layout_docx(data)
    name = (filename or "layout.docx").strip() or "layout.docx"
    delete_sql = """
        DELETE FROM formula_layouts
         WHERE formula_id IS NULL AND test_key = %s
    """
    insert_sql = """
        INSERT INTO formula_layouts (formula_id, test_key, filename, docx, updated_at)
        VALUES (NULL, %s, %s, %s, NOW())
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(delete_sql, (key,))
            cur.execute(insert_sql, (key, name, Binary(data)))


def delete_formula_layout(formula_id: int) -> None:
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM formula_layouts WHERE formula_id = %s",
                (int(formula_id),),
            )


def delete_inbuilt_layout(test_key: str) -> None:
    key = (test_key or "").strip()
    if not key:
        return
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                DELETE FROM formula_layouts
                 WHERE formula_id IS NULL AND test_key = %s
                """,
                (key,),
            )


def copy_formula_layout(from_formula_id: int, to_formula_id: int) -> None:
    """Keep the uploaded block when a validated edit creates a new formula row."""
    sql = """
        INSERT INTO formula_layouts (formula_id, test_key, filename, docx, updated_at)
        SELECT %s, NULL, filename, docx, NOW()
          FROM formula_layouts
         WHERE formula_id = %s
        ON CONFLICT (formula_id) DO UPDATE
            SET filename = EXCLUDED.filename,
                docx = EXCLUDED.docx,
                updated_at = NOW()
    """
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (int(to_formula_id), int(from_formula_id)))
    except psycopg2.Error:
        logger.exception("Could not copy formula layout %s -> %s", from_formula_id, to_formula_id)


def formula_layout_filename(formula_id: int) -> str:
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT filename FROM formula_layouts WHERE formula_id = %s",
                    (int(formula_id),),
                )
                row = cur.fetchone()
    except psycopg2.Error:
        logger.exception("Could not read formula layout name")
        return ""
    if not row:
        return ""
    return str(row[0] or "")


def inbuilt_layout_filename(test_key: str) -> str:
    key = (test_key or "").strip()
    if not key:
        return ""
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT filename FROM formula_layouts
                     WHERE formula_id IS NULL AND test_key = %s
                    """,
                    (key,),
                )
                row = cur.fetchone()
    except psycopg2.Error:
        logger.exception("Could not read inbuilt layout name")
        return ""
    if not row:
        return ""
    return str(row[0] or "")


def _as_bytes(value) -> bytes:
    if value is None:
        return b""
    if isinstance(value, memoryview):
        return value.tobytes()
    return bytes(value)


def _fetch_formula_docx(formula_id: int) -> bytes:
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT docx FROM formula_layouts WHERE formula_id = %s",
                (int(formula_id),),
            )
            row = cur.fetchone()
    if not row:
        return b""
    return _as_bytes(row[0])


def _fetch_inbuilt_docx(test_key: str) -> bytes:
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT docx FROM formula_layouts
                 WHERE formula_id IS NULL AND test_key = %s
                """,
                (test_key,),
            )
            row = cur.fetchone()
    if not row:
        return b""
    return _as_bytes(row[0])


def layout_bytes_for_result(test_key: str, formula_id: Optional[int]) -> bytes:
    """
    Word block for this saved result.

    A file uploaded on the selected formula version wins. Otherwise the inbuilt
    test block is used, including when a custom version has no file of its own.
    """
    own = b""
    inbuilt_key = (test_key or "").strip()
    if formula_id is not None:
        own = _fetch_formula_docx(int(formula_id))
        if own:
            return own
        try:
            from services.custom_formulas import get_formula

            rec = get_formula(int(formula_id))
        except Exception:  # noqa: BLE001
            rec = None
        if rec is not None:
            base = (rec.base_test_key or "").strip()
            if base and not base.startswith("custom_"):
                inbuilt_key = base
    if not inbuilt_key or inbuilt_key.startswith("custom_"):
        return b""
    return _fetch_inbuilt_docx(inbuilt_key)


def layouts_for_results(by_key: dict) -> dict[str, bytes]:
    """Map test_key -> docx bytes. Empty when the table is missing or unused."""
    found: dict[str, bytes] = {}
    try:
        for key, row in by_key.items():
            data = layout_bytes_for_result(key, getattr(row, "formula_id", None))
            if data:
                found[key] = data
    except psycopg2.Error:
        logger.exception("Formula layout lookup failed; protocol keeps the template block")
        return {}
    return found
