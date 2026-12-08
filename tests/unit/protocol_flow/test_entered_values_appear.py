"""Every saved worksheet input value must appear in the protocol docx."""

import tests.unit.protocol_flow.helpers as _helpers
from tests.unit.protocol_flow.helpers import *  # noqa: F403

globals().update(
    {k: getattr(_helpers, k) for k in dir(_helpers) if not k.startswith("__")}
)


class TestEnteredValuesAppear:
    def test_moisture_all_catalog_inputs_visible(self):
        sample = _sample(tests_json=json.dumps(["moisture"]))
        sentinels = {
            "empty_dish": "50.111",
            "w1": "55.222",
            "w": "5.333",
            "after_dry": "54.444",
            "w2": "54.555",
        }
        results = [
            TestResultRow(
                test_key="moisture",
                test_name="Moisture",
                method=TEST_CATALOG["moisture"].method,
                unit="%",
                inputs={**sentinels},
                result_value="10.0",
                result_numeric=10.0,
            )
        ]
        out = fill_protocol_docx_bytes(sample, _header(), results)
        doc = Document(io.BytesIO(out))
        table = _worksheet_table_with_text(doc, "stainless steel dish")
        assert table is not None
        body = "\n".join(_cell_text(cell) for row in table.rows for cell in row.cells)
        for token in sentinels.values():
            assert token in body

    def test_dry_basis_moisture_pct_visible_on_ash_worksheet(self):
        sample = _sample(tests_json=json.dumps(["moisture", "total_ash_wet"]))
        results = [
            TestResultRow(
                test_key="moisture",
                test_name="Moisture",
                method=TEST_CATALOG["moisture"].method,
                unit="%",
                inputs={"w1": 55.0, "w": 5.0, "w2": 54.5},
                result_value="10.0",
                result_numeric=10.0,
            ),
            TestResultRow(
                test_key="total_ash_wet",
                test_name="Total ash on dry basis",
                method=TEST_CATALOG["total_ash_wet"].method,
                unit="%",
                inputs={
                    "w1": 10.0,
                    "w": 5.0,
                    "w2": 11.0,
                    "moisture_pct": "12.34",
                },
                result_value="20.0",
                result_numeric=20.0,
            ),
        ]
        out = fill_protocol_docx_bytes(sample, _header(), results)
        doc = Document(io.BytesIO(out))
        ash = _worksheet_table_with_text(doc, "empty Crucible")
        assert ash is not None
        body = "\n".join(_cell_text(cell) for row in ash.rows for cell in row.cells)
        assert "12.34" in body

    def test_sulphated_ash_readings_stay_on_sulphated_worksheet(self):
        """Do not write sulphated ash onto the Total Ash crucible table."""
        sample = _sample(tests_json=json.dumps(["moisture", "sulphated_ash"]))
        results = [
            TestResultRow(
                test_key="moisture",
                test_name="Moisture",
                method=TEST_CATALOG["moisture"].method,
                unit="%",
                inputs={"empty_dish": 68.7246, "w1": 73.7923, "w": 5.0671, "w2": 73.6292},
                result_value="3.22",
                result_numeric=3.22,
            ),
            TestResultRow(
                test_key="sulphated_ash",
                test_name="Sulphated ash on dry basis",
                method=TEST_CATALOG["sulphated_ash"].method,
                unit="%",
                inputs={"w1": 43.0958, "w": 5.0854, "w2": 45.114},
                result_value="41.01",
                result_numeric=41.01,
            ),
        ]
        out = fill_protocol_docx_bytes(sample, _header(), results)
        doc = Document(io.BytesIO(out))
        table = _worksheet_table_with_text(doc, "Sulphated Ash")
        assert table is not None
        body = "\n".join(_cell_text(cell) for row in table.rows for cell in row.cells)
        assert "43.0958" in body
        assert "5.0854" in body
        assert "45.114" in body
        assert "41.01" in body
