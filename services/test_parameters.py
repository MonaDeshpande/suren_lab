"""
services/test_parameters.py
---------------------------
Parameter names saved on a catalog test, the name chosen for one sample,
and the notice sent to reception when an analyst changes that name.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from db.connection import get_db
from services.test_methods import format_test_with_method


@dataclass
class TestParameter:
    id: int
    test_key: str
    parameter_text: str
    is_default: bool


def format_test_with_parameter(name: str, parameter: str, method: str = "") -> str:
    """CTR line: parameter in front of the test, method after it."""
    title = (name or "").strip()
    param = (parameter or "").strip()
    if param and title:
        title = f"{param} — {title}"
    elif param:
        title = param
    return format_test_with_method(title, method)


def parameter_change_message(
    sample_code: str,
    test_name: str,
    old_text: str,
    new_text: str,
) -> str:
    """Notice text when the analyst does not keep reception's parameter."""
    code = (sample_code or "").strip() or "this sample"
    test = (test_name or "").strip() or "this test"
    old = (old_text or "").strip()
    new = (new_text or "").strip()
    old_shown = f"“{old}”" if old else "blank"
    new_shown = f"“{new}”" if new else "blank"
    return (
        f"Sample {code}: parameter for {test} changed from {old_shown} "
        f"to {new_shown}. Open the request and regenerate the CTR."
    )


