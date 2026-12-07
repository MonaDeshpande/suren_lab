"""Food uses selected∩conducted; water keeps all saved results for protocol fill."""

import io
import json

import tests.unit.protocol_flow.helpers as _helpers
from tests.unit.protocol_flow.helpers import *  # noqa: F403

globals().update(
    {k: getattr(_helpers, k) for k in dir(_helpers) if not k.startswith("__")}
)


class TestFoodOnlyProtocolFilter:
    def test_water_keeps_saved_test_outside_narrow_tests_json(self):
        """Water must not use food-style selected∩conducted filtering."""
        from services.protocol_docx import _filter_results_for_protocol

        sample = _sample(
            category=CATEGORY_WATER,
            tests_json=json.dumps(["chlorides"]),
        )
        results = [
            TestResultRow(
                test_key="chlorides",
                test_name="Chlorides",
                method="",
                unit="mg/L",
                inputs={"v3": 50.0},
                result_value="1.0",
                result_numeric=1.0,
            ),
            TestResultRow(
                test_key="ph",
                test_name="pH",
                method="",
                unit="",
                inputs={"ph_value": 7.0},
                result_value="7.0",
                result_numeric=7.0,
            ),
        ]
        filtered, included = _filter_results_for_protocol(sample, results)
        assert {r.test_key for r in filtered} == {"chlorides", "ph"}
        assert included == {"chlorides", "ph"}

    def test_food_drops_unselected_saved_test(self):
        from services.protocol_docx import _filter_results_for_protocol

        sample = _sample(tests_json=json.dumps(["moisture"]))
        results = [
            TestResultRow(
                test_key="moisture",
                test_name="Moisture",
                method="",
                unit="%",
                inputs={"w1": 1.0, "w": 1.0, "w2": 1.0},
                result_value="0",
                result_numeric=0.0,
            ),
            TestResultRow(
                test_key="total_ash_wet",
                test_name="Ash",
                method="",
                unit="%",
                inputs={"w1": 1.0, "w": 1.0, "w2": 1.0},
                result_value="0",
                result_numeric=0.0,
            ),
        ]
        filtered, included = _filter_results_for_protocol(sample, results)
        assert {r.test_key for r in filtered} == {"moisture"}
        assert included == {"moisture"}
