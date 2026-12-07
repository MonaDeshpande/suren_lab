"""
Unit tests for shared lab formula catalog (TC-FOR-*).
"""

from __future__ import annotations

import pytest

from services.protocols.test_catalog import (
    CATEGORY_FOOD,
    CATEGORY_WATER,
    FOOD_TEST_KEYS,
    TEST_CATALOG,
    WATER_TEST_KEYS,
    default_test_keys_for_category,
    excess_decimal_inputs,
    get_test,
    missing_required_inputs,
    tests_for_category as _catalog_tests_for_category,
)


MOISTURE_CTX = {"moisture": 6.0}
BN_MOISTURE_CTX = {"moisture": 6.0}


class TestAppearance:
    def test_happy(self):
        display, numeric = get_test("appearance").calculate(
            {"appearance_obs": "Light brown crystalline"}, {}
        )
        assert display == "Light brown crystalline"
        assert numeric is None

    def test_missing(self):
        with pytest.raises(ValueError, match="appearance_obs"):
            get_test("appearance").calculate({"appearance_obs": "  "}, {})


class TestMoisture:
    def test_happy(self):
        display, numeric = get_test("moisture").calculate(
            {"w1": 10.5, "w2": 10.2, "w": 5.0}, {}
        )
        assert display == "6.0"
        assert numeric == 6.0

    def test_zero_weight(self):
        with pytest.raises(ValueError, match="cannot be zero"):
            get_test("moisture").calculate({"w1": 10.5, "w2": 10.2, "w": 0}, {})

    def test_missing_required_inputs(self):
        missing = missing_required_inputs(
            get_test("moisture"),
            {"empty_dish": 1.0},
        )
        assert "Weight of dish + Sample before drying (W1)" in missing
        assert "Weight of sample taken (W)" in missing
        assert "Weight of dish + Sample after drying (W2)" in missing


class TestTotalAsh:
    def test_dry_basis_with_ctx(self):
        display, numeric = get_test("total_ash").calculate(
            {"w1": 20.0, "w2": 20.15, "w": 5.0},
            MOISTURE_CTX,
        )
        assert display == "3.19"
        assert numeric == 3.19

    def test_missing_moisture(self):
        with pytest.raises(ValueError, match="Moisture"):
            get_test("total_ash").calculate(
                {"w1": 20.0, "w2": 20.15, "w": 5.0},
                {},
            )

    def test_moisture_pct_override(self):
        display, numeric = get_test("total_ash").calculate(
            {"w1": 20.0, "w2": 20.15, "w": 5.0, "moisture_pct": 6.0},
            {},
        )
        assert numeric == 3.19
        assert display == "3.19"

    def test_moisture_100_invalid(self):
        with pytest.raises(ValueError, match="Invalid moisture"):
            get_test("total_ash").calculate(
                {"w1": 20.0, "w2": 20.15, "w": 5.0},
                {"moisture": 100.0},
            )

    def test_zero_weight(self):
        with pytest.raises(ValueError, match="cannot be zero"):
            get_test("total_ash").calculate(
                {"w1": 20.0, "w2": 20.15, "w": 0},
                MOISTURE_CTX,
            )


class TestAcidInsoluble:
    def test_dry_basis(self):
        display, numeric = get_test("acid_insoluble_ash").calculate(
            {"w1": 20.0, "w2": 20.05, "w": 5.0},
            MOISTURE_CTX,
        )
        assert display == "1.06"
        assert numeric == 1.06

    def test_missing_moisture(self):
        with pytest.raises(ValueError, match="Moisture"):
            get_test("acid_insoluble_ash").calculate(
                {"w1": 20.0, "w2": 20.05, "w": 5.0},
                {},
            )


class TestAddedColor:
    def test_absent(self):
        display, numeric = get_test("added_color").calculate(
            {"color_result": "Absent"}, {}
        )
        assert display == "Absent"
        assert numeric is None

    def test_empty(self):
        with pytest.raises(ValueError, match="color_result"):
            get_test("added_color").calculate({"color_result": ""}, {})


