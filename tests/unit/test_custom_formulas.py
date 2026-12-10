"""Unit tests for custom formula service helpers (no DB)."""

from __future__ import annotations

import pytest

from services.custom_formulas import (
    CustomFormula,
    CustomFormulaInput,
    _validate_inputs,
    build_lab_test,
    custom_formula_select_label,
    custom_formula_select_map,
    invalidate_cache,
)
from services.protocols.test_catalog import CATEGORY_FOOD, missing_required_inputs


def _sample_record() -> CustomFormula:
    return CustomFormula(
        id=7,
        test_key="custom_7",
        name="Extraneous Matter (on dry basis)",
        method="FSSAI Manual",
        unit="%",
        category=CATEGORY_FOOD,
        package_type=None,
        formula_display="Extraneous % = (W1-W2)×100/W",
        expression="((W1 - W2) * 100) / W",
        formula_kind="expression",
        version_label="Default",
        base_test_key="custom_7",
        use_dry_basis=True,
        moisture_input_key=None,
        is_active=True,
        is_validated=True,
        current_version_no=1,
        inputs=[
            CustomFormulaInput("W", "Weight of sample", "g"),
            CustomFormulaInput("W2", "Filter paper", "g"),
            CustomFormulaInput("W1", "Filter + matter", "g"),
        ],
    )


class TestBuildLabTest:
    def test_build_and_calculate(self):
        invalidate_cache()
        rec = _sample_record()
        test = build_lab_test(rec)
        assert test.key == "custom_7"
        assert len(test.inputs) >= 3
        display, numeric = test.calculate(
            {"W": "10", "W1": "5", "W2": "2"},
            {"moisture": 10.0},
        )
        assert numeric == 33.33
        assert display == "33.33"

    def test_missing_required_inputs(self):
        test = build_lab_test(_sample_record())
        missing = missing_required_inputs(test, {"W": "10"})
        assert len(missing) >= 2

    def test_select_label(self):
        label = custom_formula_select_label(_sample_record())
        assert label == "Extraneous Matter (on dry basis)"
        assert "FSSAI" not in label

    def test_select_map_keeps_key_when_names_repeat(self):
        first = _sample_record()
        second = CustomFormula(
            id=9,
            test_key="custom_9",
            name=first.name,
            method="Other method",
            unit="%",
            category=CATEGORY_FOOD,
            package_type=None,
            formula_display=first.formula_display,
            expression=first.expression,
            formula_kind="expression",
            version_label="Default",
            base_test_key="custom_9",
            use_dry_basis=True,
            moisture_input_key=None,
            is_active=True,
            is_validated=True,
            current_version_no=1,
            inputs=list(first.inputs),
        )
        mapped = custom_formula_select_map([first, second])
        assert mapped[f"{first.name} (custom_7)"] == "custom_7"
        assert mapped[f"{first.name} (custom_9)"] == "custom_9"

    def test_status_kind_returns_text_only(self):
        rec = CustomFormula(
            id=8,
            test_key="custom_8",
            name="Added color",
            method="",
            unit="",
            category=CATEGORY_FOOD,
            package_type=None,
            formula_display="Present or Absent",
            expression="",
            formula_kind="status",
            version_label="Present / Absent",
            base_test_key="added_color",
            use_dry_basis=False,
            moisture_input_key=None,
            is_active=True,
            is_validated=True,
            current_version_no=1,
            inputs=[
                CustomFormulaInput(
                    "color_result",
                    "Added Color",
                    field_type="choice",
                    choices=["Present", "Absent"],
                )
            ],
        )
        test = build_lab_test(rec, assignment_key="added_color")
        assert test.key == "added_color"
        display, numeric = test.calculate({"color_result": "Present"}, {})
        assert display == "Present"
        assert numeric is None

    def test_single_value_accepts_limit(self):
        rec = CustomFormula(
            id=9,
            test_key="custom_9",
            name="Iron",
            method="IS",
            unit="mg/L",
            category=CATEGORY_FOOD,
            package_type=None,
            formula_display="Record iron.",
            expression="",
            formula_kind="single_value",
            version_label="Direct entry",
            base_test_key="custom_9",
            use_dry_basis=False,
            moisture_input_key=None,
            is_active=True,
            is_validated=True,
            current_version_no=1,
            inputs=[CustomFormulaInput("iron", "Iron", "mg/L")],
        )
        test = build_lab_test(rec)
        assert test.accepts_comparison is True
        display, numeric = test.calculate({"iron": "<1"}, {})
        assert display == "<1"
        assert numeric is None
        display, numeric = test.calculate({"iron": "2.5"}, {})
        assert display == "2.5"
        assert numeric == 2.5


def _energy_record() -> CustomFormula:
    return CustomFormula(
        id=11,
        test_key="custom_11",
        name="Energy",
        method="IS 1656",
        unit="Kcal",
        category=CATEGORY_FOOD,
        package_type=None,
        formula_display="[(Protein + Carbohydrate) × 4] + [Fat × 9]",
        expression="(protein + carbohydrate) * 4 + total_fat * 9",
        formula_kind="expression",
        version_label="Default",
        base_test_key="custom_11",
        use_dry_basis=False,
        moisture_input_key=None,
        is_active=True,
        is_validated=True,
        current_version_no=1,
        inputs=[
            CustomFormulaInput("protein", "Protein %", "%", source_test_key="protein"),
            CustomFormulaInput(
                "carbohydrate", "Carbohydrate %", "%", source_test_key="carbohydrate"
            ),
            CustomFormulaInput("total_fat", "Fat %", "%", source_test_key="total_fat"),
        ],
    )


class TestPriorResultInputs:
    def test_saved_results_satisfy_required_fields_and_calculate(self):
        test = build_lab_test(_energy_record())
        ctx = {"protein": 10.0, "carbohydrate": 20.0, "total_fat": 5.0}
        assert missing_required_inputs(test, {}, ctx) == []
        _display, numeric = test.calculate({}, ctx)
        assert numeric == 165.0

    def test_empty_context_still_requires_a_typed_value(self):
        test = build_lab_test(_energy_record())
        missing = missing_required_inputs(test, {}, {})
        assert "Protein %" in missing
        assert "Carbohydrate %" in missing
        assert "Fat %" in missing
        _display, numeric = test.calculate(
            {"protein": "10", "carbohydrate": "20", "total_fat": "5"},
            {},
        )
        assert numeric == 165.0

    def test_duplicate_prior_test_is_rejected(self):
        with pytest.raises(ValueError, match="already used"):
            _validate_inputs(
                [
                    CustomFormulaInput("protein", "Protein %", source_test_key="protein"),
                    CustomFormulaInput("protein_2", "Protein again", source_test_key="protein"),
                ]
            )

    def test_prior_source_cannot_be_this_formula(self):
        with pytest.raises(ValueError, match="own saved result"):
            _validate_inputs(
                [CustomFormulaInput("custom_11", "Energy", source_test_key="custom_11")],
                own_test_key="custom_11",
            )
