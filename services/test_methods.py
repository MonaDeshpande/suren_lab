"""
services/test_methods.py
------------------------
Methods saved on a catalog test, the method chosen for one sample, and named
tests reception registered before admin has customized them.
"""

from __future__ import annotations

import json
from typing import Any, Optional

from db.connection import get_db


def format_test_with_method(name: str, method: str) -> str:
    """CTR / checklist line. Blank method leaves the test name alone."""
    title = (name or "").strip()
    text = (method or "").strip()
    if not title:
        return text
    if not text:
        return title
    return f"{title} — {text}"


def append_named_tests(tests_to_perform: str, named_tests: list[dict] | None) -> str:
    """Append reception-registered test names that are not in the catalog list yet."""
    parts = [p.strip() for p in (tests_to_perform or "").split(",") if p.strip()]
    seen = {p.lower() for p in parts}
    for item in named_tests or []:
        name = str((item or {}).get("name") or "").strip()
        if not name or name.lower() in seen:
            continue
        parts.append(name)
        seen.add(name.lower())
    return ", ".join(parts)


def report_block_reason_from_rows(
    *,
    pending_names: list[str],
    incomplete_names: list[str],
) -> str | None:
    """Why the final report must wait. Pending customization wins over incomplete results."""
    waiting = [n.strip() for n in pending_names if (n or "").strip()]
    if waiting:
        listed = ", ".join(waiting)
        return (
            "Report cannot be generated until admin customizes and validates: "
            f"{listed}."
        )
    missing = [n.strip() for n in incomplete_names if (n or "").strip()]
    if missing:
        listed = ", ".join(missing)
        return (
            "Report cannot be generated until the analyst completes: "
            f"{listed}."
        )
    return None


def catalog_method_text(test_key: str) -> str:
    """Built-in or admin catalog method, used as a dropdown suggestion."""
    key = (test_key or "").strip()
    if not key:
        return ""
    try:
        from services.protocols.test_catalog import get_test

        return (get_test(key).method or "").strip()
    except KeyError:
        return ""


def list_active_methods(test_key: str) -> list[str]:
    key = (test_key or "").strip()
    if not key:
        return []
    sql = """
        SELECT method_text
          FROM test_methods
         WHERE test_key = %s
           AND is_active = TRUE
         ORDER BY id
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (key,))
            rows = cur.fetchall()
    return [str(row[0]).strip() for row in rows if str(row[0] or "").strip()]


def method_choices(test_key: str) -> list[str]:
    """Saved methods, plus the catalog method when it is not saved yet."""
    saved = list_active_methods(test_key)
    suggestion = catalog_method_text(test_key)
    if suggestion and suggestion.lower() not in {m.lower() for m in saved}:
        return saved + [suggestion]
    return saved


def _find_active_id(cur, test_key: str, method_text: str) -> int | None:
    cur.execute(
        """
        SELECT id
          FROM test_methods
         WHERE test_key = %s
           AND lower(trim(method_text)) = lower(trim(%s))
           AND is_active = TRUE
        """,
        (test_key, method_text),
    )
    row = cur.fetchone()
    return int(row[0]) if row else None


def ensure_method_cur(cur, test_key: str, method_text: str) -> None:
    key = (test_key or "").strip()
    text = (method_text or "").strip()
    if not key or not text:
        return
    if _find_active_id(cur, key, text) is not None:
        return
    cur.execute(
        """
        INSERT INTO test_methods (test_key, method_text)
        VALUES (%s, %s)
        """,
        (key, text),
    )


def add_method(test_key: str, method_text: str) -> str:
    key = (test_key or "").strip()
    text = (method_text or "").strip()
    if not key:
        raise ValueError("Test is required.")
    if not text:
        raise ValueError("Method text is required.")
    with get_db() as conn:
        with conn.cursor() as cur:
            ensure_method_cur(cur, key, text)
    return text


def update_method(test_key: str, old_text: str, new_text: str) -> str:
    """Change a shared method. Already saved samples keep the text they stored."""
    key = (test_key or "").strip()
    old = (old_text or "").strip()
    new = (new_text or "").strip()
    if not key or not old:
        raise ValueError("Choose a saved method to edit.")
    if not new:
        raise ValueError("Method text is required.")
    with get_db() as conn:
        with conn.cursor() as cur:
            current_id = _find_active_id(cur, key, old)
            if current_id is None:
                raise ValueError("That method is not saved for this test.")
            other = _find_active_id(cur, key, new)
            if other is not None and other != current_id:
                raise ValueError("That method is already saved for this test.")
            cur.execute(
                """
                UPDATE test_methods
                   SET method_text = %s
                 WHERE id = %s
                """,
                (new, current_id),
            )
    return new


def deactivate_method(test_key: str, method_text: str) -> None:
    key = (test_key or "").strip()
    text = (method_text or "").strip()
    if not key or not text:
        raise ValueError("Choose a saved method to delete.")
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE test_methods
                   SET is_active = FALSE
                 WHERE test_key = %s
                   AND lower(trim(method_text)) = lower(trim(%s))
                   AND is_active = TRUE
                """,
                (key, text),
            )


