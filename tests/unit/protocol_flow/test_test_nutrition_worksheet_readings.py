"""Tests for TestNutritionWorksheetReadings (part 1)."""

import tests.unit.protocol_flow.helpers as _helpers
from tests.unit.protocol_flow.helpers import *  # noqa: F403
globals().update(
    {k: getattr(_helpers, k) for k in dir(_helpers) if not k.startswith('__')}
)

class TestNutritionWorksheetReadings:
    """Basic Nutrition observation tables: readings + worked = answer, format-safe."""

    def _nutrition_moisture_results(self) -> list[TestResultRow]:
        return [
            TestResultRow(
                test_key="moisture",
                test_name="Moisture",
                method=TEST_CATALOG["moisture"].method,
                unit="%",
                inputs={
                    "empty_dish": 68.7246,
                    "w1": 73.7923,
                    "w": 5.0677,
                    "after_dry": 73.6292,
                    "w2": 73.6292,
                },
                result_value="3.21",
                result_numeric=3.21,
            )
        ]

    def test_nutrition_moisture_readings_and_worked_formula(self):
        sample = _sample(
            tests_json=json.dumps(["moisture"]),
            package_type="basic_nutrition",
        )
        out = fill_protocol_docx_bytes(
            sample, _header(), self._nutrition_moisture_results()
        )
        doc = Document(io.BytesIO(out))
        table = _worksheet_table_with_text(doc, "stainless steel dish")
        assert table is not None
        assert "68.7246" in _cell_text(table.rows[1].cells[1])
        assert "73.7923" in _cell_text(table.rows[2].cells[1])
        assert "5.0677" in _cell_text(table.rows[3].cells[1])
        assert "73.6292" in _cell_text(table.rows[5].cells[1])
        formula_row = table.rows[7]
        readings = _cell_text(formula_row.cells[1])
        assert "=" in readings
        assert "3.21" in readings
        desc = _cell_text(formula_row.cells[0])
        assert "73.7923" not in desc
        assert "Moisture" in desc or "W1" in desc

    def test_nutrition_moisture_preserves_template_formula_wording(self):
        sample = _sample(
            tests_json=json.dumps(["moisture"]),
            package_type="basic_nutrition",
        )
        out = fill_protocol_docx_bytes(
            sample, _header(), self._nutrition_moisture_results()
        )
        doc = Document(io.BytesIO(out))
        table = _worksheet_table_with_text(doc, "stainless steel dish")
        assert table is not None
        filled_desc = _cell_text(table.rows[7].cells[0])
        assert "Moisture w/w" in filled_desc or "W1" in filled_desc
        assert "Moisture % =" not in filled_desc

    def test_nutrition_moisture_formula_readings_alignment_preserved(self):
        from docx.enum.text import WD_ALIGN_PARAGRAPH

        ref = Document(str(NUTRITION_TEMPLATE_PATH))
        ref_align = ref.tables[3].rows[7].cells[1].paragraphs[0].alignment
        sample = _sample(
            tests_json=json.dumps(["moisture"]),
            package_type="basic_nutrition",
        )
        out = fill_protocol_docx_bytes(
            sample, _header(), self._nutrition_moisture_results()
        )
        doc = Document(io.BytesIO(out))
        table = _worksheet_table_with_text(doc, "stainless steel dish")
        assert table is not None
        filled_align = table.rows[7].cells[1].paragraphs[0].alignment
        assert filled_align == ref_align == WD_ALIGN_PARAGRAPH.RIGHT

    def test_nutrition_ash_insoluble_dual_worked_lines(self):
        sample = _sample(
            tests_json=json.dumps(["moisture", "acid_insoluble_ash"]),
            package_type="basic_nutrition",
        )
        results = [
            *self._nutrition_moisture_results(),
            TestResultRow(
                test_key="acid_insoluble_ash",
                test_name="Ash Insoluble in HCL",
                method=TEST_CATALOG["acid_insoluble_ash"].method,
                unit="%",
                inputs={
                    "w1": 45.0958,
                    "w": 5.0854,
                    "w2": 45.0970,
                },
                result_value="0.023",
                result_numeric=0.023,
            ),
        ]
        out = fill_protocol_docx_bytes(sample, _header(), results)
        doc = Document(io.BytesIO(out))
        table = _worksheet_table_with_text(doc, "Insoluble ash")
        assert table is not None
        wet_row = table.rows[6]
        dry_row = table.rows[7]
        assert "45.097" in _cell_text(wet_row.cells[1])
        assert "% %" not in _cell_text(wet_row.cells[1])
        assert "0.023" in _cell_text(dry_row.cells[1])
        dry_desc = _cell_text(dry_row.cells[0])
        assert "Moisture" in dry_desc
        assert "(100 −\nMoisture)" not in dry_desc.replace("\u00a0", " ")
        assert "96.79" in _cell_text(dry_row.cells[1]) or "3.21" in _cell_text(
            dry_row.cells[1]
        )

    def test_nutrition_protein_paragraph_worked_lines(self):
        sample = _sample(
            tests_json=json.dumps(["protein"]),
            package_type="basic_nutrition",
        )
        results = [
            TestResultRow(
                test_key="protein",
                test_name="Protein",
                method=TEST_CATALOG["protein"].method,
                unit="%",
                inputs={
                    "titrant": "NaOH",
                    "w": 1.5,
                    "n_naoh": 0.1,
                    "br_blank": 10.0,
                    "br_sample": 8.5,
                    "n_factor": 6.25,
                },
                result_value="6.5",
                result_numeric=6.5,
            )
        ]
        out = fill_protocol_docx_bytes(sample, _header(), results)
        doc = Document(io.BytesIO(out))
        body = "\n".join(p.text for p in doc.paragraphs)
        assert "0.014" in body
        assert "6.5" in body
        assert "× 6.25" in body or "x 6.25" in body.lower()

    def test_nutrition_protein_hcl_formula_uses_hcl_normality(self):
        sample = _sample(
            tests_json=json.dumps(["protein"]),
            package_type="basic_nutrition",
        )
        results = [
            TestResultRow(
                test_key="protein",
                test_name="Protein",
                method=TEST_CATALOG["protein"].method,
                unit="%",
                inputs={
                    "titrant": "HCl",
                    "w": 1.5,
                    "n_hcl": 0.1,
                    "br_blank": 10.0,
                    "br_sample": 8.5,
                    "n_factor": 6.25,
                },
                result_value="6.5",
                result_numeric=6.5,
            )
        ]
        out = fill_protocol_docx_bytes(sample, _header(), results)
        doc = Document(io.BytesIO(out))
        body = "\n".join(p.text for p in doc.paragraphs)
        assert "N(HCl)" in body or "Normality of HCl" in body

    def test_nutrition_full_panel_worksheets_and_calculations(self):
        sample = _sample(
            tests_json=json.dumps(
                [
                    "moisture",
                    "total_ash_wet",
                    "total_fat",
                    "protein",
                    "carbohydrate",
                    "calories",
                ]
            ),
            package_type="basic_nutrition",
        )
        results = [
            *self._nutrition_moisture_results(),
            TestResultRow(
                test_key="total_ash_wet",
                test_name="Total Ash",
                method=TEST_CATALOG["total_ash_wet"].method,
                unit="%",
                inputs={"w1": 45.0, "w": 5.0, "w2": 45.1},
                result_value="2.0",
                result_numeric=2.0,
            ),
            TestResultRow(
                test_key="total_fat",
                test_name="Total Fat",
                method=TEST_CATALOG["total_fat"].method,
                unit="%",
                inputs={"w": 5.0, "w1": 10.0, "w2": 10.5},
                result_value="10.0",
                result_numeric=10.0,
            ),
            TestResultRow(
                test_key="protein",
                test_name="Protein",
                method=TEST_CATALOG["protein"].method,
                unit="%",
                inputs={
                    "titrant": "NaOH",
                    "w": 1.5,
                    "n_naoh": 0.1,
                    "br_blank": 10.0,
                    "br_sample": 8.5,
                    "n_factor": 6.25,
                },
                result_value="6.5",
                result_numeric=6.5,
            ),
            TestResultRow(
                test_key="carbohydrate",
                test_name="Carbohydrate",
                method=TEST_CATALOG["carbohydrate"].method,
                unit="%",
                inputs={},
                result_value="71.5",
                result_numeric=71.5,
            ),
            TestResultRow(
                test_key="calories",
                test_name="Calories (Energy)",
                method=TEST_CATALOG["calories"].method,
                unit="Kcal/100g",
                inputs={},
                result_value="416.0",
                result_numeric=416.0,
            ),
        ]
        out = fill_protocol_docx_bytes(sample, _header(), results)
        doc = Document(io.BytesIO(out))
        moisture = _worksheet_table_with_text(doc, "stainless steel dish")
        ash = _worksheet_table_with_text(doc, "empty Crucible")
        fat = _worksheet_table_with_text(doc, "Evaporating Dish")
        assert moisture is not None and ash is not None and fat is not None
        assert "3.21" in _cell_text(moisture.rows[7].cells[1])
        assert "2.0" in _cell_text(ash.rows[7].cells[1])
        assert "10.0" in _cell_text(fat.rows[4].cells[1])
        body = "\n".join(p.text for p in doc.paragraphs)
        assert "0.014" in body
        assert "71.5" in body
        assert "416" in body
        nitrogen_para = None
        protein_para = None
        carb_para = None
        calorie_para = None
        for para in doc.paragraphs:
            lower = (para.text or "").lower()
            if nitrogen_para is None and (
                "nitrogen content" in lower
                or "normality of naoh" in lower
                or "normality of hcl" in lower
            ):
                nitrogen_para = para
            if protein_para is None and lower.strip().startswith("total protein"):
                protein_para = para
            if carb_para is None and "moisture + ash + fat + protein" in lower:
                carb_para = para
            if calorie_para is None and (
                "(protein + carbohydrate)" in lower
                or ("protein" in lower and "carbohydrate" in lower and "x 4" in lower)
            ):
                calorie_para = para
        assert nitrogen_para is not None and protein_para is not None
        assert _paragraph_has_keep_lines(nitrogen_para)
        assert _paragraph_has_keep_lines(protein_para)
        assert _paragraph_has_keep_next(nitrogen_para)
        assert carb_para is not None and _paragraph_has_keep_lines(carb_para)
        assert calorie_para is not None and _paragraph_has_keep_lines(calorie_para)
        carb_heading = None
        for para in doc.paragraphs:
            first = (para.text or "").strip().split("\n", 1)[0].strip()
            if "carbohydrate" in first.lower() and first.rstrip().endswith("="):
                if len(first) <= 48:
                    carb_heading = para
                    break
        assert carb_heading is not None
        assert not _paragraph_has_page_break_before(carb_heading)
        assert _paragraph_has_keep_lines(carb_heading)

    def test_nutrition_carbohydrate_formula_follows_heading_in_body(self):
        sample = _sample(
            tests_json=json.dumps(
                [
                    "moisture",
                    "total_ash_wet",
                    "total_fat",
                    "protein",
                    "carbohydrate",
                ]
            ),
            package_type="basic_nutrition",
        )
        results = [
            *self._nutrition_moisture_results(),
            TestResultRow(
                test_key="total_ash_wet",
                test_name="Total Ash",
                method=TEST_CATALOG["total_ash_wet"].method,
                unit="%",
                inputs={"w1": 45.0, "w": 5.0, "w2": 45.1},
                result_value="2.0",
                result_numeric=2.0,
            ),
            TestResultRow(
                test_key="total_fat",
                test_name="Total Fat",
                method=TEST_CATALOG["total_fat"].method,
                unit="%",
                inputs={"w": 5.0, "w1": 10.0, "w2": 10.5},
                result_value="10.0",
                result_numeric=10.0,
            ),
            TestResultRow(
                test_key="protein",
                test_name="Protein",
                method=TEST_CATALOG["protein"].method,
                unit="%",
                inputs={
                    "titrant": "NaOH",
                    "w": 1.5,
                    "n_naoh": 0.1,
                    "br_blank": 10.0,
                    "br_sample": 8.5,
                    "n_factor": 6.25,
                },
                result_value="6.5",
                result_numeric=6.5,
            ),
            TestResultRow(
                test_key="carbohydrate",
                test_name="Carbohydrate",
                method=TEST_CATALOG["carbohydrate"].method,
                unit="%",
                inputs={},
                result_value="71.5",
                result_numeric=71.5,
            ),
        ]
        doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, _header(), results)))
        carb_formula = None
        for para in doc.paragraphs:
            if "moisture + ash + fat + protein" in (para.text or "").lower():
                carb_formula = para
                break
        assert carb_formula is not None
        prev = carb_formula._element.getprevious()
        while prev is not None and prev.tag.endswith("p"):
            para = Paragraph(prev, doc)
            text = (para.text or "").strip()
            if not text:
                prev = prev.getprevious()
                continue
            assert "carbohydrate" in text.lower()
            assert _paragraph_has_keep_lines(para)
            break
        else:
            pytest.fail("Carbohydrate heading paragraph not found before formula")

    def test_nutrition_sugar_readings_and_formula(self):
        sample = _sample(
            tests_json=json.dumps(["moisture", "added_sugar", "total_sugar"]),
            package_type="basic_nutrition",
        )
        results = [
            *self._nutrition_moisture_results(),
            TestResultRow(
                test_key="added_sugar",
                test_name="Added Sugar",
                method=TEST_CATALOG["added_sugar"].method,
                unit="%",
                inputs={
                    "sample_wt": 1.0201,
                    "fehling": 10,
                    "br": 23.5,
                    "sugar_conc": 0.21775,
                },
                result_value="65.08",
                result_numeric=65.08,
            ),
            TestResultRow(
                test_key="total_sugar",
                test_name="Total Sugar",
                method=TEST_CATALOG["total_sugar"].method,
                unit="%",
                inputs={
                    "sample_wt": 1.0201,
                    "fehling": 10,
                    "br": 22.5,
                    "sugar_conc": 0.227,
                },
                result_value="91.96",
                result_numeric=91.96,
            ),
        ]
        out = fill_protocol_docx_bytes(sample, _header(), results)
        doc = Document(io.BytesIO(out))
        table = _worksheet_table_with_text(doc, "Fehling solution")
        assert table is not None
        assert "1.0201" in _cell_text(table.rows[1].cells[2])
        assert "23.5" in _cell_text(table.rows[3].cells[2])
        assert "22.5" in _cell_text(table.rows[5].cells[2])
        formula_cell = table.rows[6].cells[0]
        formula_text = _cell_text(formula_cell)
        assert "Concentration of sugar" in formula_text
        assert "65.08" in formula_text
        assert "0.95" in formula_text
        assert "91.96" in formula_text
        assert "Total Invert sugar" in formula_text
        assert "Total reducing sugar" in formula_text
        invert_count = formula_text.lower().count("total invert sugar")
        assert invert_count <= 2, f"sugar formulas duplicated ({invert_count}×)"

    def test_nutrition_protocol_layout_borders_and_section_numbers(self):
        sample = _sample(
            tests_json=json.dumps(
                ["appearance", "moisture", "total_ash_wet", "total_fat"]
            ),
            package_type="basic_nutrition",
        )
        results = [
            TestResultRow(
                test_key="appearance",
                test_name="Appearance",
                method="",
                unit="",
                inputs={"appearance_obs": "Brown granular powder"},
                result_value="Brown granular powder",
                result_numeric=None,
            ),
            *TestNutritionWorksheetReadings()._nutrition_moisture_results(),
            TestResultRow(
                test_key="total_ash_wet",
                test_name="Total Ash",
                method=TEST_CATALOG["total_ash_wet"].method,
                unit="%",
                inputs={"w1": 20.0, "w": 5.0, "w2": 20.09},
                result_value="1.80",
                result_numeric=1.80,
            ),
            TestResultRow(
                test_key="total_fat",
                test_name="Total Fat",
                method=TEST_CATALOG["total_fat"].method,
                unit="%",
                inputs={"w": 10.0, "w1": 20.0, "w2": 20.25},
                result_value="2.50",
                result_numeric=2.50,
            ),
        ]
        doc = Document(
            io.BytesIO(fill_protocol_docx_bytes(sample, _header(), results))
        )
        _assert_no_double_section_numbers(doc)
        summary = _find_summary_table(doc)
        assert summary is not None
        assert _table_has_borders(summary)
        moisture = _worksheet_table_with_text(doc, "stainless steel dish")
        assert moisture is not None
        assert _table_has_borders(moisture)

    def test_nutrition_fill_preview_docx_written(self, tmp_path):
        sample = _sample(
            sample_name="Protein Sauce",
            lab_code="GLG/26/555",
            tests_json=json.dumps(["moisture", "total_ash_wet"]),
            package_type="basic_nutrition",
        )
        results = [
            *self._nutrition_moisture_results(),
            TestResultRow(
                test_key="total_ash_wet",
                test_name="Total Ash",
                method=TEST_CATALOG["total_ash_wet"].method,
                unit="%",
                inputs={"w1": 45.0958, "w": 5.0854, "w2": 45.1114},
                result_value="0.30",
                result_numeric=0.30,
            ),
        ]
        out = fill_protocol_docx_bytes(sample, _header(), results)
        preview = PROJECT_ROOT / "tmp" / "nutrition_fill_preview.docx"
        preview.parent.mkdir(parents=True, exist_ok=True)
        preview.write_bytes(out)
        assert preview.exists()
        assert preview.stat().st_size > 1000
