"""Unsaved New sample registration survives leaving Reception."""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from services.intake_draft import (
    apply_intake_snapshot,
    intake_snapshot_from_session,
    note_intake_saved,
    persist_intake_draft_if_content,
    prepare_intake_session,
    snapshot_has_content,
)


def _water_session() -> dict:
    frame = pd.DataFrame(
        [
            {
                "Sr. No": 1,
                "Category": "Water",
                "Name of sample": "Drinking Water",
                "Code/batch no.": "",
                "Sample qty.": "1 litre",
                "Parameters": "Potability",
                "_sample_id": None,
                "_status": "pending",
            }
        ]
    )
    return {
        "sample_editor_live": frame,
        "sample_row_category_choice_0": "Water",
        "sample_row_water_param_0": "Potability",
        "f_lab_code": "SLS/26/1008",
        "verify_qty_checked_1": "Yes",
        "intake_customer_id": 4,
        "f_number_of_samples": 1,
    }


def test_best_before_reloads_as_a_date_and_blank_date_is_empty():
    restored: dict = {}
    apply_intake_snapshot(
        restored,
        {
            "sample_editor": [],
            "fields": {
                "f_best_before_1": "2027-12-01",
                "f_mfg_date_1": "",
                "f_lab_code": "SLS/26/1008",
            },
        },
    )
    assert restored["f_best_before_1"] == date(2027, 12, 1)
    assert restored["f_mfg_date_1"] is None
    assert restored["f_lab_code"] == "SLS/26/1008"


def test_water_row_draft_reloads_name_category_and_parameter():
    snapshot = intake_snapshot_from_session(_water_session())
    assert snapshot_has_content(snapshot)
    restored: dict = {}
    apply_intake_snapshot(restored, snapshot)
    row = restored["sample_editor_live"].to_dict(orient="records")[0]
    assert row["Name of sample"] == "Drinking Water"
    assert row["Category"] == "Water"
    assert row["Parameters"] == "Potability"
    assert row["Sample qty."] == "1 litre"
    assert restored["sample_row_category_choice_0"] == "Water"
    assert restored["f_lab_code"] == "SLS/26/1008"
    assert restored["verify_qty_checked_1"] == "Yes"
    assert restored["intake_customer_id"] == 4


def test_empty_session_does_not_overwrite_stored_draft(monkeypatch):
    stored = intake_snapshot_from_session(_water_session())
    saved: list = []
    monkeypatch.setattr(
        "services.intake_draft.save_intake_draft",
        lambda user_id, draft: saved.append((user_id, draft)),
    )
    monkeypatch.setattr(
        "services.intake_draft.load_intake_draft",
        lambda user_id: stored,
    )

    assert persist_intake_draft_if_content(1, {}) is False
    assert saved == []

    session: dict = {}
    prepare_intake_session(1, session)
    row = session["sample_editor_live"].to_dict(orient="records")[0]
    assert row["Name of sample"] == "Drinking Water"
    assert row["Parameters"] == "Potability"


def test_apply_button_key_is_not_saved_or_restored():
    session = _water_session()
    session["intake_apply_package"] = True
    session["intake_remove_test_1_with_logo_appearance"] = True
    session["intake_method_1_moisture"] = "IS 15279"
    snapshot = intake_snapshot_from_session(session)
    assert "intake_apply_package" not in snapshot["fields"]
    assert "intake_remove_test_1_with_logo_appearance" not in snapshot["fields"]
    assert snapshot["fields"]["intake_method_1_moisture"] == "IS 15279"

    snapshot["fields"]["intake_apply_package"] = True
    snapshot["fields"]["intake_remove_test_1_with_logo_appearance"] = True
    restored: dict = {}
    apply_intake_snapshot(restored, snapshot)
    assert "intake_apply_package" not in restored
    assert "intake_remove_test_1_with_logo_appearance" not in restored
    assert restored["f_lab_code"] == "SLS/26/1008"
    assert restored["intake_method_1_moisture"] == "IS 15279"


class _UnboundWidgetSession(dict):
    """Lists sample_editor_widget, but reading it raises Streamlit's KeyError."""

    def keys(self):
        names = list(super().keys())
        if "sample_editor_widget" not in names:
            names.append("sample_editor_widget")
        return names

    def __getitem__(self, key):
        if key == "sample_editor_widget":
            raise KeyError(
                'st.session_state has no key "sample_editor_widget". '
                "Did you forget to initialize it?"
            )
        return super().__getitem__(key)


def test_unbound_sample_editor_widget_does_not_block_water_draft(monkeypatch):
    session = _UnboundWidgetSession(_water_session())
    with pytest.raises(KeyError, match="sample_editor_widget"):
        session["sample_editor_widget"]

    snapshot = intake_snapshot_from_session(session)
    assert snapshot["fields"]["f_lab_code"] == "SLS/26/1008"
    row = snapshot["sample_editor"][0]
    assert row["Name of sample"] == "Drinking Water"
    assert row["Category"] == "Water"
    assert row["Parameters"] == "Potability"

    def _unused(_user_id):
        raise AssertionError("stored draft unused")

    monkeypatch.setattr("services.intake_draft.load_intake_draft", _unused)
    prepare_intake_session(1, session)
    kept = session["sample_editor_live"].to_dict(orient="records")[0]
    assert kept["Name of sample"] == "Drinking Water"
    assert kept["Parameters"] == "Potability"
    assert session["f_lab_code"] == "SLS/26/1008"


def test_successful_save_removes_the_draft(monkeypatch):
    deleted: list[int] = []
    monkeypatch.setattr(
        "services.intake_draft.delete_intake_draft",
        lambda user_id: deleted.append(user_id),
    )
    session = _water_session()
    note_intake_saved(3, session)
    assert deleted == [3]
    assert session["_intake_draft_clear"] is True

    prepare_intake_session(3, session)
    assert deleted == [3, 3]
    assert "f_lab_code" not in session
    assert "sample_editor_live" not in session
    assert "sample_row_category_choice_0" not in session
    assert "_intake_draft_clear" not in session
