"""Food (FSSAI panel) protocol worksheet readings."""

import tests.unit.protocol_flow.helpers as _helpers
from tests.unit.protocol_flow.helpers import *  # noqa: F403
globals().update(
    {k: getattr(_helpers, k) for k in dir(_helpers) if not k.startswith('__')}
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
        sugar = _worksheet_table_with_text(doc, "Fehling solution")
        assert sugar is not None
        sugar_formula_row = sugar.rows[6]
        cell_text = _cell_text(sugar_formula_row.cells[0])
        assert "Total Invert sugar" in cell_text or "Concentration of sugar" in cell_text
        assert "Wt. of sample taken in g X B.R." in cell_text
        assert "91.96" in cell_text
        assert "14.84" in cell_text
        assert "73.26" in cell_text
        assert "× 250" in cell_text
        sugar_text = "\n".join(
            _cell_text(cell)
            for row in sugar.rows
            for cell in row.cells
        )
        assert "1.5148" in sugar_text
        full_text = _full_document_text(doc)
        assert "Analysed By" in full_text or "Analyzed By" in full_text
        assert "Technical Manager" in full_text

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
