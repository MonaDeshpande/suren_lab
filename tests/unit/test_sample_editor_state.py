"""Sample table session-state helpers used by Reception CTR save."""

from __future__ import annotations

from datetime import date
from unittest.mock import patch

import pandas as pd
import pytest

from services.customers import Customer
from services.requests import SampleRow, TestRequestData
from ui import components as ui_components


class _SessionState(dict):
    def get(self, key, default=None):
        return super().get(key, default)

    def pop(self, key, default=None):
        return super().pop(key, default)


@pytest.fixture
def session_state():
    state = _SessionState()
    with patch.object(ui_components.st, "session_state", state):
        yield state


def _filled_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "Sr. No": 1,
                "Name of sample": "Jaggery",
                "Code/batch no.": "05",
                "Sample qty.": "500gm",
                "Parameters": "FSSAI",
                "_sample_id": None,
                "_status": "pending",
            }
        ]
    )


class TestSampleEditorDfForRender:
    def test_merges_pending_batch_and_qty_edits(self, session_state):
        session_state[ui_components._SAMPLE_EDITOR_LIVE_KEY] = pd.DataFrame(
            ui_components._default_sample_rows()
        )
        session_state[ui_components._SAMPLE_EDITOR_WIDGET_KEY] = {
            "edited_rows": {
                0: {"Code/batch no.": "002", "Sample qty.": "100 gm"},
            },
            "added_rows": [],
            "deleted_rows": [],
        }
        out = ui_components._sample_editor_df_for_render()
        assert out.iloc[0]["Code/batch no."] == "002"
        assert out.iloc[0]["Sample qty."] == "100 gm"


class TestPersistSampleEditorState:
    def test_persist_merges_edited_rows_into_live(self, session_state):
        session_state[ui_components._SAMPLE_EDITOR_KEY] = pd.DataFrame(
            ui_components._default_sample_rows()
        )
        session_state[ui_components._SAMPLE_EDITOR_WIDGET_KEY] = {
            "edited_rows": {0: {"Name of sample": "Goda Masala", "Sample qty.": "1kg"}},
            "added_rows": [],
            "deleted_rows": [],
        }
        ui_components.persist_sample_editor_state()
        live = session_state[ui_components._SAMPLE_EDITOR_LIVE_KEY]
        assert live.iloc[0]["Name of sample"] == "Goda Masala"
        assert live.iloc[0]["Sample qty."] == "1kg"

    def test_round_trip_survives_widget_remount(self, session_state):
        filled = _filled_df()
        session_state[ui_components._SAMPLE_EDITOR_LIVE_KEY] = filled
        session_state[ui_components._SAMPLE_EDITOR_KEY] = pd.DataFrame(
            ui_components._default_sample_rows()
        )
        session_state.pop(ui_components._SAMPLE_EDITOR_WIDGET_KEY, None)
        out = ui_components._current_sample_editor_df()
        assert out.iloc[0]["Name of sample"] == "Jaggery"


class TestCurrentSampleEditorDf:
    def test_prefers_live_dataframe_over_empty_stored(self, session_state):
        session_state[ui_components._SAMPLE_EDITOR_KEY] = pd.DataFrame(
            ui_components._default_sample_rows()
        )
        session_state[ui_components._SAMPLE_EDITOR_LIVE_KEY] = _filled_df()
        # Streamlit stores EditingState on the widget key — not a DataFrame.
        session_state[ui_components._SAMPLE_EDITOR_WIDGET_KEY] = {
            "edited_rows": {0: {"Name of sample": "Jaggery"}},
            "added_rows": [],
            "deleted_rows": [],
        }

        out = ui_components._current_sample_editor_df()
        assert out.iloc[0]["Name of sample"] == "Jaggery"
        assert out.iloc[0]["Parameters"] == "FSSAI"

    def test_widget_editing_state_is_not_treated_as_table(self, session_state):
        session_state[ui_components._SAMPLE_EDITOR_KEY] = pd.DataFrame(
            ui_components._default_sample_rows()
        )
        session_state[ui_components._SAMPLE_EDITOR_WIDGET_KEY] = {
            "edited_rows": {},
            "added_rows": [],
            "deleted_rows": [],
        }

        out = ui_components._current_sample_editor_df()
        assert not ui_components._sample_row_nonempty(out.iloc[0].to_dict())

    def test_reset_clears_live_and_widget(self, session_state):
        session_state[ui_components._SAMPLE_EDITOR_WIDGET_KEY] = {"edited_rows": {}}
        session_state[ui_components._SAMPLE_EDITOR_LIVE_KEY] = _filled_df()
        ui_components._reset_sample_editor(_filled_df())
        assert ui_components._SAMPLE_EDITOR_WIDGET_KEY not in session_state
        assert (
            session_state[ui_components._SAMPLE_EDITOR_LIVE_KEY].iloc[0]["Name of sample"]
            == "Jaggery"
        )