def method_is_saved(test_key: str, method_text: str) -> bool:
    key = (test_key or "").strip()
    text = (method_text or "").strip()
    if not key or not text:
        return False
    with get_db() as conn:
        with conn.cursor() as cur:
            return _find_active_id(cur, key, text) is not None


def clean_named_tests(named_tests: list[dict] | None) -> list[dict[str, str]]:
    cleaned: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in named_tests or []:
        name = str((item or {}).get("name") or "").strip()
        method = str((item or {}).get("method") or "").strip()
        remark = str((item or {}).get("remark") or "").strip()
        if not name:
            continue
        marker = name.lower()
        if marker in seen:
            continue
        seen.add(marker)
        cleaned.append({"name": name, "method": method, "remark": remark})
    return cleaned


def persist_sample_registration(
    cur,
    sample_id: int,
    sample_code: str,
    chosen_methods: dict[str, str] | None,
    named_tests: list[dict] | None,
) -> None:
    """Write this sample's method snapshot and any named tests still uncustomized."""
    methods = {
        str(key).strip(): str(value or "").strip()
        for key, value in (chosen_methods or {}).items()
        if str(key).strip()
    }
    cur.execute(
        "DELETE FROM request_sample_test_methods WHERE sample_id = %s",
        (sample_id,),
    )
    for test_key, method_text in methods.items():
        if method_text:
            ensure_method_cur(cur, test_key, method_text)
        cur.execute(
            """
            INSERT INTO request_sample_test_methods (sample_id, test_key, method_text)
            VALUES (%s, %s, %s)
            """,
            (sample_id, test_key, method_text),
        )

    wanted = clean_named_tests(named_tests)
    cur.execute(
        """
        SELECT id, test_name, status
          FROM sample_pending_tests
         WHERE sample_id = %s
        """,
        (sample_id,),
    )
    existing = cur.fetchall()
    pending_by_name = {
        str(row[1] or "").strip().lower(): int(row[0])
        for row in existing
        if str(row[2] or "") == "pending_customization"
    }
    keep_ids: set[int] = set()
    code = (sample_code or "").strip() or str(sample_id)
    for item in wanted:
        marker = item["name"].lower()
        if marker in pending_by_name:
            pending_id = pending_by_name[marker]
            cur.execute(
                """
                UPDATE sample_pending_tests
                   SET test_name = %s,
                       method_text = %s,
                       remark_text = %s
                 WHERE id = %s
                   AND status = 'pending_customization'
                """,
                (item["name"], item["method"], item.get("remark") or "", pending_id),
            )
            keep_ids.add(pending_id)
            continue
        cur.execute(
            """
            INSERT INTO sample_pending_tests
                (sample_id, test_name, method_text, remark_text)
            VALUES (%s, %s, %s, %s)
            RETURNING id
            """,
            (sample_id, item["name"], item["method"], item.get("remark") or ""),
        )
        pending_id = int(cur.fetchone()[0])
        keep_ids.add(pending_id)
        _insert_notification(
            cur,
            sample_id=sample_id,
            pending_test_id=pending_id,
            source="ctr",
            message=(
                f"Sample {code}: reception registered “{item['name']}”. "
                "Customize and validate this test."
            ),
        )

    for row in existing:
        pending_id = int(row[0])
        if str(row[2] or "") != "pending_customization":
            continue
        if pending_id in keep_ids:
            continue
        cur.execute(
            "DELETE FROM sample_pending_tests WHERE id = %s",
            (pending_id,),
        )