class TestExtraneous:
    def test_dry_basis(self):
        display, numeric = get_test("extraneous_matter").calculate(
            {"w": 10, "w2_filter": 1.0, "w1_matter": 1.2},
            MOISTURE_CTX,
        )
        assert display == "2.13"
        assert numeric == 2.13

    def test_zero_weight(self):
        with pytest.raises(ValueError, match="cannot be zero"):
            get_test("extraneous_matter").calculate(
                {"w": 0, "w2_filter": 1.0, "w1_matter": 1.2},
                MOISTURE_CTX,
            )


class TestInvertSugar:
    def test_dry_basis(self):
        display, numeric = get_test("invert_sugar").calculate(
            {"sugar_conc": 0.5, "sample_wt": 5.0, "br_invert": 25.0},
            MOISTURE_CTX,
        )
        assert display == "106.38"
        assert numeric == 106.38

    def test_zero_br(self):
        with pytest.raises(ValueError, match="non-zero"):
            get_test("invert_sugar").calculate(
                {"sugar_conc": 0.5, "sample_wt": 5.0, "br_invert": 0},
                MOISTURE_CTX,
            )


class TestReducingSugar:
    def test_dry_basis(self):
        # Conc×250×10/(Wt×B.R.) then dry: wet=5.0; dry=5×100/94≈5.32
        display, numeric = get_test("reducing_sugar").calculate(
            {"sugar_conc": 0.5, "sample_wt": 5.0, "br_reducing": 50.0},
            MOISTURE_CTX,
        )
        assert display == "5.32"
        assert numeric == 5.32

    def test_zero_br(self):
        with pytest.raises(ValueError, match="non-zero"):
            get_test("reducing_sugar").calculate(
                {"sugar_conc": 0.5, "sample_wt": 5.0, "br_reducing": 0},
                MOISTURE_CTX,
            )


class TestSucrose:
    def test_from_context(self):
        # (106.38 − 53.19) × 0.95 ≈ 50.53
        display, numeric = get_test("sucrose").calculate(
            {},
            {"invert_sugar": 106.38, "reducing_sugar": 53.19},
        )
        assert display == "50.53"
        assert numeric == 50.53

    def test_manual_override(self):
        # (80 − 30) × 0.95 = 47.5
        display, numeric = get_test("sucrose").calculate(
            {"invert_dry": 80, "reducing_dry": 30},
            {},
        )
        assert display == "47.5"
        assert numeric == 47.5

    def test_missing_deps(self):
        with pytest.raises(ValueError, match="invert_sugar"):
            get_test("sucrose").calculate({}, {})


class TestSulphatedAsh:
    def test_dry_basis(self):
        display, numeric = get_test("sulphated_ash").calculate(
            {"w1": 20.0, "w2": 20.15, "w": 5.0},
            MOISTURE_CTX,
        )
        assert display == "3.19"
        assert numeric == 3.19


class TestSulphurDioxide:
    def test_ppm(self):
        display, numeric = get_test("sulphur_dioxide").calculate(
            {"ug_so4": 25.0, "sample_wt": 5.0},
            {},
        )
        assert display == "50.0"
        assert numeric == 50.0

    def test_zero_weight(self):
        with pytest.raises(ValueError, match="cannot be zero"):
            get_test("sulphur_dioxide").calculate(
                {"ug_so4": 25.0, "sample_wt": 0},
                {},
            )


class TestWaterTds:
    def test_happy(self):
        # (12.5 - 10.0) * 1000 * 1000 / 100 = 25000
        display, numeric = get_test("tds").calculate(
            {"w": 100.0, "w1": 10.0, "w2": 12.5}, {}
        )
        assert display == "25000.0"
        assert numeric == 25000.0