class TestAddSampleRowSerial:
    def test_two_adds_get_next_serials(self, session_state):
        ui_components.add_sample_row_to_editor()
        first = session_state[ui_components._SAMPLE_EDITOR_LIVE_KEY]
        assert list(first["Sr. No"]) == [1, 2]

        ui_components.add_sample_row_to_editor()
        second = session_state[ui_components._SAMPLE_EDITOR_LIVE_KEY]
        assert list(second["Sr. No"]) == [1, 2, 3]


class TestSetSampleRowCategory:
    def test_water_on_one_row_leaves_the_other_food(self, session_state):
        session_state[ui_components._SAMPLE_EDITOR_LIVE_KEY] = pd.DataFrame(
            ui_components._default_sample_rows(2)
        )
        ui_components.set_sample_row_category(0, "Water")
        live = session_state[ui_components._SAMPLE_EDITOR_LIVE_KEY]
        assert list(live["Category"]) == ["Water", "Food"]
        assert ui_components._category_key_from_row(
            live.iloc[0].to_dict(), {"Water": "water", "Food": "food"}
        ) == "water"

    def test_other_name_stays_custom(self, session_state):
        session_state[ui_components._SAMPLE_EDITOR_LIVE_KEY] = pd.DataFrame(
            ui_components._default_sample_rows(1)
        )
        ui_components.set_sample_row_category(0, "Soil")
        live = session_state[ui_components._SAMPLE_EDITOR_LIVE_KEY]
        assert live.iloc[0]["Category"] == "Other"
        assert live.iloc[0]["_category_other"] == "Soil"
        assert (
            ui_components._category_key_from_row(live.iloc[0].to_dict(), {"Food": "food"})
            == "Soil"
        )
        ui_components.set_sample_row_category(0, "Other")
        kept = session_state[ui_components._SAMPLE_EDITOR_LIVE_KEY].iloc[0]
        assert kept["Category"] == "Other"
        assert kept["_category_other"] == "Soil"


class TestCategorySelectColumn:
    def test_custom_name_maps_onto_other(self):
        raw = pd.DataFrame(
            [
                {
                    "Sr. No": 1,
                    "Category": "Soil",
                    "Name of sample": "Field soil",
                    "Code/batch no.": "",
                    "Sample qty.": "",
                    "Parameters": "",
                    "_sample_id": None,
                    "_status": "pending",
                }
            ]
        )
        out = ui_components._normalize_ctr_df(raw)
        assert out.iloc[0]["Category"] == "Other"
        assert out.iloc[0]["_category_other"] == "Soil"
        assert (
            ui_components._category_key_from_row(out.iloc[0].to_dict(), {"Food": "food"})
            == "Soil"
        )

    def test_known_category_clears_typed_name(self):
        raw = pd.DataFrame(ui_components._default_sample_rows(1))
        raw.loc[0, "Category"] = "Water"
        raw.loc[0, "_category_other"] = "Soil"
        out = ui_components._normalize_ctr_df(raw)
        assert out.iloc[0]["Category"] == "Water"
        assert out.iloc[0]["_category_other"] == ""

    def test_started_row_keeps_category_when_table_edit_changes_it(self):
        previous = pd.DataFrame(ui_components._default_sample_rows(1))
        previous.loc[0, "Category"] = "Water"
        previous.loc[0, "_sample_id"] = 9
        previous.loc[0, "_status"] = "in_progress"
        edited = previous.copy()
        edited.loc[0, "Category"] = "Food"
        restored = ui_components._restore_locked_row_categories(previous, edited)
        assert restored.iloc[0]["Category"] == "Water"


class TestSetSampleRowText:
    def test_name_and_batch_update_only_that_row(self, session_state):
        base = pd.DataFrame(ui_components._default_sample_rows(2))
        base.loc[0, "Category"] = "Water"
        base.loc[1, "Category"] = "Micro"
        base.loc[1, "Name of sample"] = "Paneer"
        base.loc[1, "Code/batch no."] = "B2"
        session_state[ui_components._SAMPLE_EDITOR_LIVE_KEY] = base

        ui_components.set_sample_row_text(0, "Name of sample", "Potable Water")
        ui_components.set_sample_row_text(0, "Code/batch no.", "BW-01")
        live = session_state[ui_components._SAMPLE_EDITOR_LIVE_KEY]
        assert live.iloc[0]["Name of sample"] == "Potable Water"
        assert live.iloc[0]["Code/batch no."] == "BW-01"
        assert live.iloc[0]["Category"] == "Water"
        assert live.iloc[1]["Name of sample"] == "Paneer"
        assert live.iloc[1]["Code/batch no."] == "B2"
        assert live.iloc[1]["Category"] == "Micro"


