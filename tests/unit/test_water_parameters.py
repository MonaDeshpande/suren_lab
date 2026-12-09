"""Water Potability / Other parameters stay off the food parameter path."""

from services.protocols.test_catalog import (
    CATEGORY_FOOD,
    CATEGORY_WATER,
    default_test_keys_for_category,
)
from services.requests import SampleRow, _resolve_sample_tests, ctr_parameters_display
from services.test_packages import CTR_PARAMETER_OPTIONS
from services.water_parameters import (
    WATER_PARAMETER_POTABILITY,
    resolved_water_parameter,
    sync_water_sample_parameter,
    water_parameter_choice,
)


class _Cursor:
    def __init__(self):
        self.calls = []

    def execute(self, sql, params=None):
        self.calls.append((sql, params))


def test_potability_and_typed_other_resolve_to_those_labels():
    assert resolved_water_parameter("Potability", "", "") == (
        WATER_PARAMETER_POTABILITY,
        False,
    )
    assert resolved_water_parameter("Other", "Borewell", "") == ("Borewell", False)
    assert resolved_water_parameter("Other", "  ", "Potability") == ("", True)
    assert resolved_water_parameter("Borewell", "", "Potability") == ("Borewell", False)
    assert water_parameter_choice("Borewell") == ("Other", "Borewell")
    assert water_parameter_choice(
        "Borewell",
        known=["Potability", "Borewell", "Other"],
    ) == ("Borewell", "")
    assert water_parameter_choice("Potability") == ("Potability", "")

    sample = SampleRow(
        sr_no=1,
        sample_name="Tap",
        category=CATEGORY_WATER,
        parameters="Borewell",
        test_keys=default_test_keys_for_category(CATEGORY_WATER),
    )
    keys, parameters_display, tests_to_perform, *_rest = _resolve_sample_tests(
        sample, CATEGORY_WATER
    )
    assert keys
    assert parameters_display == "Borewell"
    assert tests_to_perform != parameters_display
    assert ctr_parameters_display(sample) == "Borewell"

    blank = SampleRow(
        sr_no=1,
        sample_name="Tap",
        category=CATEGORY_WATER,
        parameters="",
        test_keys=list(keys),
    )
    _keys, label, tests, *_rest = _resolve_sample_tests(blank, CATEGORY_WATER)
    assert label == ""
    assert tests == tests_to_perform

    potability = SampleRow(
        sr_no=1,
        sample_name="Tap",
        category=CATEGORY_WATER,
        parameters=WATER_PARAMETER_POTABILITY,
        test_keys=list(keys),
    )
    _keys, label, tests, *_rest = _resolve_sample_tests(potability, CATEGORY_WATER)
    assert label == WATER_PARAMETER_POTABILITY
    assert tests == tests_to_perform


def test_food_parameters_stay_unchanged_and_do_not_write_water_table():
    assert "FSSAI" in CTR_PARAMETER_OPTIONS
    assert "Basic Nutrition" in CTR_PARAMETER_OPTIONS
    assert "Detailed Nutrition" in CTR_PARAMETER_OPTIONS
    assert "Other" in CTR_PARAMETER_OPTIONS
    assert WATER_PARAMETER_POTABILITY not in CTR_PARAMETER_OPTIONS

    food = SampleRow(
        sr_no=1,
        sample_name="Jaggery",
        category=CATEGORY_FOOD,
        parameters="FSSAI",
    )
    assert ctr_parameters_display(food) == "FSSAI"

    cur = _Cursor()
    sync_water_sample_parameter(cur, 5, CATEGORY_FOOD, "FSSAI")
    sql, params = cur.calls[0]
    assert "DELETE FROM water_sample_parameters" in sql
    assert "INSERT" not in sql
    assert params == (5,)

    cur = _Cursor()
    sync_water_sample_parameter(cur, 9, CATEGORY_WATER, "Borewell")
    sql, params = cur.calls[0]
    assert "INSERT INTO water_sample_parameters" in sql
    assert params == (9, "Borewell", True)