def list_parameters(test_key: str) -> list[TestParameter]:
    key = (test_key or "").strip()
    if not key:
        return []
    sql = """
        SELECT id, test_key, parameter_text, is_default
          FROM test_parameters
         WHERE test_key = %s
           AND is_active = TRUE
         ORDER BY is_default DESC, id
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (key,))
            rows = cur.fetchall()
    return [
        TestParameter(
            id=int(row[0]),
            test_key=str(row[1]),
            parameter_text=str(row[2] or "").strip(),
            is_default=bool(row[3]),
        )
        for row in rows
        if str(row[2] or "").strip()
    ]


def parameter_choices(test_key: str) -> list[str]:
    return [row.parameter_text for row in list_parameters(test_key)]


def default_parameter_text(test_key: str) -> str:
    for row in list_parameters(test_key):
        if row.is_default:
            return row.parameter_text
    return ""


def _find_active(cur, test_key: str, parameter_text: str):
    cur.execute(
        """
        SELECT id, is_default
          FROM test_parameters
         WHERE test_key = %s
           AND lower(trim(parameter_text)) = lower(trim(%s))
           AND is_active = TRUE
        """,
        (test_key, parameter_text),
    )
    return cur.fetchone()


def _clear_defaults(cur, test_key: str) -> None:
    cur.execute(
        """
        UPDATE test_parameters
           SET is_default = FALSE
         WHERE test_key = %s
           AND is_active = TRUE
           AND is_default = TRUE
        """,
        (test_key,),
    )


def _promote_default(cur, test_key: str) -> None:
    cur.execute(
        """
        SELECT id
          FROM test_parameters
         WHERE test_key = %s
           AND is_active = TRUE
           AND is_default = TRUE
        """,
        (test_key,),
    )
    if cur.fetchone():
        return
    cur.execute(
        """
        SELECT id
          FROM test_parameters
         WHERE test_key = %s
           AND is_active = TRUE
         ORDER BY id
         LIMIT 1
        """,
        (test_key,),
    )
    row = cur.fetchone()
    if not row:
        return
    cur.execute(
        "UPDATE test_parameters SET is_default = TRUE WHERE id = %s",
        (int(row[0]),),
    )


def add_parameter(test_key: str, parameter_text: str, *, make_default: bool = False) -> str:
    key = (test_key or "").strip()
    text = (parameter_text or "").strip()
    if not key:
        raise ValueError("Test is required.")
    if not text:
        raise ValueError("Parameter name is required.")
    with get_db() as conn:
        with conn.cursor() as cur:
            existing = _find_active(cur, key, text)
            if existing is not None:
                if make_default and not bool(existing[1]):
                    _clear_defaults(cur, key)
                    cur.execute(
                        "UPDATE test_parameters SET is_default = TRUE WHERE id = %s",
                        (int(existing[0]),),
                    )
                    return text
                raise ValueError("That parameter is already saved for this test.")
            cur.execute(
                """
                SELECT COUNT(*)
                  FROM test_parameters
                 WHERE test_key = %s
                   AND is_active = TRUE
                """,
                (key,),
            )
            first = int(cur.fetchone()[0]) == 0
            if make_default or first:
                _clear_defaults(cur, key)
            cur.execute(
                """
                INSERT INTO test_parameters (test_key, parameter_text, is_default)
                VALUES (%s, %s, %s)
                """,
                (key, text, make_default or first),
            )
    return text


def update_parameter(test_key: str, old_text: str, new_text: str) -> str:
    """Change a shared parameter name. Saved samples keep the text they stored."""
    key = (test_key or "").strip()
    old = (old_text or "").strip()
    new = (new_text or "").strip()
    if not key or not old:
        raise ValueError("Choose a saved parameter to edit.")
    if not new:
        raise ValueError("Parameter name is required.")
    with get_db() as conn:
        with conn.cursor() as cur:
            current = _find_active(cur, key, old)
            if current is None:
                raise ValueError("That parameter is not saved for this test.")
            other = _find_active(cur, key, new)
            if other is not None and int(other[0]) != int(current[0]):
                raise ValueError("That parameter is already saved for this test.")
            cur.execute(
                """
                UPDATE test_parameters
                   SET parameter_text = %s
                 WHERE id = %s
                """,
                (new, int(current[0])),
            )
    return new


def deactivate_parameter(test_key: str, parameter_text: str) -> None:
    key = (test_key or "").strip()
    text = (parameter_text or "").strip()
    if not key or not text:
        raise ValueError("Choose a saved parameter to delete.")
    with get_db() as conn:
        with conn.cursor() as cur:
            current = _find_active(cur, key, text)
            if current is None:
                raise ValueError("That parameter is not saved for this test.")
            cur.execute(
                """
                UPDATE test_parameters
                   SET is_active = FALSE,
                       is_default = FALSE
                 WHERE id = %s
                """,
                (int(current[0]),),
            )
            _promote_default(cur, key)


def set_default_parameter(test_key: str, parameter_text: str) -> None:
    key = (test_key or "").strip()
    text = (parameter_text or "").strip()
    if not key or not text:
        raise ValueError("Choose a saved parameter to mark as default.")
    with get_db() as conn:
        with conn.cursor() as cur:
            current = _find_active(cur, key, text)
            if current is None:
                raise ValueError("That parameter is not saved for this test.")
            _clear_defaults(cur, key)
            cur.execute(
                "UPDATE test_parameters SET is_default = TRUE WHERE id = %s",
                (int(current[0]),),
            )


def persist_sample_parameters(
    cur,
    sample_id: int,
    chosen_parameters: dict[str, str] | None,
) -> None:
    """Write this sample's parameter snapshot. Blank names are stored too."""
    chosen = {
        str(key).strip(): str(value or "").strip()
        for key, value in (chosen_parameters or {}).items()
        if str(key).strip()
    }
    cur.execute(
        "DELETE FROM request_sample_test_parameters WHERE sample_id = %s",
        (sample_id,),
    )
    for test_key, parameter_text in chosen.items():
        cur.execute(
            """
            INSERT INTO request_sample_test_parameters
                (sample_id, test_key, parameter_text)
            VALUES (%s, %s, %s)
            """,
            (sample_id, test_key, parameter_text),
        )