def _insert_notification(
    cur,
    *,
    sample_id: int,
    pending_test_id: int,
    source: str,
    message: str,
) -> None:
    cur.execute(
        """
        INSERT INTO admin_notifications (sample_id, pending_test_id, message, source)
        VALUES (%s, %s, %s, %s)
        ON CONFLICT (pending_test_id, source) DO NOTHING
        """,
        (sample_id, pending_test_id, message, source),
    )


def attach_to_samples(samples: list[Any]) -> None:
    """Fill chosen_methods and named_pending_tests on loaded sample rows."""
    ids = [int(s.id) for s in samples if getattr(s, "id", None) is not None]
    if not ids:
        return
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT sample_id, test_key, method_text
                  FROM request_sample_test_methods
                 WHERE sample_id = ANY(%s)
                """,
                (ids,),
            )
            method_rows = cur.fetchall()
            cur.execute(
                """
                SELECT sample_id, test_name, method_text, remark_text
                  FROM sample_pending_tests
                 WHERE sample_id = ANY(%s)
                   AND status = 'pending_customization'
                 ORDER BY id
                """,
                (ids,),
            )
            pending_rows = cur.fetchall()
    by_sample: dict[int, dict[str, str]] = {}
    for sample_id, test_key, method_text in method_rows:
        by_sample.setdefault(int(sample_id), {})[str(test_key)] = str(method_text or "")
    pending: dict[int, list[dict[str, str]]] = {}
    for sample_id, test_name, method_text, remark_text in pending_rows:
        pending.setdefault(int(sample_id), []).append(
            {
                "name": str(test_name or "").strip(),
                "method": str(method_text or "").strip(),
                "remark": str(remark_text or "").strip(),
            }
        )
    for sample in samples:
        sid = getattr(sample, "id", None)
        if sid is None:
            continue
        sample.chosen_methods = by_sample.get(int(sid), {})
        sample.named_pending_tests = pending.get(int(sid), [])


def sample_method_snapshot(sample_id: int, test_key: str) -> str:
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT method_text
                  FROM request_sample_test_methods
                 WHERE sample_id = %s AND test_key = %s
                """,
                (sample_id, test_key),
            )
            row = cur.fetchone()
    if not row:
        return ""
    return str(row[0] or "").strip()


def methods_for_sample(sample_id: int) -> dict[str, str]:
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT test_key, method_text
                  FROM request_sample_test_methods
                 WHERE sample_id = %s
                """,
                (sample_id,),
            )
            rows = cur.fetchall()
    return {str(key): str(text or "").strip() for key, text in rows}


def list_pending_tests(sample_id: int) -> list[dict[str, Any]]:
    sql = """
        SELECT id, test_name, method_text, status, linked_test_key, remark_text
          FROM sample_pending_tests
         WHERE sample_id = %s
         ORDER BY id
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (sample_id,))
            rows = cur.fetchall()
    return [
        {
            "id": int(row[0]),
            "name": str(row[1] or "").strip(),
            "method": str(row[2] or "").strip(),
            "status": str(row[3] or ""),
            "linked_test_key": str(row[4] or "").strip(),
            "remark": str(row[5] or "").strip() if len(row) > 5 else "",
        }
        for row in rows
    ]


