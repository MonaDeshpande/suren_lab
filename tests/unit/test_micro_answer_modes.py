"""Micro protocol answer modes: value, quantitative, qualitative."""

from __future__ import annotations

import pytest

from services.protocols.test_catalog import (
    format_micro_quantitative_scientific,
    get_test,
    missing_required_inputs,
    normalize_micro_result_text,
)


class TestFormatMicroQuantitativeScientific:
    def test_3000(self):
        assert format_micro_quantitative_scientific(3000) == "3.0 x 10³"

    def test_2500(self):
        assert format_micro_quantitative_scientific(2500) == "2.5 x 10³"

    def test_zero(self):
        assert format_micro_quantitative_scientific(0) == "0"

    def test_negative_raises(self):
        with pytest.raises(ValueError, match="negative"):
            format_micro_quantitative_scientific(-1)


class TestCalcMicroResultModes:
    def _calc(self, inputs: dict) -> str:
        test = get_test("total_plate_count")
        display, numeric = test.calculate(inputs, {})
        assert numeric is None
        return display

    def test_value_mode_legacy(self):
        assert self._calc({"result_value": "3.0 x 10³"}) == "3.0 x 10³"

    def test_value_star_notation(self):
        assert self._calc({"result_value": "3.0*10^3"}) == "3.0 x 10³"

    def test_value_spaced_and_e_notation(self):
        assert self._calc({"result_value": "3.0 x 10^3"}) == "3.0 x 10³"
        assert self._calc({"result_value": "3.0e3"}) == "3.0 x 10³"

    def test_value_keeps_comparator_and_typed_mantissa(self):
        assert self._calc({"result_value": "<1.0*10^1"}) == "<1.0 x 10¹"
        assert self._calc({"result_value": "3*10^3"}) == "3 x 10³"

    def test_value_plain_text_unchanged(self):
        assert self._calc({"result_value": "Absent"}) == "Absent"
        assert self._calc({"result_value": "< 10"}) == "< 10"

    def test_value_keeps_trailing_unit(self):
        assert (
            normalize_micro_result_text("3.0 * 10^3 cfu/gm")
            == "3.0 x 10³ cfu/gm"
        )
        assert (
            normalize_micro_result_text("< 1.0*10^1 cfu/gm")
            == "<1.0 x 10¹ cfu/gm"
        )

    def test_value_space_after_decimal(self):
        assert normalize_micro_result_text("<1. 0*10^1") == "<1.0 x 10¹"
        assert (
            normalize_micro_result_text("<1. 0*10^1 cfu/gm")
            == "<1.0 x 10¹ cfu/gm"
        )
        assert normalize_micro_result_text("1 .0*10^2") == "1.0 x 10²"

    def test_quantitative_mode(self):
        assert self._calc(
            {
                "answer_mode": "quantitative",
                "colony_count": "30",
                "dilution_factor": "100",
            }
        ) == "3.0 x 10³"

    def test_qualitative_present(self):
        assert self._calc(
            {"answer_mode": "qualitative", "qualitative_result": "Present"}
        ) == "Present"

    def test_qualitative_absent(self):
        assert self._calc(
            {"answer_mode": "qualitative", "qualitative_result": "Absent"}
        ) == "Absent"

    def test_quantitative_missing_colony(self):
        test = get_test("total_plate_count")
        with pytest.raises(ValueError, match="colony_count"):
            test.calculate(
                {"answer_mode": "quantitative", "dilution_factor": "10"},
                {},
            )


class TestMissingRequiredMicroAnswerMode:
    def test_quantitative_skips_result_value(self):
        test = get_test("total_plate_count")
        missing = missing_required_inputs(
            test,
            {
                "answer_mode": "quantitative",
                "colony_count": "1",
                "dilution_factor": "1",
            },
        )
        assert "Result" not in missing

    def test_value_requires_result(self):
        test = get_test("total_plate_count")
        missing = missing_required_inputs(test, {"answer_mode": "value"})
        assert "Result" in missing