def attach_parameters_to_samples(samples: list[Any]) -> None:
    """Fill chosen_parameters on loaded sample rows."""
    ids = [int(s.id) for s in samples if getattr(s, "id", None) is not None]
    if not ids:
        return
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT sample_id, test_key, parameter_text
                  FROM request_sample_test_parameters
                 WHERE sample_id = ANY(%s)
                """,
                (ids,),
            )
            rows = cur.fetchall()
    by_sample: dict[int, dict[str, str]] = {}
    for sample_id, test_key, parameter_text in rows:
        by_sample.setdefault(int(sample_id), {})[str(test_key)] = str(
            parameter_text or ""
        )
    for sample in samples:
        sid = getattr(sample, "id", None)
        if sid is None:
            continue
        sample.chosen_parameters = by_sample.get(int(sid), {})


def sample_parameter_snapshot(sample_id: int, test_key: str) -> str:
    key = (test_key or "").strip()
    if not key:
        return ""
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT parameter_text
                  FROM request_sample_test_parameters
                 WHERE sample_id = %s AND test_key = %s
                """,
                (sample_id, key),
            )
            row = cur.fetchone()
    if not row:
        return ""
    return str(row[0] or "").strip()


def record_analyst_parameter(
    sample_id: int,
    test_key: str,
    test_name: str,
    entered: str,
) -> bool:
    """
    Store the analyst's parameter on the sample.

    A notice is written only when that text differs from the name already
    stored for this sample and test. Returns True when a notice was written.
    """
    key = (test_key or "").strip()
    new = (entered or "").strip()
    if not key:
        return False
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT parameter_text
                  FROM request_sample_test_parameters
                 WHERE sample_id = %s AND test_key = %s
                """,
                (sample_id, key),
            )
            row = cur.fetchone()
            old = str(row[0] or "").strip() if row else ""
            if old == new:
                return False
            cur.execute(
                """
                INSERT INTO request_sample_test_parameters
                    (sample_id, test_key, parameter_text)
                VALUES (%s, %s, %s)
                ON CONFLICT (sample_id, test_key) DO UPDATE
                    SET parameter_text = EXCLUDED.parameter_text
                """,
                (sample_id, key, new),
            )
            cur.execute(
                "SELECT COALESCE(sample_code, '') FROM request_samples WHERE id = %s",
                (sample_id,),
            )
            code_row = cur.fetchone()
            code = str(code_row[0] or "").strip() if code_row else str(sample_id)
            message = parameter_change_message(code, test_name, old, new)
            cur.execute(
                """
                SELECT id
                  FROM reception_notifications
                 WHERE sample_id = %s
                   AND test_key = %s
                   AND read_at IS NULL
                """,
                (sample_id, key),
            )
            existing = cur.fetchone()
            if existing:
                cur.execute(
                    """
                    UPDATE reception_notifications
                       SET message = %s,
                           created_at = NOW()
                     WHERE id = %s
                    """,
                    (message, int(existing[0])),
                )
            else:
                cur.execute(
                    """
                    INSERT INTO reception_notifications (sample_id, test_key, message)
                    VALUES (%s, %s, %s)
                    """,
                    (sample_id, key, message),
                )
    return True


def list_unread_notifications() -> list[dict[str, Any]]:
    sql = """
        SELECT n.id, n.sample_id, n.test_key, n.message,
               COALESCE(s.sample_code, '')
          FROM reception_notifications n
          LEFT JOIN request_samples s ON s.id = n.sample_id
         WHERE n.read_at IS NULL
         ORDER BY n.created_at DESC, n.id DESC
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
            rows = cur.fetchall()
    return [
        {
            "id": int(row[0]),
            "sample_id": int(row[1]) if row[1] is not None else None,
            "test_key": str(row[2] or ""),
            "message": str(row[3] or ""),
            "sample_code": str(row[4] or ""),
        }
        for row in rows
    ]


def mark_notification_read(notification_id: int) -> None:
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE reception_notifications
                   SET read_at = NOW()
                 WHERE id = %s
                   AND read_at IS NULL
                """,
                (notification_id,),
            )