class _Header:
    def __init__(self, appearance_text: str, protocol_no: str) -> None:
        self.appearance_text = appearance_text
        self.protocol_no = protocol_no


class TestSyncRequestPrefill:
    def test_replaces_blank_protocol_and_sample_details(self, session_state):
        session_state["_prefill_request_key"] = "req:1"
        session_state["workflow_protocol_no_1"] = ""
        session_state["f_storage_temperature_1"] = ""
        session_state["f_storage_temperature_other_1"] = "leftover"
        session_state["f_sampling_done_by_1"] = "--"
        session_state["f_sample_drawn_by_1"] = "leftover name"
        session_state["f_service_type_1"] = ""
        session_state["f_delivery_mode_1"] = []
        session_state["f_decision_choice_1"] = "Not specified"
        session_state["f_test_method_spec_1"] = ""
        session_state["workflow_protocol_no_9"] = "STALE"
        session_state["f_storage_temperature_9"] = "Room Temp"
        session_state["sample_row_water_param_3"] = "Potability"

        sample = SampleRow(
            id=5,
            sr_no=1,
            sample_name="Tap water",
            category="water",
            quantity="1 L",
            protocol_no="",
            storage_temperature="Room Temp",
            sampling_by_lab=True,
            decision_rule=False,
            service_type="Urgent",
            delivery_mode="Email/Whatsapp",
            test_method_spec="IS 10500",
            status="pending",
        )
        request = TestRequestData(
            customer=Customer(
                customer_name="Acme",
                address="Addr",
                contact_person="Ravi",
                contact_number="1",
                email="a@b.com",
                gst_number="",
            ),
            request_date=date(2026, 12, 1),
            lab_code="SLS/26/1",
            samples=[sample],
            request_id=2,
        )
        header = _Header("Clear liquid", "P-77")

        with (
            patch("services.users.list_active_analysts", return_value=[]),
            patch("services.parameter_master.custom_parameter_labels", return_value=[]),
            patch(
                "services.sample_categories.all_sample_categories",
                return_value={"water": "Water", "food": "Food"},
            ),
            patch(
                "services.protocol_store.get_protocol_header",
                return_value=header,
            ),
        ):
            ui_components._sync_request_prefill(request)

        assert session_state["workflow_protocol_no_1"] == "P-77"
        assert session_state["f_storage_temperature_1"] == "Room Temp"
        assert session_state["f_storage_temperature_other_1"] == ""
        assert session_state["f_sampling_done_by_1"] == "Laboratory Representative"
        assert session_state["f_sample_drawn_by_1"] == "--"
        assert session_state["f_service_type_1"] == "Urgent"
        assert session_state["f_delivery_mode_1"] == ["Email/Whatsapp"]
        assert session_state["f_decision_choice_1"] == "No"
        assert session_state["f_test_method_spec_1"] == "IS 10500"
        assert "workflow_protocol_no_9" not in session_state
        assert "f_storage_temperature_9" not in session_state
        assert "sample_row_water_param_3" not in session_state

    def test_sampling_dropdown_values_round_trip(self):
        assert ui_components.sampling_done_by_widget_value(True) == (
            "Laboratory Representative"
        )
        assert ui_components.sampling_done_by_widget_value(False) == "--"
        assert ui_components.sampling_done_by_widget_value(None) == "--"
        assert ui_components.sample_drawn_by_widget_value("customer", None) == "Customer"
        assert ui_components.sample_drawn_by_widget_value("", False) == "Customer"
        assert ui_components.sample_drawn_by_widget_value("", None) == "--"
        assert ui_components.sample_drawn_by_widget_value("Ravi", True) == "Ravi"
        assert ui_components.sample_drawn_by_options("Ravi") == [
            "--",
            "Customer",
            "Ravi",
        ]
        assert ui_components.sample_drawn_by_for_save("--") == ""
        assert ui_components.sample_drawn_by_for_save("Customer") == "Customer"
        assert ui_components.sample_drawn_by_for_save("Ravi") == "Ravi"
        assert ui_components.sampling_by_lab_for_save("Laboratory Representative") is True
        assert ui_components.sampling_by_lab_for_save("--") is None
