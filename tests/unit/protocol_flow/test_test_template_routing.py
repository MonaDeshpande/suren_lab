"""Tests for TestTemplateRouting (part 1)."""

import tests.unit.protocol_flow.helpers as _helpers
from tests.unit.protocol_flow.helpers import *  # noqa: F403

globals().update(
    {k: getattr(_helpers, k) for k in dir(_helpers) if not k.startswith("__")}
)


class TestTemplateRouting:
    """TC-ANL-021 / 022 — correct reference template per category."""

    def test_water_uses_water_protocol_template(self):
        sample = _sample(category=CATEGORY_WATER, tests_json=json.dumps(["ph"]))
        assert _template_path(sample) == WATER_TEMPLATE_PATH
        assert WATER_TEMPLATE_PATH.exists()

    def test_food_uses_unified_protocol_template(self):
        sample = _sample(
            tests_json=json.dumps(["moisture", "protein"]),
            package_type="fssai",
            parameters="FSSAI",
        )
        assert _template_path(sample) == NUTRITION_TEMPLATE_PATH
        assert NUTRITION_TEMPLATE_PATH.exists()

    def test_food_template_independent_of_parameters_label(self):
        sample = _sample(
            tests_json=json.dumps(["moisture"]),
            package_type="basic_nutrition",
            parameters="Basic Nutrition",
        )
        assert _template_path(sample) == NUTRITION_TEMPLATE_PATH

    def test_water_auto_assigns_thirteen_tests_at_reception(self):
        """TC-ANL-020 — water bundle: 11 chemical + 2 micro."""
        expected = WATER_TEST_KEYS + WATER_MICRO_TEST_KEYS
        assert default_test_keys_for_category(CATEGORY_WATER) == expected
        assert len(WATER_TEST_KEYS) == 11
        assert len(WATER_MICRO_TEST_KEYS) == 2