class TestWaterChlorides:
    def test_happy(self):
        # (10 - 0) * 0.01 * 35.45 * 1000 / 50 = 70.9
        display, numeric = get_test("chlorides").calculate(
            {"v3": 50.0, "v1": 10.0, "v2": 0.0, "n": 0.01}, {}
        )
        assert numeric == 70.9


class TestWaterAlkalinity:
    def test_happy(self):
        # 5 * 0.02 * 50000 / 100 = 50
        display, numeric = get_test("total_alkalinity").calculate(
            {"v": 100.0, "a": 5.0, "n": 0.02}, {}
        )
        assert numeric == 50.0


class TestWaterHardness:
    def test_happy(self):
        # 10 * 1.0 * 1000 / 50 = 200
        display, numeric = get_test("total_hardness").calculate(
            {"volume": 50.0, "a": 10.0, "b": 1.0}, {}
        )
        assert numeric == 200.0


class TestWaterMagnesium:
    def test_from_context(self):
        # (200 - 80) * 0.243 = 29.16
        display, numeric = get_test("magnesium").calculate(
            {},
            {"total_hardness": 200.0, "calcium_caco3": 80.0},
        )
        assert numeric == 29.2

    def test_missing_deps(self):
        with pytest.raises(ValueError, match="total_hardness"):
            get_test("magnesium").calculate({}, {})


class TestWaterDirect:
    def test_ph(self):
        display, numeric = get_test("ph").calculate({"ph_value": 7.25}, {})
        assert display == "7.25"
        assert numeric == 7.25

    def test_ph_limit(self):
        display, numeric = get_test("ph").calculate({"ph_value": "< 7"}, {})
        assert display == "<7"
        assert numeric is None

    def test_odor(self):
        display, numeric = get_test("odor").calculate({"odor_obs": "None"}, {})
        assert display == "None"
        assert numeric is None


class TestWaterConductivity:
    def test_happy(self):
        display, numeric = get_test("conductivity").calculate(
            {"conductivity": 450.0}, {}
        )
        assert display == "450.0"
        assert numeric == 450.0

    def test_limit(self):
        display, numeric = get_test("conductivity").calculate(
            {"conductivity": ">= 10"}, {}
        )
        assert display == ">=10"
        assert numeric is None


class TestWaterTurbidity:
    def test_happy(self):
        display, numeric = get_test("turbidity").calculate({"turbidity": 1.2}, {})
        assert display == "1.2"
        assert numeric == 1.2

    def test_below_limit(self):
        display, numeric = get_test("turbidity").calculate({"turbidity": "<1"}, {})
        assert display == "<1"
        assert numeric is None

    def test_less_or_equal_with_space(self):
        display, numeric = get_test("turbidity").calculate({"turbidity": "<= 0.5"}, {})
        assert display == "<=0.5"
        assert numeric is None

    def test_invalid_limit(self):
        with pytest.raises(ValueError, match="limit such as <1"):
            get_test("turbidity").calculate({"turbidity": "<abc"}, {})
        with pytest.raises(ValueError, match="limit such as <1"):
            get_test("turbidity").calculate({"turbidity": "1<"}, {})

    def test_too_many_decimals_on_limit(self):
        labels = excess_decimal_inputs(
            get_test("turbidity"),
            {"turbidity": "<1.23456"},
        )
        assert labels == ["Turbidity"]


class TestWaterChloridesRejectLimit:
    def test_volume_must_stay_numeric(self):
        with pytest.raises(ValueError, match="could not convert string to float"):
            get_test("chlorides").calculate(
                {"v3": "<1", "v1": "1", "v2": "0", "n": "0.1"},
                {},
            )


class TestWaterCalciumCa:
    def test_happy(self):
        # 10 × 1.0 × 1000 / 50 = 200
        display, numeric = get_test("calcium_ca").calculate(
            {"volume": 50.0, "a": 10.0, "b": 1.0}, {}
        )
        assert display == "200.0"
        assert numeric == 200.0

    def test_zero_volume(self):
        with pytest.raises(ValueError, match="cannot be zero"):
            get_test("calcium_ca").calculate(
                {"volume": 0.0, "a": 10.0, "b": 1.0}, {}
            )


