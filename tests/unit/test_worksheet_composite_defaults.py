"""Unit tests for composite worksheet input defaults."""

from __future__ import annotations

from services.worksheet_inputs import (
    apply_composite_defaults,
    borrow_added_sugar_inputs,
)


def test_moisture_w1_from_dish_and_sample():
    result = apply_composite_defaults(
        "moisture",
        {"empty_dish": "10", "w": "5"},
    )
    assert result["w1"] == "15.0"


def test_moisture_preserves_existing_w1():
    result = apply_composite_defaults(
        "moisture",
        {"empty_dish": "10", "w": "5", "w1": "16"},
    )
    assert result["w1"] == "16"


def test_added_sugar_borrows_blank_weight_and_concentration():
    result = borrow_added_sugar_inputs(
        {"br": "23.5", "fehling": "10"},
        {"sample_wt": "1.0201", "sugar_conc": "0.227", "br": "22.5", "fehling": "10"},
    )
    assert result["sample_wt"] == "1.0201"
    assert result["sugar_conc"] == "0.227"
    assert result["br"] == "23.5"
    assert result["fehling"] == "10"


def test_added_sugar_keeps_entered_weight():
    result = borrow_added_sugar_inputs(
        {"sample_wt": "2", "sugar_conc": ""},
        {"sample_wt": "1.0201", "sugar_conc": "0.227"},
    )
    assert result["sample_wt"] == "2"
    assert result["sugar_conc"] == "0.227"


def test_total_ash_wet_before_ign_from_crucible_and_sample():
    result = apply_composite_defaults(
        "total_ash_wet",
        {"w1": "12", "w": "3"},
    )
    assert result["before_ign"] == "15.0"
