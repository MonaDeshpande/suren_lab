"""Reviewer draft serialization (no database)."""

import pandas as pd

from services.reviewer_report import (
    disabled_result_columns,
    restore_protocol_results,
)
from ui.reviewer_state import collect_reviewer_draft


def test_collect_reviewer_draft_shape(monkeypatch):
    monkeypatch.setattr(
        "ui.reviewer_state.get_widget",
        lambda field, code, default="": f"{field}-val",
    )
    monkeypatch.setattr(
        "ui.reviewer_state.get_specs_df",
        lambda code: __import__("pandas").DataFrame(
            [{"Sr": 1, "Test": "Moisture", "Result": "1.0"}]
        ),
    )
    draft = collect_reviewer_draft("SAMPLE-1")
    assert "widgets" in draft
    assert draft["widgets"]["ulr"] == "ulr-val"
    assert draft["specs"][0]["Test"] == "Moisture"


def test_restore_protocol_results_replaces_typed_result():
    specs = pd.DataFrame(
        [
            {
                "Key": "moisture",
                "Test": "Moisture",
                "Result": "typed",
                "Specification": "Not more than 7 %",
            }
        ]
    )
    locked = restore_protocol_results(specs, {"moisture": "4.2 %"})
    assert locked.loc[0, "Result"] == "4.2 %"
    assert locked.loc[0, "Specification"] == "Not more than 7 %"
    assert restore_protocol_results(locked, {"moisture": "4.2 %"}) is locked


def test_disabled_result_columns_skip_specification():
    specs = pd.DataFrame(
        [
            {
                "Sr": 1,
                "Test": "Moisture",
                "Key": "moisture",
                "Result": "4.2 %",
                "Specification": "Not more than 7 %",
                "Method": "FSSAI",
            }
        ]
    )
    assert disabled_result_columns(specs) == ["Sr", "Test", "Key", "Result"]