class TestWaterCalciumCaco3:
    def test_happy(self):
        # 10 × 2.0 × 1000 / 50 = 400
        display, numeric = get_test("calcium_caco3").calculate(
            {"volume": 50.0, "a": 10.0, "c": 2.0}, {}
        )
        assert display == "400.0"
        assert numeric == 400.0


class TestBasicNutritionMoisture:
    def test_happy(self):
        display, numeric = get_test("moisture").calculate(
            {"w1": 10.5, "w2": 10.2, "w": 5.0}, {}
        )
        assert display == "6.0"
        assert numeric == 6.0


class TestBasicNutritionProtein:
    def test_happy_naoh(self):
        # Nitrogen = 0.014 × 1.0 × (10 - 5) × 100 / 5 = 1.4 ; Protein = 1.4 × 6.25 = 8.75
        display, numeric = get_test("protein").calculate(
            {
                "titrant": "NaOH",
                "w": 5.0,
                "n_naoh": 1.0,
                "br_blank": 10.0,
                "br_sample": 5.0,
                "n_factor": 6.25,
            },
            {},
        )
        assert display == "8.75"
        assert numeric == 8.75

    def test_happy_hcl(self):
        display, numeric = get_test("protein").calculate(
            {
                "titrant": "HCl",
                "w": 5.0,
                "n_hcl": 0.5,
                "br_blank": 10.0,
                "br_sample": 5.0,
                "n_factor": 6.25,
            },
            {},
        )
        assert display == "4.38"
        assert numeric == 4.38

    def test_legacy_defaults_to_naoh(self):
        display, numeric = get_test("protein").calculate(
            {
                "w": 5.0,
                "n_naoh": 1.0,
                "br_blank": 10.0,
                "br_sample": 5.0,
                "n_factor": 6.25,
            },
            {},
        )
        assert numeric == 8.75

    def test_manual_is_blank_minus_sample(self):
        display, numeric = get_test("protein").calculate(
            {
                "titrant": "NaOH",
                "protein_method": "Manual",
                "w": 5.0,
                "n_naoh": 1.0,
                "br_blank": 10.0,
                "br_sample": 5.0,
                "n_factor": 6.25,
            },
            {},
        )
        assert display == "8.75"
        assert numeric == 8.75

    def test_machine_is_sample_minus_blank(self):
        # Difference flips: (5 − 10) instead of (10 − 5), so protein is −8.75
        display, numeric = get_test("protein").calculate(
            {
                "titrant": "NaOH",
                "protein_method": "Machine",
                "w": 5.0,
                "n_naoh": 1.0,
                "br_blank": 10.0,
                "br_sample": 5.0,
                "n_factor": 6.25,
            },
            {},
        )
        assert display == "-8.75"
        assert numeric == -8.75

    def test_formula_text_follows_method(self):
        from services.protocols.test_catalog import food_formula_display

        manual = food_formula_display(
            "protein", {"titrant": "NaOH", "protein_method": "Manual"}
        )
        machine = food_formula_display(
            "protein", {"titrant": "NaOH", "protein_method": "Machine"}
        )
        missing = food_formula_display("protein", {"titrant": "NaOH"})
        assert "B.R. Blank − B.R. Sample" in manual
        assert "B.R. Sample − B.R. Blank" in machine
        assert "B.R. Blank − B.R. Sample" in missing


class TestBasicNutritionCarbohydrate:
    def test_from_context(self):
        display, numeric = get_test("carbohydrate").calculate(
            {},
            {
                "moisture": 6.0,
                "protein": 10.0,
                "total_fat": 5.0,
                "total_ash_wet": 2.0,
            },
        )
        assert numeric == 77.0


class TestBasicNutritionCalories:
    def test_from_context(self):
        display, numeric = get_test("calories").calculate(
            {},
            {"protein": 10.0, "carbohydrate": 74.0, "total_fat": 5.0},
        )
        assert numeric == 381.0


