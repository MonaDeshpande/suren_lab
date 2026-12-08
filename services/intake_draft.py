"""
services/intake_draft.py
------------------------
Unsaved New sample registration, one draft per user.
"""

from __future__ import annotations

import json
import math
import re
from datetime import date, datetime
from typing import Any

import pandas as pd

from db.connection import get_db

_DATE_PREFIX = re.compile(r"^\d{4}-\d{2}-\d{2}")

_FIELD_PREFIXES = (
    "f_",
    "ctr_c",
    "workflow_",
    "custom_tests_sr_",
    "intake_",
    "verify_",
    "test_package_type_",
    "parameters_other_",
    "food_parameters_",
    "sample_row_",
)

_CLEAR_EXACT = {
    "_prefill_request_key",
    "_prefill_customer_key",
    "_prefill_contacts_key",
    "_gst_autoload_last",
    "customer_gst_autoload_msg",
    "sample_category_select",
    "ctr_contact_count",
    "sample_editor",
    "sample_editor_live",
    "sample_editor_widget",
    "_intake_draft_restored",
}

# Widget keys that must not be written back through session state.
# Selects depend on a live option list. Buttons are read-only once created.
_SKIP_FIELDS = {
    "intake_customer_select",
    "intake_package_select",
    "intake_clear_draft",
    "intake_apply_package",
}

# Button keys. Streamlit owns these and rejects a draft that writes them back.
_READ_ONLY_PREFIXES = (
    "intake_remove_test_",
    "intake_restore_test_",
    "intake_method_add_",
    "intake_method_save_",
    "intake_method_del_",
    "intake_named_add_",
    "intake_named_remove_",
    "sample_row_up_",
    "sample_row_down_",
    "sample_row_remove_",
)


def _skip_session_key(name: str) -> bool:
    if name in _SKIP_FIELDS:
        return True
    return name.startswith(_READ_ONLY_PREFIXES)

_SAMPLE_TEXT = (
    "Name of sample",
    "Code/batch no.",
    "Sample qty.",
    "Parameters",
)


def _is_plain(value: Any) -> bool:
    if value is None or isinstance(value, (str, int, bool, date, datetime)):
        return True
    if isinstance(value, float):
        return not math.isnan(value)
    if isinstance(value, (list, tuple)):
        return all(_is_plain(item) for item in value)
    if isinstance(value, dict):
        return all(isinstance(key, str) and _is_plain(item) for key, item in value.items())
    return False


def _plain(value: Any) -> Any:
    if isinstance(value, pd.DataFrame):
        return [_plain(row) for row in value.to_dict(orient="records")]
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    if isinstance(value, float) and math.isnan(value):
        return None
    if hasattr(value, "item"):
        try:
            return _plain(value.item())
        except (ValueError, AttributeError):
            return str(value)
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def _sample_records(session) -> list[dict]:
    live = session.get("sample_editor_live")
    stored = session.get("sample_editor")
    frame = live if isinstance(live, pd.DataFrame) else stored
    if isinstance(frame, pd.DataFrame):
        return _plain(frame)
    if isinstance(live, list):
        return _plain(live)
    if isinstance(stored, list):
        return _plain(stored)
    return []


def _session_items(session):
    """Yield session entries, skipping widget keys Streamlit has not bound yet.

    ``session.items()`` raises KeyError when a widget id is still listed after
    a rerun but its value cannot be read until the widget is registered again.
    """
    try:
        keys = list(session.keys())
    except KeyError:
        return
    for key in keys:
        try:
            value = session[key]
        except KeyError:
            continue
        yield key, value


def intake_snapshot_from_session(session) -> dict[str, Any]:
    """JSON-ready copy of the new-registration form."""
    fields: dict[str, Any] = {}
    for key, value in _session_items(session):
        name = str(key)
        if "password" in name.lower() or _skip_session_key(name):
            continue
        if name in {"sample_editor", "sample_editor_live", "sample_editor_widget"}:
            continue
        if not name.startswith(_FIELD_PREFIXES) and name not in _CLEAR_EXACT:
            continue
        if not _is_plain(value):
            continue
        fields[name] = _plain(value)
    return {"sample_editor": _sample_records(session), "fields": fields}


def _row_has_content(row: dict) -> bool:
    for column in _SAMPLE_TEXT:
        if str(row.get(column) or "").strip():
            return True
    category = str(row.get("Category") or "").strip()
    return bool(category) and category.lower() != "food"