def notify_analyst_pending(sample_id: int, sample_code: str) -> None:
    """One analyst notice per named test that is still uncustomized."""
    code = (sample_code or "").strip() or str(sample_id)
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, test_name
                  FROM sample_pending_tests
                 WHERE sample_id = %s
                   AND status = 'pending_customization'
                """,
                (sample_id,),
            )
            rows = cur.fetchall()
            for pending_id, test_name in rows:
                name = str(test_name or "").strip()
                _insert_notification(
                    cur,
                    sample_id=sample_id,
                    pending_test_id=int(pending_id),
                    source="analyst",
                    message=(
                        f"Sample {code}: analyst opened “{name}”, which is not "
                        "customized yet. Customize and validate this test."
                    ),
                )


def final_report_block_reason(sample_id: int) -> str | None:
    pending = [
        row["name"]
        for row in list_pending_tests(sample_id)
        if row["status"] == "pending_customization" and row["name"]
    ]
    incomplete: list[str] = []
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT test_name, linked_test_key
                  FROM sample_pending_tests
                 WHERE sample_id = %s
                   AND status = 'customized'
                   AND linked_test_key IS NOT NULL
                   AND trim(linked_test_key) <> ''
                """,
                (sample_id,),
            )
            linked = cur.fetchall()
            for test_name, test_key in linked:
                if _result_is_saved(cur, sample_id, str(test_key)):
                    continue
                incomplete.append(str(test_name or test_key).strip())
    return report_block_reason_from_rows(
        pending_names=pending,
        incomplete_names=incomplete,
    )


def _result_is_saved(cur, sample_id: int, test_key: str) -> bool:
    cur.execute(
        """
        SELECT result_value, inputs_json
          FROM sample_test_results
         WHERE sample_id = %s
           AND test_key = %s
           AND is_active = TRUE
        """,
        (sample_id, test_key),
    )
    row = cur.fetchone()
    if not row:
        return False
    if str(row[0] or "").strip():
        return True
    raw = row[1]
    if not raw:
        return False
    try:
        parsed = json.loads(raw) if isinstance(raw, str) else raw
    except json.JSONDecodeError:
        return bool(str(raw).strip())
    if isinstance(parsed, dict):
        flag = parsed.get("skipped")
        if flag is True or (
            isinstance(flag, str) and flag.strip().lower() in {"true", "yes", "1"}
        ):
            return True
        return any(str(value).strip() for value in parsed.values())
    return bool(parsed)


def list_pending_customizations() -> list[dict[str, Any]]:
    sql = """
        SELECT p.id,
               p.test_name,
               p.method_text,
               p.created_at,
               s.sample_code,
               s.sample_name,
               COALESCE(
                   array_agg(n.source ORDER BY n.source)
                   FILTER (WHERE n.id IS NOT NULL),
                   ARRAY[]::text[]
               ),
               COALESCE(bool_or(n.read_at IS NULL), FALSE)
          FROM sample_pending_tests p
          JOIN request_samples s ON s.id = p.sample_id
          LEFT JOIN admin_notifications n ON n.pending_test_id = p.id
         WHERE p.status = 'pending_customization'
         GROUP BY p.id, s.sample_code, s.sample_name
         ORDER BY p.created_at DESC, p.id DESC
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
            rows = cur.fetchall()
    items: list[dict[str, Any]] = []
    for row in rows:
        sources = [str(src) for src in (row[6] or []) if src]
        items.append(
            {
                "id": int(row[0]),
                "test_name": str(row[1] or "").strip(),
                "method": str(row[2] or "").strip(),
                "created_at": row[3],
                "sample_code": str(row[4] or ""),
                "sample_name": str(row[5] or ""),
                "sources": sources,
                "unread": bool(row[7]),
            }
        )
    return items


def unread_pending_count() -> int:
    sql = """
        SELECT COUNT(DISTINCT p.id)
          FROM sample_pending_tests p
          JOIN admin_notifications n ON n.pending_test_id = p.id
         WHERE p.status = 'pending_customization'
           AND n.read_at IS NULL
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
            row = cur.fetchone()
    return int(row[0] or 0) if row else 0