class TestBasicNutritionFat:
    def test_happy(self):
        display, numeric = get_test("total_fat").calculate(
            {"w": 10.0, "w1": 20.0, "w2": 21.5}, {}
        )
        assert numeric == 15.0


class TestBasicNutritionTotalAsh:
    def test_happy(self):
        # (20.15 - 20.0) × 100 / 5 = 3.0
        display, numeric = get_test("total_ash_wet").calculate(
            {"w1": 20.0, "w2": 20.15, "w": 5.0}, {}
        )
        assert display == "3.0"
        assert numeric == 3.0

    def test_zero_weight(self):
        with pytest.raises(ValueError, match="cannot be zero"):
            get_test("total_ash_wet").calculate(
                {"w1": 20.0, "w2": 20.15, "w": 0.0}, {}
            )


class TestBasicNutritionAshInsoluble:
    def test_dry_basis(self):
        display, numeric = get_test("acid_insoluble_ash").calculate(
            {"w1": 20.0, "w2": 20.05, "w": 5.0},
            BN_MOISTURE_CTX,
        )
        assert display == "1.06"
        assert numeric == 1.06

    def test_missing_moisture(self):
        with pytest.raises(ValueError, match="Moisture"):
            get_test("acid_insoluble_ash").calculate(
                {"w1": 20.0, "w2": 20.05, "w": 5.0},
                {},
            )


class TestBasicNutritionCrudeFibre:
    def test_happy(self):
        display, numeric = get_test("crude_fibre").calculate(
            {"w": 10.0, "w1": 20.0, "w2": 21.5}, {}
        )
        assert display == "15.0"
        assert numeric == 15.0


class TestBasicNutritionAddedSugar:
    def test_sucrose_from_total_and_reducing(self):
        # reducing dry = 0.5×250×10/(5×50)=5, then 5×100/94≈5.32
        # sucrose = (106.38 − 5.32) × 0.95 = 96.01
        display, numeric = get_test("added_sugar").calculate(
            {"sugar_conc": 0.5, "sample_wt": 5.0, "br": 50.0},
            {**BN_MOISTURE_CTX, "total_sugar": 106.38},
        )
        assert display == "96.01"
        assert numeric == 96.01

    def test_total_sugar_override(self):
        display, numeric = get_test("added_sugar").calculate(
            {
                "sugar_conc": 0.5,
                "sample_wt": 5.0,
                "br": 50.0,
                "total_sugar_dry": 80,
            },
            BN_MOISTURE_CTX,
        )
        # reducing dry 5.32; (80 − 5.32) × 0.95 = 70.95
        assert display == "70.95"
        assert numeric == 70.95

    def test_missing_total_sugar(self):
        with pytest.raises(ValueError, match="Total Sugar"):
            get_test("added_sugar").calculate(
                {"sugar_conc": 0.5, "sample_wt": 5.0, "br": 50.0},
                BN_MOISTURE_CTX,
            )

    def test_missing_shared_readings(self):
        with pytest.raises(ValueError, match="sample weight and concentration"):
            get_test("added_sugar").calculate(
                {"br": 50.0},
                {**BN_MOISTURE_CTX, "total_sugar": 106.38},
            )

    def test_zero_br(self):
        with pytest.raises(ValueError, match="non-zero"):
            get_test("added_sugar").calculate(
                {"sugar_conc": 0.5, "sample_wt": 5.0, "br": 0},
                {**BN_MOISTURE_CTX, "total_sugar": 106.38},
            )


class TestBasicNutritionTotalSugar:
    def test_dry_basis(self):
        # wet = 0.5×250×100/(5×25)=100; dry=100×100/94≈106.38
        display, numeric = get_test("total_sugar").calculate(
            {"sugar_conc": 0.5, "sample_wt": 5.0, "br": 25.0},
            BN_MOISTURE_CTX,
        )
        assert display == "106.38"
        assert numeric == 106.38


