"""Reviewer choice of which protocol tests appear on the final report."""

from __future__ import annotations

import pandas as pd

from services.reviewer_report import (
    default_include_on_final_report,
    ensure_report_include_columns,
    included_test_keys_from_specs,
)
from services.samples import restrict_report_keys


def test_moisture_starts_off_the_final_report():
    assert default_include_on_final_report("moisture") is False
    assert default_include_on_final_report("protein") is True


def test_explicit_moisture_choice_is_kept():
    df = pd.DataFrame(
        [
            {"Test": "Moisture", "Key": "moisture", "Include": True},
            {"Test": "Protein", "Key": "protein", "Include": False},
        ]
    )
    assert included_test_keys_from_specs(df) == {"moisture"}
    again = ensure_report_include_columns(df)
    assert bool(again.loc[again["Key"] == "moisture", "Include"].iloc[0]) is True


def test_missing_include_column_defaults_moisture_off():
    df = pd.DataFrame(
        [
            {"Test": "Moisture", "Key": "moisture"},
            {"Test": "Protein", "Key": "protein"},
        ]
    )
    out = ensure_report_include_columns(df)
    included = included_test_keys_from_specs(out)
    assert included == {"protein"}


def test_restrict_report_keys_leaves_callers_unchanged_without_a_choice():
    keys = {"moisture", "protein"}
    assert restrict_report_keys(keys, None) == keys
    assert restrict_report_keys(keys, {"moisture"}) == {"moisture"}
