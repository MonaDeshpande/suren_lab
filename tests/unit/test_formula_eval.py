"""Unit tests for services/formula_eval.py."""

from __future__ import annotations

import pytest

from services.formula_eval import (
    apply_dry_basis,
    calculate_custom,
    evaluate_expression,
    expression_uses_input,
    moisture_for_dry_basis,
    substitute_and_format,
)


class TestEvaluateExpression:
    def test_basic_arithmetic(self):
        names = {"W": 10.0, "W1": 5.0, "W2": 2.0}
        result = evaluate_expression("((W1 - W2) * 100) / W", names)
        assert result == 30.0

    def test_case_insensitive_keys(self):
        names = {"w": 4.0, "w1": 3.0}
        result = evaluate_expression("w1 * 100 / w", names)
        assert result == 75.0

    def test_division_by_zero_raises(self):
        with pytest.raises(ValueError, match="Invalid formula expression"):
            evaluate_expression("10 / W", {"W": 0.0})


class TestDryBasis:
    def test_apply_dry_basis(self):
        assert apply_dry_basis(10.0, 20.0) == 12.5

    def test_moisture_from_ctx(self):
        moisture = moisture_for_dry_basis({"moisture": 15.0}, {})
        assert moisture == 15.0

    def test_calculate_with_dry_basis(self):
        display, numeric = calculate_custom(
            "((W1 - W2) * 100) / W",
            {"W": 10.0, "W1": 5.0, "W2": 2.0},
            {"moisture": 10.0},
            ["W", "W1", "W2"],
            use_dry_basis=True,
        )
        assert numeric == 33.33
        assert display == "33.33"


class TestPriorResults:
    def test_saved_result_when_box_empty(self):
        display, numeric = calculate_custom(
            "(protein + carbohydrate) * 4 + total_fat * 9",
            {"protein": "", "carbohydrate": "", "total_fat": ""},
            {"protein": 10, "carbohydrate": 20, "total_fat": 5},
            ["protein", "carbohydrate", "total_fat"],
            prior_sources={
                "protein": "protein",
                "carbohydrate": "carbohydrate",
                "total_fat": "total_fat",
            },
            prior_labels={
                "protein": "Protein %",
                "carbohydrate": "Carbohydrate %",
                "total_fat": "Fat %",
            },
        )
        assert numeric == 165.0
        assert display == "165.0"

    def test_typed_value_wins_over_saved_result(self):
        _display, numeric = calculate_custom(
            "protein * 2",
            {"protein": "3"},
            {"protein": 10},
            ["protein"],
            prior_sources={"protein": "protein"},
            prior_labels={"protein": "Protein %"},
        )
        assert numeric == 6.0

    def test_validation_uses_typed_values_when_nothing_is_saved(self):
        _display, numeric = calculate_custom(
            "(protein + carbohydrate) * 4 + total_fat * 9",
            {"protein": "10", "carbohydrate": "20", "total_fat": "5"},
            {},
            ["protein", "carbohydrate", "total_fat"],
            prior_sources={
                "protein": "protein",
                "carbohydrate": "carbohydrate",
                "total_fat": "total_fat",
            },
        )
        assert numeric == 165.0

    def test_mixed_abbreviation_and_saved_result(self):
        _display, numeric = calculate_custom(
            "W * protein",
            {"W": "2", "protein": ""},
            {"protein": 4},
            ["W", "protein"],
            prior_sources={"protein": "protein"},
        )
        assert numeric == 8.0

    def test_missing_prior_names_the_label(self):
        with pytest.raises(ValueError, match="Protein %"):
            calculate_custom(
                "protein * 2",
                {},
                {},
                ["protein"],
                prior_sources={"protein": "protein"},
                prior_labels={"protein": "Protein %"},
            )


class TestLabelNames:
    def test_energy_expression_uses_labels(self):
        display, numeric = calculate_custom(
            "(Protein +Carbohydrate)*4 +Fat*9",
            {"protein": "6.51", "carbohydrate": "63.84", "total_fat": "21.91"},
            {},
            ["protein", "carbohydrate", "total_fat"],
            prior_labels={
                "protein": "Protein",
                "carbohydrate": "Carbohydrate",
                "total_fat": "Fat",
            },
        )
        assert numeric == 478.59
        assert display == "478.59"

    def test_energy_expression_allows_square_brackets(self):
        _display, numeric = calculate_custom(
            "[(Protein +Carbohydrate)*4] +[Fat*9]",
            {"protein": "6.51", "carbohydrate": "63.84", "total_fat": "21.91"},
            {},
            ["protein", "carbohydrate", "total_fat"],
            prior_labels={
                "protein": "Protein",
                "carbohydrate": "Carbohydrate",
                "total_fat": "Fat",
            },
        )
        assert numeric == 478.59

    def test_mixed_brackets_still_calculate(self):
        _display, numeric = calculate_custom(
            "[(W1 - W2) * 100] / W",
            {"W": "10", "W1": "5", "W2": "2"},
            {},
            ["W", "W1", "W2"],
        )
        assert numeric == 30.0

    def test_abbreviation_keys_still_calculate(self):
        _display, numeric = calculate_custom(
            "((W1 - W2) * 100) / W",
            {"W": "10", "W1": "5", "W2": "2"},
            {},
            ["W", "W1", "W2"],
            prior_labels={
                "W": "Weight of sample taken (W)",
                "W1": "Weight of Filter Paper + Dry matter (W1)",
                "W2": "Weight of Filter Paper (W2)",
            },
        )
        assert numeric == 30.0

    def test_label_in_expression_marks_input_required(self):
        expr = "(Protein +Carbohydrate)*4 +Fat*9"
        assert expression_uses_input("total_fat", "Fat", expr) is True
        assert expression_uses_input("protein", "Protein", expr) is True
        assert expression_uses_input("W", "Weight of sample taken (W)", expr) is False

    def test_worked_line_replaces_label(self):
        line = substitute_and_format(
            "(Protein +Carbohydrate)*4 +Fat*9",
            {"protein": "6.51", "carbohydrate": "63.84", "total_fat": "21.91"},
            ["protein", "carbohydrate", "total_fat"],
            "478.59",
            field_labels={
                "protein": "Protein",
                "carbohydrate": "Carbohydrate",
                "total_fat": "Fat",
            },
        )
        assert "6.51" in line
        assert "21.91" in line
        assert "Fat" not in line


class TestSubstituteAndFormat:
    def test_substitute(self):
        line = substitute_and_format(
            "((W1 - W2) * 100) / W",
            {"W": 10.0, "W1": 5.0, "W2": 2.0},
            ["W", "W1", "W2"],
            "30",
        )
        assert "30" in line
        assert "=" in line