def _field_has_content(key: str, value: Any) -> bool:
    if _skip_session_key(key) or key in {"sample_category_select"}:
        return False
    if value is None:
        return False
    if isinstance(value, str):
        text = value.strip()
        if not text or text == "Not specified":
            return False
        if key.startswith("sample_row_category_choice_") and text == "Food":
            return False
        if key.startswith("sample_row_water_param_") and text == "Potability":
            return False
        if key.startswith("workflow_report_format_"):
            return False
        return True
    if isinstance(value, (list, tuple, dict)):
        return bool(value)
    if key == "f_number_of_samples" and value in (0, 1, 1.0):
        return False
    if isinstance(value, float) and math.isnan(value):
        return False
    return True


def snapshot_has_content(snapshot: dict | None) -> bool:
    """True when the draft is more than a blank new request."""
    if not snapshot:
        return False
    rows = snapshot.get("sample_editor") or []
    if any(isinstance(row, dict) and _row_has_content(row) for row in rows):
        return True
    fields = snapshot.get("fields") or {}
    return any(_field_has_content(key, value) for key, value in fields.items())


def session_has_intake_data(session) -> bool:
    return snapshot_has_content(intake_snapshot_from_session(session))


def _is_stored_date_key(key: str) -> bool:
    """Date boxes, including Best before, whose name does not contain 'date'."""
    return "date" in key or key.startswith("f_best_before_")


def date_from_session_value(value: Any) -> date | None:
    """A saved YYYY-MM-DD string is a date. Blank or other text is empty."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        text = value.strip()
        if _DATE_PREFIX.match(text):
            return date.fromisoformat(text[:10])
    return None


def _restore_value(key: str, value: Any) -> Any:
    if _is_stored_date_key(key):
        return date_from_session_value(value)
    return value


def apply_intake_snapshot(session, snapshot: dict) -> None:
    """Write a draft into session before the form widgets are created."""
    rows = snapshot.get("sample_editor") or []
    frame = pd.DataFrame(rows) if rows else pd.DataFrame()
    session["sample_editor"] = frame.copy()
    session["sample_editor_live"] = frame.copy()
    session.pop("sample_editor_widget", None)
    for key, value in (snapshot.get("fields") or {}).items():
        if _skip_session_key(key):
            continue
        session[key] = _restore_value(key, value)


def clear_intake_session(session) -> None:
    """Drop new-registration fields so the next request starts empty."""
    for key in list(session.keys()):
        name = str(key)
        if name in _CLEAR_EXACT or name.startswith(_FIELD_PREFIXES):
            session.pop(key, None)


def load_intake_draft(user_id: int) -> dict[str, Any] | None:
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT draft_json
                  FROM reception_intake_drafts
                 WHERE user_id = %s
                """,
                (int(user_id),),
            )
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


def save_intake_draft(user_id: int, draft: dict[str, Any]) -> None:
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO reception_intake_drafts (user_id, draft_json, updated_at)
                VALUES (%s, %s::jsonb, NOW())
                ON CONFLICT (user_id) DO UPDATE SET
                    draft_json = EXCLUDED.draft_json,
                    updated_at = NOW()
                """,
                (int(user_id), json.dumps(draft)),
            )


def delete_intake_draft(user_id: int) -> None:
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM reception_intake_drafts WHERE user_id = %s",
                (int(user_id),),
            )


def persist_intake_draft_if_content(user_id: int | None, session) -> bool:
    """Save when the form has data. An empty session leaves a stored draft alone."""
    if not user_id:
        return False
    snapshot = intake_snapshot_from_session(session)
    if not snapshot_has_content(snapshot):
        return False
    save_intake_draft(int(user_id), snapshot)
    return True


def prepare_intake_session(user_id: int | None, session) -> None:
    """Clear a discarded draft, or load a stored one into an empty session."""
    if session.pop("_intake_draft_clear", None):
        if user_id:
            delete_intake_draft(int(user_id))
        clear_intake_session(session)
        session.pop("_intake_draft_restored", None)
        return
    if not user_id or session_has_intake_data(session):
        return
    draft = load_intake_draft(int(user_id))
    if draft and snapshot_has_content(draft):
        apply_intake_snapshot(session, draft)
        session["_intake_draft_restored"] = True


def note_intake_saved(user_id: int | None, session) -> None:
    """Drop the draft after the request is saved. The form clears on the next run."""
    if user_id:
        delete_intake_draft(int(user_id))
    session["_intake_draft_clear"] = True