class TestCatalogMeta:
    def test_catalog_test_count(self):
        assert len(TEST_CATALOG) == 38

    def test_food_tests_count(self):
        food_keys = {t.key for t in _catalog_tests_for_category(CATEGORY_FOOD)}
        assert len(FOOD_TEST_KEYS) == 19
        assert set(FOOD_TEST_KEYS).issubset(food_keys)

    def test_unified_food_catalog(self):
        assert "moisture" in FOOD_TEST_KEYS
        assert "protein" in FOOD_TEST_KEYS
        assert "total_ash_wet" in FOOD_TEST_KEYS
        assert not any(k.startswith("bn_") for k in FOOD_TEST_KEYS)

    def test_water_tests_count(self):
        from services.protocols.test_catalog import WATER_MICRO_TEST_KEYS

        water = _catalog_tests_for_category(CATEGORY_WATER)
        assert len(water) == 13
        assert {t.key for t in water} == set(WATER_TEST_KEYS) | set(
            WATER_MICRO_TEST_KEYS
        )

    def test_default_water_bundle(self):
        from services.protocols.test_catalog import WATER_MICRO_TEST_KEYS

        assert default_test_keys_for_category(CATEGORY_WATER) == (
            WATER_TEST_KEYS + WATER_MICRO_TEST_KEYS
        )
        assert default_test_keys_for_category(CATEGORY_FOOD) == []

    def test_micro_tests_count(self):
        from services.protocols.test_catalog import CATEGORY_MICRO, MICRO_TEST_KEYS

        micro = _catalog_tests_for_category(CATEGORY_MICRO)
        assert len(micro) == 6
        assert {t.key for t in micro} == set(MICRO_TEST_KEYS)
        assert default_test_keys_for_category(CATEGORY_MICRO) == MICRO_TEST_KEYS

    def test_cattle_feed_empty(self):
        from services.protocols.test_catalog import (
            CATEGORY_CATTLE_FEED_FERTILIZER,
            list_tests_for_select,
        )

        assert _catalog_tests_for_category(CATEGORY_CATTLE_FEED_FERTILIZER) == []
        assert list_tests_for_select(CATEGORY_CATTLE_FEED_FERTILIZER) == []

    def test_list_tests_for_select_food_filtered(self):
        from services.protocols.test_catalog import CATEGORY_FOOD, list_tests_for_select

        options = list_tests_for_select(CATEGORY_FOOD)
        from services.protocols.test_catalog import tests_for_category

        assert len(options) == len(tests_for_category(CATEGORY_FOOD))
        labels = [lbl for _, lbl in options]
        assert not any("[Jaggery]" in lbl for lbl in labels)
        assert not any("[Basic Nutrition]" in lbl for lbl in labels)
        assert not any("[Custom]" in lbl for lbl in labels)
        assert any("Protein" in lbl and "IS 7219" in lbl for lbl in labels)

    def test_filter_keys_for_category(self):
        from services.protocols.test_catalog import (
            CATEGORY_FOOD,
            CATEGORY_WATER,
            filter_keys_for_category,
        )

        assert filter_keys_for_category(["moisture", "total_ash"], CATEGORY_FOOD) == [
            "moisture",
            "total_ash",
        ]
        assert filter_keys_for_category(["moisture"], CATEGORY_WATER) == []
        assert filter_keys_for_category(["ph", "tds"], CATEGORY_WATER) == ["ph", "tds"]
        assert filter_keys_for_category(["ph", "moisture"], CATEGORY_FOOD) == ["moisture"]

    def test_get_unknown_raises(self):
        with pytest.raises(KeyError):
            get_test("not_a_real_test")

    def test_invalid_numeric_raises(self):
        with pytest.raises((ValueError, TypeError)):
            get_test("moisture").calculate(
                {"w1": "abc", "w2": 10.2, "w": 5.0},
                {},
            )
