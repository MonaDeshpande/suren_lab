"""Tests for TestNutritionProtocolGeneration (part 1)."""

import tests.unit.protocol_flow.helpers as _helpers
from tests.unit.protocol_flow.helpers import *  # noqa: F403
globals().update(
    {k: getattr(_helpers, k) for k in dir(_helpers) if not k.startswith('__')}
)

class TestNutritionProtocolGeneration:
    """TC-ANL-022 — Basic Nutrition template + fixed methods."""

    def test_page1_method_not_overwritten(self):
        sample = _sample(tests_json=json.dumps(["moisture"]))
        results = [
            TestResultRow(
                test_key="moisture",
                test_name="Moisture",
                method="OVERRIDE",
                unit="%",
                inputs={},
                result_value="5.0",
                result_numeric=5.0,
            )
        ]
        out = fill_protocol_docx_bytes(sample, _header(), results)
        doc = Document(io.BytesIO(out))
        method_after = _summary_method_by_name(doc, "Moisture", table_idx=1)
        assert method_after == "OVERRIDE"
        assert _summary_result_by_name(doc, "Moisture", table_idx=1) == "5.0"
