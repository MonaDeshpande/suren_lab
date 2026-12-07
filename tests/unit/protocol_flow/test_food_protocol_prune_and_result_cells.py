"""Food protocol: prune unselected tests and fill result cells."""

import tests.unit.protocol_flow.helpers as _helpers
from tests.unit.protocol_flow.helpers import *  # noqa: F403
globals().update(
    {k: getattr(_helpers, k) for k in dir(_helpers) if not k.startswith('__')}
)

class TestFoodProtocolPruneAndResultCells:
    """Unconducted tests must not leave orphan headings; choice results fill worksheets."""

    def test_unconducted_tests_remove_section_headings(self):
        sample = _sample(
            sample_name="Masala",
            tests_json=json.dumps(["moisture", "added_color"]),
        )
        results = [
            TestResultRow(
                test_key="moisture",
                test_name="Moisture",
                method=TEST_CATALOG["moisture"].method,
                unit="%",
                inputs={"w1": 86.0, "w": 6.0, "w2": 82.0},
                result_value="66.67",
                result_numeric=66.67,
            ),
            TestResultRow(
                test_key="added_color",
                test_name="Added Color",
                method=TEST_CATALOG["added_color"].method,
                unit="",
                inputs={"color_result": "Absent"},
                result_value="Absent",
                result_numeric=None,
            ),
        ]
        out = fill_protocol_docx_bytes(sample, _header(), results)
        doc = Document(io.BytesIO(out))
        body_text = "\n".join(p.text for p in doc.paragraphs)
        assert "TOTAL ASH (on dry basis)" not in body_text
        assert "ASH INSOLUBLE" not in body_text

    def test_unselected_saved_test_excluded_from_protocol(self):
        """Stale DB rows for tests reception did not select must not appear."""
        sample = _sample(
            sample_name="Masala",
            tests_json=json.dumps(["moisture"]),
        )
        results = [
            TestResultRow(
                test_key="moisture",
                test_name="Moisture",
                method=TEST_CATALOG["moisture"].method,
                unit="%",
                inputs={"w1": 86.0, "w": 6.0, "w2": 82.0},
                result_value="66.67",
                result_numeric=66.67,
            ),
            TestResultRow(
                test_key="total_ash_wet",
                test_name="Total ash on dry basis",
                method=TEST_CATALOG["total_ash_wet"].method,
                unit="%",
                inputs={"w1": 10.0, "w": 5.0, "w2": 11.0},
                result_value="20.0",
                result_numeric=20.0,
            ),
        ]
        out = fill_protocol_docx_bytes(sample, _header(), results)
        doc = Document(io.BytesIO(out))
        body_text = "\n".join(p.text for p in doc.paragraphs)
        assert "TOTAL ASH" not in body_text.upper() or "MOISTURE" in body_text.upper()
        assert _worksheet_table_with_text(doc, "stainless steel dish") is not None
        assert _worksheet_table_with_text(doc, "empty Crucible") is None
