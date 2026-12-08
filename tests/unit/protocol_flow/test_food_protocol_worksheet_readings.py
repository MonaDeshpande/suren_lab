"""Food (FSSAI panel) protocol worksheet readings."""

import pytest

import tests.unit.protocol_flow.helpers as _helpers
from tests.unit.protocol_flow.helpers import *  # noqa: F403
globals().update(
    {k: getattr(_helpers, k) for k in dir(_helpers) if not k.startswith('__')}
)


@pytest.fixture(autouse=True)
def _ignore_ambient_formula_layouts(monkeypatch):
    """Template sugar table, not Word blocks uploaded for this database."""
    monkeypatch.setattr(
        "services.formula_layouts.layouts_for_results",
        lambda by_key: {},
    )


class TestFoodProtocolWorksheetReadings:
    """Saved Moisture inputs and answer must appear in the observation table."""

    def test_moisture_readings_and_answer_filled(self):
        sample = _sample(tests_json=json.dumps(["moisture"]))
        results = [
            TestResultRow(
                test_key="moisture",
                test_name="Moisture",
                method=TEST_CATALOG["moisture"].method,
                unit="%",
                inputs={
                    "empty_dish": 50.0,
                    "w1": 55.0,
                    "w": 5.0,
                    "after_dry": 54.5,
                    "w2": 54.5,
                },
                result_value="10.0",
                result_numeric=10.0,
            )
        ]
        out = fill_protocol_docx_bytes(sample, _header(), results)
        doc = Document(io.BytesIO(out))
        t5 = _worksheet_table_with_text(doc, "stainless steel dish")
        assert t5 is not None
        assert "50" in _cell_text(t5.rows[1].cells[1])
        assert "55" in _cell_text(t5.rows[2].cells[1])
        assert "5" in _cell_text(t5.rows[3].cells[1])
        assert "54.5" in _cell_text(t5.rows[4].cells[1])
        assert "54.5" in _cell_text(t5.rows[5].cells[1])
        # Formula answer in Readings/% column
        assert "10" in _cell_text(t5.rows[7].cells[1])

    def test_moisture_symbolic_in_description_calculation_in_readings(self):
        sample = _sample(tests_json=json.dumps(["moisture"]))
        results = [
            TestResultRow(
                test_key="moisture",
                test_name="Moisture",
                method=TEST_CATALOG["moisture"].method,
                unit="%",
                inputs={"w1": 55.0, "w": 5.0, "w2": 54.5},
                result_value="10.0",
                result_numeric=10.0,
            )
        ]
        out = fill_protocol_docx_bytes(sample, _header(), results)
        doc = Document(io.BytesIO(out))
        table = _worksheet_table_with_text(doc, "stainless steel dish")
        assert table is not None
        formula_row = table.rows[7]
        desc = _cell_text(formula_row.cells[0])
        readings = _cell_text(formula_row.cells[1])
        assert "55" not in desc
        assert "54.5" not in desc
        assert "Moisture" in desc or "W1" in desc
        assert "=" in readings
        assert "10" in readings
        assert "%" in readings

    def test_total_ash_dual_worked_lines(self):
        sample = _sample(tests_json=json.dumps(["moisture", "total_ash"]))
        results = [
            TestResultRow(
                test_key="moisture",
                test_name="Moisture",
                method=TEST_CATALOG["moisture"].method,
                unit="%",
                inputs={"w1": 55.0, "w": 5.0, "w2": 54.8235},
                result_value="3.53",
                result_numeric=3.53,
            ),
            TestResultRow(
                test_key="total_ash",
                test_name=TEST_CATALOG["total_ash"].name,
                method=TEST_CATALOG["total_ash"].method,
                unit="%",
                inputs={
                    "w1": 45.0,
                    "before_ign": 50.0,
                    "w": 5.0,
                    "after_ign": 45.05895,
                    "w2": 45.05895,
                },
                result_value="1.22",
                result_numeric=1.22,
            ),
        ]
        out = fill_protocol_docx_bytes(sample, _header(), results)
        doc = Document(io.BytesIO(out))
        table = _worksheet_table_with_text(doc, "Ash w/w")
        assert table is not None
        wet_row = table.rows[6]
        dry_row = table.rows[7]
        wet_read = _cell_text(wet_row.cells[1])
        dry_read = _cell_text(dry_row.cells[1])
        assert "=" in wet_read
        assert "45" in wet_read
        assert "%" in wet_read
        assert "% %" not in wet_read
        assert "=" in dry_read
        assert "1.22" in dry_read
        assert "3.53" in dry_read

    def test_worksheet_cell_padding_applied(self):
        sample = _sample(tests_json=json.dumps(["moisture"]))
        results = [
            TestResultRow(
                test_key="moisture",
                test_name="Moisture",
                method=TEST_CATALOG["moisture"].method,
                unit="%",
                inputs={"w1": 55.0, "w": 5.0, "w2": 54.5},
                result_value="10.0",
                result_numeric=10.0,
            )
        ]
        out = fill_protocol_docx_bytes(sample, _header(), results)
        doc = Document(io.BytesIO(out))
        table = _worksheet_table_with_text(doc, "stainless steel dish")
        assert table is not None
        for row in table.rows:
            for cell in row.cells:
                assert _cell_has_tc_mar(cell)

    def test_extraneous_dual_formula_rows_split_columns(self):
        sample = _sample(tests_json=json.dumps(["extraneous_matter"]))
        results = [
            TestResultRow(
                test_key="extraneous_matter",
                test_name=TEST_CATALOG["extraneous_matter"].name,
                method=TEST_CATALOG["extraneous_matter"].method,
                unit="%",
                inputs={
                    "w": 2.0045,
                    "w2_filter": 1.0261,
                    "w1_matter": 2.01,
                    "moisture_pct": 3.22,
                },
                result_value="50.72",
                result_numeric=50.72,
            )
        ]
        out = fill_protocol_docx_bytes(sample, _header(), results)
        doc = Document(io.BytesIO(out))
        table = _worksheet_table_with_text(doc, "Filter Paper")
        assert table is not None
        wet_row = table.rows[4]
        dry_row = table.rows[5]
        wet_desc = _cell_text(wet_row.cells[0])
        wet_read = _cell_text(wet_row.cells[1])
        dry_desc = _cell_text(dry_row.cells[0])
        dry_read = _cell_text(dry_row.cells[1])
        assert "2.01" not in wet_desc
        assert "Extraneous matter" in wet_desc
        assert "2.01" in wet_read
        assert "49.08" in wet_read
        assert "dry basis" in dry_desc.lower()
        assert "50.72" in dry_read

    def test_page1_reducing_sugar_not_stolen_by_nutrition_name(self):
        """Fuzzy catalog match must not map reducing sugar → total_sugar."""
        sample = _sample(
            tests_json=json.dumps(["invert_sugar", "reducing_sugar", "sucrose"])
        )
        results = [
            TestResultRow(
                test_key="invert_sugar",
                test_name=TEST_CATALOG["invert_sugar"].name,
                method=TEST_CATALOG["invert_sugar"].method,
                unit="%",
                inputs={
                    "sample_wt": 1.0201,
                    "fehling_invert": 10,
                    "br_invert": 22.5,
                    "sugar_conc": 0.227,
                    "moisture_pct": 3.21,
                },
                result_value="91.96",
                result_numeric=91.96,
            ),
            TestResultRow(
                test_key="reducing_sugar",
                test_name=TEST_CATALOG["reducing_sugar"].name,
                method=TEST_CATALOG["reducing_sugar"].method,
                unit="%",
                inputs={
                    "sample_wt": 1.5148,
                    "fehling_reducing": 10,
                    "br_reducing": 23.5,
                    "sugar_conc": 0.21775,
                    "moisture_pct": 3.21,
                },
                result_value="14.84",
                result_numeric=14.84,
            ),
            TestResultRow(
                test_key="sucrose",
                test_name=TEST_CATALOG["sucrose"].name,
                method=TEST_CATALOG["sucrose"].method,
                unit="%",
                inputs={},
                result_value="73.26",
                result_numeric=73.26,
            ),
        ]
        out = fill_protocol_docx_bytes(
            sample, _header(), results, generated_by="S. Ambilwade"
        )
        doc = Document(io.BytesIO(out))
        assert _summary_result_by_name(doc, "Invert Sugar") == "91.96"
        assert _summary_result_by_name(doc, "Reduced sugar") == "14.84"
        assert _summary_result_by_name(doc, "Sucrose") == "73.26"
        assert _worksheet_table_with_text(doc, "Fehling solution") is None
        full_text = _full_document_text(doc)
        assert "fehling" not in full_text.lower()
        assert "Analysed By" in full_text or "Analyzed By" in full_text
        assert "Technical Manager" in full_text

    def test_appearance_text_is_in_method_column(self):
        sample = _sample(tests_json=json.dumps(["appearance", "moisture"]))
        results = [
            TestResultRow(
                test_key="appearance",
                test_name="Appearance",
                method="",
                unit="",
                inputs={},
                result_value="Brown coloured gud khada",
                result_numeric=None,
            ),
            TestResultRow(
                test_key="moisture",
                test_name="Moisture",
                method=TEST_CATALOG["moisture"].method,
                unit="%",
                inputs={"empty_dish": 68.7246, "w1": 73.7923, "w": 5.0671, "w2": 73.6292},
                result_value="3.22",
                result_numeric=3.22,
            ),
        ]
        out = fill_protocol_docx_bytes(sample, _header(), results)
        doc = Document(io.BytesIO(out))
        assert _summary_method_by_name(doc, "Appearance") == "Brown coloured gud khada"
        assert _summary_result_by_name(doc, "Appearance") == ""

    def test_worksheet_reading_values_are_right_aligned(self):
        from docx.enum.text import WD_ALIGN_PARAGRAPH

        sample = _sample(tests_json=json.dumps(["moisture"]))
        results = [
            TestResultRow(
                test_key="moisture",
                test_name="Moisture",
                method=TEST_CATALOG["moisture"].method,
                unit="%",
                inputs={
                    "empty_dish": 68.7246,
                    "w1": 73.7923,
                    "w": 5.0671,
                    "w2": 73.6292,
                    "recalc": {"w1": 73.8},
                },
                result_value="3.22",
                result_numeric=3.22,
            )
        ]
        out = fill_protocol_docx_bytes(sample, _header(), results)
        doc = Document(io.BytesIO(out))
        table = _worksheet_table_with_text(doc, "stainless steel dish")
        assert table is not None
        primary = table.rows[1].cells[1]
        assert "68.7246" in _cell_text(primary)
        assert primary.paragraphs[0].alignment == WD_ALIGN_PARAGRAPH.RIGHT
        formula = table.rows[7].cells[1]
        assert formula.paragraphs[0].alignment == WD_ALIGN_PARAGRAPH.RIGHT
        recalc = table.rows[2].cells[2]
        assert "73.8" in _cell_text(recalc)
        assert recalc.paragraphs[0].alignment == WD_ALIGN_PARAGRAPH.RIGHT

    def test_skipped_test_and_unused_nutrition_sections_omitted(self):
        sample = _sample(
            tests_json=json.dumps(
                ["moisture", "invert_sugar", "reducing_sugar", "sucrose", "sulphated_ash"]
            )
        )
        results = [
            TestResultRow(
                test_key="moisture",
                test_name="Moisture",
                method=TEST_CATALOG["moisture"].method,
                unit="%",
                inputs={"skipped": True, "w1": 55.0, "w": 5.0, "w2": 54.5},
                result_value="9.99",
                result_numeric=9.99,
            ),
            TestResultRow(
                test_key="invert_sugar",
                test_name=TEST_CATALOG["invert_sugar"].name,
                method=TEST_CATALOG["invert_sugar"].method,
                unit="%",
                inputs={
                    "sample_wt": 1.0201,
                    "fehling_invert": 10,
                    "br_invert": 22.5,
                    "sugar_conc": 0.227,
                    "moisture_pct": 3.21,
                },
                result_value="91.96",
                result_numeric=91.96,
            ),
            TestResultRow(
                test_key="reducing_sugar",
                test_name=TEST_CATALOG["reducing_sugar"].name,
                method=TEST_CATALOG["reducing_sugar"].method,
                unit="%",
                inputs={
                    "sample_wt": 1.5148,
                    "fehling_reducing": 10,
                    "br_reducing": 23.5,
                    "sugar_conc": 0.21775,
                    "moisture_pct": 3.21,
                },
                result_value="14.84",
                result_numeric=14.84,
            ),
            TestResultRow(
                test_key="sucrose",
                test_name=TEST_CATALOG["sucrose"].name,
                method=TEST_CATALOG["sucrose"].method,
                unit="%",
                inputs={},
                result_value="73.26",
                result_numeric=73.26,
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
        full = _full_document_text(doc).lower()
        assert _summary_result_by_name(doc, "Moisture") == ""
        assert "9.99" not in full
        assert _worksheet_table_with_text(doc, "stainless steel dish") is None
        assert "carbohydrate" not in full
        assert "energy =" not in full
        assert _worksheet_table_with_text(doc, "Fehling solution") is None
        assert "fehling" not in full

    def test_sucrose_request_summary_lists_sucrose_only(self):
        """Working sugars stay on the protocol; the result table shows sucrose."""
        sample = _sample(tests_json=json.dumps(["sucrose"]))
        results = [
            TestResultRow(
                test_key="moisture",
                test_name="Moisture",
                method=TEST_CATALOG["moisture"].method,
                unit="%",
                inputs={"empty_dish": 50.0, "w1": 55.0, "w": 5.0, "w2": 54.5},
                result_value="10.0",
                result_numeric=10.0,
            ),
            TestResultRow(
                test_key="invert_sugar",
                test_name=TEST_CATALOG["invert_sugar"].name,
                method=TEST_CATALOG["invert_sugar"].method,
                unit="%",
                inputs={"sample_wt": 1, "br_invert": 20, "sugar_conc": 0.2},
                result_value="91.96",
                result_numeric=91.96,
            ),
            TestResultRow(
                test_key="reducing_sugar",
                test_name=TEST_CATALOG["reducing_sugar"].name,
                method=TEST_CATALOG["reducing_sugar"].method,
                unit="%",
                inputs={"sample_wt": 1, "br_reducing": 20, "sugar_conc": 0.2},
                result_value="14.84",
                result_numeric=14.84,
            ),
            TestResultRow(
                test_key="sucrose",
                test_name=TEST_CATALOG["sucrose"].name,
                method=TEST_CATALOG["sucrose"].method,
                unit="%",
                inputs={},
                result_value="73.26",
                result_numeric=73.26,
            ),
        ]
        out = fill_protocol_docx_bytes(sample, _header(), results)
        doc = Document(io.BytesIO(out))
        assert _summary_result_by_name(doc, "Sucrose") == "73.26"
        assert _summary_result_by_name(doc, "Invert Sugar") == ""
        assert _summary_result_by_name(doc, "Reduced sugar") == ""
        assert _summary_result_by_name(doc, "Moisture") == ""
        assert _worksheet_table_with_text(doc, "stainless steel dish") is not None
        assert _worksheet_table_with_text(doc, "Fehling solution") is None
        assert sample.selected_test_keys() == ["sucrose"]

    def test_unsaved_selected_tests_listed(self):
        sample = _sample(tests_json=json.dumps(["moisture", "total_ash"]))
        results = [
            TestResultRow(
                test_key="moisture",
                test_name="Moisture",
                method=TEST_CATALOG["moisture"].method,
                unit="%",
                inputs={"w1": 55.0, "w": 5.0, "w2": 54.5},
                result_value="10.0",
                result_numeric=10.0,
            )
        ]
        missing = unsaved_selected_test_names(sample, results)
        assert any("ash" in n.lower() for n in missing)
        assert not any("moisture" in n.lower() for n in missing)