def mark_pending_notifications_read(pending_test_id: int) -> None:
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE admin_notifications
                   SET read_at = NOW()
                 WHERE pending_test_id = %s
                   AND read_at IS NULL
                """,
                (pending_test_id,),
            )


def link_pending_test(pending_id: int, test_key: str) -> str:
    """Attach an activated formula to the sample and mark the test customized."""
    key = (test_key or "").strip()
    if not key:
        raise ValueError("Activated test key is required.")
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT sample_id, test_name, method_text, status, remark_text
                  FROM sample_pending_tests
                 WHERE id = %s
                """,
                (pending_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise ValueError("That registered test was not found.")
            sample_id = int(row[0])
            test_name = str(row[1] or "").strip()
            method_text = str(row[2] or "").strip()
            remark_text = str(row[4] or "").strip() if len(row) > 4 else ""
            if str(row[3] or "") == "customized":
                return test_name
            cur.execute(
                """
                UPDATE sample_pending_tests
                   SET status = 'customized',
                       linked_test_key = %s
                 WHERE id = %s
                """,
                (key, pending_id),
            )
            if method_text:
                ensure_method_cur(cur, key, method_text)
                cur.execute(
                    """
                    INSERT INTO request_sample_test_methods (sample_id, test_key, method_text)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (sample_id, test_key) DO UPDATE
                        SET method_text = EXCLUDED.method_text
                    """,
                    (sample_id, key, method_text),
                )
            if remark_text:
                cur.execute(
                    """
                    INSERT INTO request_sample_test_remarks
                        (sample_id, test_key, remark_text)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (sample_id, test_key) DO UPDATE
                        SET remark_text = EXCLUDED.remark_text
                    """,
                    (sample_id, key, remark_text),
                )
            _append_test_key_to_sample(cur, sample_id, key, test_name)
            cur.execute(
                """
                UPDATE admin_notifications
                   SET read_at = COALESCE(read_at, NOW())
                 WHERE pending_test_id = %s
                """,
                (pending_id,),
            )
    return test_name


def _append_test_key_to_sample(cur, sample_id: int, test_key: str, test_name: str) -> None:
    cur.execute(
        """
        SELECT tests_json, tests_with_logo_json, tests_without_logo_json,
               report_format, tests_to_perform
          FROM request_samples
         WHERE id = %s
        """,
        (sample_id,),
    )
    row = cur.fetchone()
    if row is None:
        return
    keys = _json_keys(row[0])
    wl = _json_keys(row[1])
    nwl = _json_keys(row[2])
    report_format = str(row[3] or "with_logo")
    perform = str(row[4] or "")
    if test_key not in keys:
        keys.append(test_key)
    if report_format == "without_logo":
        if test_key not in nwl:
            nwl.append(test_key)
    elif test_key not in wl:
        wl.append(test_key)
    perform_names = [p.strip() for p in perform.split(",") if p.strip()]
    if test_name and test_name.lower() not in {p.lower() for p in perform_names}:
        perform_names.append(test_name)
    cur.execute(
        """
        UPDATE request_samples
           SET tests_json = %s,
               tests_with_logo_json = %s,
               tests_without_logo_json = %s,
               tests_to_perform = %s,
               updated_at = NOW()
         WHERE id = %s
        """,
        (
            json.dumps(keys),
            json.dumps(wl),
            json.dumps(nwl),
            ", ".join(perform_names) or None,
            sample_id,
        ),
    )


def _json_keys(raw: Optional[str]) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return []
    if not isinstance(parsed, list):
        return []
    keys: list[str] = []
    for item in parsed:
        text = str(item or "").strip()
        if text and text not in keys:
            keys.append(text)
    return keys
