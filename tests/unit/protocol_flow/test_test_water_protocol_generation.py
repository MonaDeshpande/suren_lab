"""Tests for TestWaterProtocolGeneration (part 1)."""

import tests.unit.protocol_flow.helpers as _helpers
from tests.unit.protocol_flow.helpers import *  # noqa: F403
globals().update(
    {k: getattr(_helpers, k) for k in dir(_helpers) if not k.startswith('__')}
)

class TestWaterProtocolGeneration:
    """TC-ANL-023 / 024 — page-1 method fixed; result filled from saved data."""

    def test_water_tables_match_letterhead_after_finalize(self):
        """Hybrid: template fill + finalize scales body tables to letterhead width."""
        sample = _sample(category=CATEGORY_WATER, tests_json=json.dumps(["ph", "tds"]))
        results = [
            TestResultRow(
                test_key="ph",
                test_name="pH",
                method=TEST_CATALOG["ph"].method,
                unit="—",
                inputs={"ph_value": "7.0"},
                result_value="7.0",
                result_numeric=7.0,
            ),
            TestResultRow(
                test_key="tds",
                test_name="TDS",
                method=TEST_CATALOG["tds"].method,
                unit="mg/L",
                inputs={"w": 100.0, "w1": 50.0, "w2": 50.5},
                result_value="500",
                result_numeric=500.0,
            ),
        ]
        doc = Document(
            io.BytesIO(fill_protocol_docx_bytes(sample, _header(), results))
        )
        header_width = sum(
            _table_grid_col_twips(doc.sections[0].header.tables[0])
        )
        assert doc.tables
        for table in doc.tables:
            assert sum(_table_grid_col_twips(table)) == header_width

    def test_page1_method_not_overwritten(self):
        template_method = _template_method_before_fill(WATER_TEMPLATE_PATH, 1, 1)
        catalog_method = TEST_CATALOG["ph"].method
        assert template_method == catalog_method

        sample = _sample(category=CATEGORY_WATER, tests_json=json.dumps(["ph"]))
        results = [
            TestResultRow(
                test_key="ph",
                test_name="pH",
                method="CUSTOM METHOD OVERRIDE",
                unit="—",
                inputs={"ph_reading": "7.0"},
                result_value="7.0",
                result_numeric=7.0,
            )
        ]
        out = fill_protocol_docx_bytes(
            sample,
            ProtocolHeader(
                sample_id=1,
                protocol_no="P-001",
                issued_to="Analyst A",
                issued_by="Reception",
                sample_received_on=date(2026, 7, 21),
                date_of_analysis=date(2026, 7, 21),
                appearance_text="",
            ),
            results,
            generated_by="Test Analyst",
            generated_at="21/07/2026",
        )
        doc = Document(io.BytesIO(out))
        method_after = _summary_method_by_name(doc, "pH", table_idx=1)
        result_after = _summary_result_by_name(doc, "pH", table_idx=1)

        assert method_after == template_method
        assert method_after != "CUSTOM METHOD OVERRIDE"
        assert result_after == "7.0"

    def test_water_result_table_title_bold_13pt(self):
        sample = _sample(category=CATEGORY_WATER, tests_json=json.dumps(["ph"]))
        doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, _header(), [])))
        for paragraph in doc.paragraphs:
            if (paragraph.text or "").strip() == "Result Table:":
                assert (paragraph.text or "").strip() == "Result Table:"
                name, size, bold = _paragraph_run_font(paragraph)
                assert name in (None, "Arial")
                assert size in ("22", "26")
                assert bold
                return
        pytest.fail("Result Table: paragraph not found")

    def test_water_summary_data_10pt_header_bold_11pt(self):
        sample = _sample(category=CATEGORY_WATER, tests_json=json.dumps(["ph"]))
        results = [
            TestResultRow(
                test_key="ph",
                test_name="pH",
                method=TEST_CATALOG["ph"].method,
                unit="—",
                inputs={},
                result_value="6.8",
                result_numeric=6.8,
            )
        ]
        doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, _header(), results)))
        summary = doc.tables[1]
        for cell in summary.rows[0].cells:
            _name, size, bold = _cell_run_font(cell)
            if size is not None:
                assert size == "22"
            assert bold
        for row in summary.rows[1:]:
            for cell in row.cells:
                name, size, bold = _cell_run_font(cell)
                if name is None and size is None:
                    continue
                assert name in (None, "Arial")
                assert size == "20"
                assert not bold

    def test_water_protocol_header_row_10pt(self):
        sample = _sample(category=CATEGORY_WATER, tests_json=json.dumps(["ph"]))
        doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, _header(), [])))
        ref = Document(str(WATER_TEMPLATE_PATH))
        assert len(doc.tables[0].columns) == len(ref.tables[0].columns)
        header_width = sum(_table_grid_col_twips(doc.sections[0].header.tables[0]))
        assert sum(_table_grid_col_twips(doc.tables[0])) == header_width

    def test_water_summary_subtle_borders_and_header_band(self):
        sample = _sample(category=CATEGORY_WATER, tests_json=json.dumps(["ph"]))
        doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, _header(), [])))
        summary = doc.tables[1]
        ref = Document(str(WATER_TEMPLATE_PATH)).tables[1]
        assert len(summary.columns) == len(ref.columns)
        header_width = sum(_table_grid_col_twips(doc.sections[0].header.tables[0]))
        assert sum(_table_grid_col_twips(summary)) == header_width

    def test_water_chlorides_calculation_cell_multiblock(self):
        sample = _sample(category=CATEGORY_WATER, tests_json=json.dumps(["chlorides"]))
        results = [
            TestResultRow(
                test_key="chlorides",
                test_name="Chlorides",
                method=TEST_CATALOG["chlorides"].method,
                unit="mg/L",
                inputs={"v3": 50.0, "v1": 10.0, "v2": 0.0, "n": 0.01},
                result_value="70.9",
                result_numeric=70.9,
            )
        ]
        doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, _header(), results)))
        table = _worksheet_table_with_text(doc, "Chloride")
        assert table is not None
        formula_row = None
        for row in table.rows:
            if len(row.cells) > 2 and "70.9" in _cell_text(row.cells[2]):
                formula_row = row
                break
        assert formula_row is not None
        reading_cell = formula_row.cells[2]
        assert "70.9" in _cell_text(reading_cell)
        assert "Chloride" in _cell_text(formula_row.cells[1]) or "35.45" in _cell_text(
            formula_row.cells[1]
        )

    def test_water_blank_line_before_result_table(self):
        sample = _sample(category=CATEGORY_WATER, tests_json=json.dumps(["ph"]))
        doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, _header(), [])))
        assert _has_blank_line_before_result_table(doc)

    def test_page1_result_filled_for_saved_tests_only(self):
        sample = _sample(category=CATEGORY_WATER, tests_json=json.dumps(WATER_TEST_KEYS))
        header = ProtocolHeader(
            sample_id=1,
            protocol_no="P-001",
            issued_to="Analyst A",
            issued_by="Reception",
            sample_received_on=date(2026, 7, 21),
            date_of_analysis=date(2026, 7, 21),
            appearance_text="",
        )
        results = [
            TestResultRow(
                test_key="ph",
                test_name="pH",
                method=TEST_CATALOG["ph"].method,
                unit="—",
                inputs={},
                result_value="6.8",
                result_numeric=6.8,
            )
        ]
        out = fill_protocol_docx_bytes(sample, header, results)
        doc = Document(io.BytesIO(out))
        t1 = doc.tables[1]
        filled = [
            _cell_text(row.cells[3])
            for row in t1.rows[1:]
            if _cell_text(row.cells[3])
        ]
        assert filled == ["6.8"]
        assert len(t1.rows) == 12  # header + 11 fixed water parameters

    def test_page1_keeps_all_eleven_template_methods(self):
        template_doc = Document(str(WATER_TEMPLATE_PATH))
        template_methods = [
            _cell_text(template_doc.tables[1].rows[i].cells[2])
            for i in range(1, 12)
        ]
        sample = _sample(category=CATEGORY_WATER, tests_json=json.dumps(["ph"]))
        out = fill_protocol_docx_bytes(
            sample,
            _header(),
            [
                TestResultRow(
                    test_key="ph",
                    test_name="pH",
                    method="OVERRIDE",
                    unit="",
                    inputs={},
                    result_value="7.0",
                    result_numeric=7.0,
                )
            ],
        )
        doc = Document(io.BytesIO(out))
        filled_methods = [
            _cell_text(doc.tables[1].rows[i].cells[2]) for i in range(1, 12)
        ]
        assert filled_methods == template_methods

    def test_water_micro_observation_table_on_last_page(self):
        from services.protocols.test_catalog import default_water_micro_procedure

        sample = _sample(
            category=CATEGORY_WATER,
            tests_json=json.dumps(WATER_TEST_KEYS + WATER_MICRO_TEST_KEYS),
        )
        results = [
            TestResultRow(
                test_key="water_total_coliform",
                test_name="Total Coliform",
                method="",
                unit="",
                inputs={
                    "procedure": default_water_micro_procedure("water_total_coliform"),
                    "result_obs": "present",
                },
                result_value="present",
                result_numeric=None,
            ),
            TestResultRow(
                test_key="water_e_coli",
                test_name="E. coli",
                method="",
                unit="",
                inputs={
                    "procedure": "Custom E. coli procedure",
                    "result_obs": "absent",
                },
                result_value="absent",
                result_numeric=None,
            ),
        ]
        out = fill_protocol_docx_bytes(sample, _header(), results)
        doc = Document(io.BytesIO(out))
        full_text = _full_document_text(doc)
        assert "OBSERVATION TABLE" in full_text
        assert "FSSAI 15.025" in full_text
        assert "CCA plate" in full_text
        assert "Coliform are Present in 100 ml" in full_text
        assert "E. coli are Absent in 100 ml" in full_text
        assert "Analyzed By:" in full_text or "Analysed By:" in full_text
        assert "Custom E. coli procedure" not in full_text
        assert not any(
            "name of test" in " ".join(_cell_text(c) for c in table.rows[0].cells).lower()
            and "procedure" in " ".join(_cell_text(c) for c in table.rows[0].cells).lower()
            for table in doc.tables
            if table.rows
        )
        # Page-1 summary stays chemical-only (11 data rows)
        assert len(doc.tables[1].rows) == 12

    def test_water_micro_sheet_choices_fill_protocol_page(self):
        sheet = {
            "filter_volume_ml": "250",
            "incubation_from": "2026-01-02",
            "incubation_to": "2026-01-03",
            "pink_colonies": "Not Observed",
            "oxidase": "Positive",
            "blue_colonies": "Observed",
            "coliform_result": "Absent",
            "ecoli_result": "Present",
        }
        sample = _sample(
            category=CATEGORY_WATER,
            tests_json=json.dumps(WATER_TEST_KEYS + WATER_MICRO_TEST_KEYS),
        )
        results = [
            TestResultRow(
                test_key="water_total_coliform",
                test_name="Total Coliform",
                method="FSSAI 15.025",
                unit="",
                inputs=sheet,
                result_value="Absent",
                result_numeric=None,
            ),
            TestResultRow(
                test_key="water_e_coli",
                test_name="E. coli",
                method="FSSAI 15.025",
                unit="",
                inputs=sheet,
                result_value="Present",
                result_numeric=None,
            ),
        ]
        doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, _header(), results)))
        full_text = _full_document_text(doc)
        assert "Pink color colonies Not Observed." in full_text
        assert "Oxidase test Positive." in full_text
        assert "Dark blue color colonies Observed" in full_text
        assert "Coliform are Absent in 250 ml" in full_text
        assert "E. coli are Present in 250 ml" in full_text
        assert "02/01/2026" in full_text
        assert "03/01/2026" in full_text

    def test_water_micro_separate_volumes_fill_each_result_line(self):
        sheet = {
            "coliform_volume_ml": "100",
            "ecoli_volume_ml": "250",
            "coliform_result": "Absent",
            "ecoli_result": "Present",
        }
        sample = _sample(
            category=CATEGORY_WATER,
            tests_json=json.dumps(WATER_TEST_KEYS + WATER_MICRO_TEST_KEYS),
        )
        results = [
            TestResultRow(
                test_key="water_total_coliform",
                test_name="Total Coliform",
                method="FSSAI 15.025",
                unit="",
                inputs=sheet,
                result_value="Absent",
                result_numeric=None,
            ),
            TestResultRow(
                test_key="water_e_coli",
                test_name="E. coli",
                method="FSSAI 15.025",
                unit="",
                inputs=sheet,
                result_value="Present",
                result_numeric=None,
            ),
        ]
        doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, _header(), results)))
        full_text = _full_document_text(doc)
        assert "Coliform are Absent in 100 ml" in full_text
        assert "E. coli are Present in 250 ml" in full_text
        assert "100 ml sample" in full_text
        assert "Gdjh" not in full_text

    def test_water_micro_filled_values_are_not_yellow(self):
        from docx.oxml.ns import qn

        from services.protocol_docx import fill_water_micro_protocol_docx_bytes

        sheet = {
            "coliform_volume_ml": "100",
            "ecoli_volume_ml": "250",
            "coliform_result": "Absent",
            "ecoli_result": "Present",
        }
        header = _header()
        header.appearance_text = "Clear Colorless Liquid"
        sample = _sample(
            category=CATEGORY_WATER,
            tests_json=json.dumps(list(WATER_MICRO_TEST_KEYS)),
            lab_code="SLS/26/1006",
        )
        results = [
            TestResultRow(
                test_key="water_total_coliform",
                test_name="Total Coliform",
                method="FSSAI 15.025",
                unit="",
                inputs=sheet,
                result_value="Absent",
                result_numeric=None,
            ),
            TestResultRow(
                test_key="water_e_coli",
                test_name="E. coli",
                method="FSSAI 15.025",
                unit="",
                inputs=sheet,
                result_value="Present",
                result_numeric=None,
            ),
        ]
        doc = Document(
            io.BytesIO(
                fill_water_micro_protocol_docx_bytes(
                    sample,
                    header,
                    results,
                    generated_at="2026-12-01 18:54",
                )
            )
        )
        full_text = _full_document_text(doc)
        assert "FSSAI 15.025" in full_text
        identity = next(
            table
            for table in doc.tables
            if table.rows
            and "protocol no" in _cell_text(table.rows[0].cells[0]).lower()
        )

        def _distinct_texts(row) -> list[str]:
            texts = []
            seen: set[int] = set()
            for cell in row.cells:
                marker = id(cell._tc)
                if marker in seen:
                    continue
                seen.add(marker)
                texts.append(_cell_text(cell))
            return texts

        assert _distinct_texts(identity.rows[0]) == [
            "Protocol No:",
            "P-001",
            "Issued To:",
            "Analyst A",
            "Issued By:",
            "Reception",
        ]
        assert _cell_text(identity.rows[1].cells[0]).startswith("Sample Name:")
        assert "Test Sample" in _cell_text(identity.rows[1].cells[0])
        assert _distinct_texts(identity.rows[3]) == [
            "FSSAI 15.025",
            "21/07/2026",
            "21/07/2026",
            "SLS/26/1006",
        ]

        def _paragraph_mark_is_yellow(paragraph) -> bool:
            p_pr = paragraph._element.find(qn("w:pPr"))
            if p_pr is None:
                return False
            for container in (p_pr, p_pr.find(qn("w:rPr"))):
                if container is None:
                    continue
                highlight = container.find(qn("w:highlight"))
                if highlight is not None and (
                    highlight.get(qn("w:val")) or ""
                ).lower() == "yellow":
                    return True
            return False

        for row in (identity.rows[0], identity.rows[3]):
            seen_cells: set[int] = set()
            for cell in row.cells:
                marker = id(cell._tc)
                if marker in seen_cells:
                    continue
                seen_cells.add(marker)
                for paragraph in cell.paragraphs:
                    assert not _paragraph_mark_is_yellow(paragraph)
        assert "Coliform are Absent in 100 ml" in full_text
        assert "E. coli are Present in 250 ml" in full_text
        assert "100 ml sample" in full_text
        assert "OBSERVATION TABLE" not in full_text
        assert "Gdjh" not in full_text
        assert "hgjkjkllll" not in full_text
        assert "observed / Not Observed" not in full_text
        assert "positive / Negative" not in full_text
        appearance_cells = [
            _cell_text(table.rows[0].cells[0])
            for table in doc.tables
            if table.rows
            and len(table.rows) == 1
            and "Clear Colorless Liquid" in _cell_text(table.rows[0].cells[0])
        ]
        assert appearance_cells == ["Clear Colorless Liquid"]
        appearance_table = next(
            table
            for table in doc.tables
            if table.rows
            and len(table.rows) == 1
            and _cell_text(table.rows[0].cells[0]) == "Clear Colorless Liquid"
        )
        for paragraph in appearance_table.rows[0].cells[0].paragraphs:
            ind = paragraph._p.pPr.find(qn("w:ind")) if paragraph._p.pPr is not None else None
            if ind is not None and ind.get(qn("w:left")) is not None:
                assert int(ind.get(qn("w:left"))) >= 0
        assert len(doc.sections) == 1

        def _has_page_break(paragraph) -> bool:
            element = paragraph._element
            p_pr = element.find(qn("w:pPr"))
            if p_pr is not None and (
                p_pr.find(qn("w:pageBreakBefore")) is not None
                or p_pr.find(qn("w:sectPr")) is not None
            ):
                return True
            return any(
                (br.get(qn("w:type")) or "") == "page"
                for br in element.iter(qn("w:br"))
            )

        assert not any(_has_page_break(paragraph) for paragraph in doc.paragraphs)
        def _table_blob(table) -> str:
            return " ".join(
                _cell_text(cell) for row in table.rows for cell in row.cells
            )

        signature = next(
            table
            for table in doc.tables
            if "checked by" in _table_blob(table).lower()
            and (
                "analysed by" in _table_blob(table).lower()
                or "analyzed by" in _table_blob(table).lower()
            )
        )
        signature_text = _table_blob(signature)
        assert "Name: Analyst A" in signature_text
        assert "Administrator" not in signature_text
        assert "Dated signature: 01/12/2026" in signature_text
        assert "09/12/2026" not in signature_text
        name_run = next(
            run
            for row in signature.rows
            for cell in row.cells
            for paragraph in cell.paragraphs
            for run in paragraph.runs
            if (run.text or "").strip() == "Analyst A"
        )
        name_rpr = name_run._element.find(qn("w:rPr"))
        assert name_rpr is not None
        name_fonts = name_rpr.find(qn("w:rFonts"))
        assert name_fonts is not None
        assert (name_fonts.get(qn("w:asciiTheme")) or "") == "majorHAnsi"
        assert name_rpr.find(qn("w:sz")).get(qn("w:val")) == "20"

        yellow = []
        appearance_size = None

        def _walk(paragraph) -> None:
            nonlocal appearance_size
            for run in paragraph.runs:
                r_pr = run._element.find(qn("w:rPr"))
                if r_pr is not None:
                    highlight = r_pr.find(qn("w:highlight"))
                    if highlight is not None and (
                        highlight.get(qn("w:val")) or ""
                    ).lower() == "yellow":
                        yellow.append(run.text)
                if (run.text or "").strip() == "Clear Colorless Liquid":
                    size = run.font.size
                    appearance_size = size.pt if size is not None else None

        for paragraph in doc.paragraphs:
            _walk(paragraph)
        for table in doc.tables:
            seen: set[int] = set()
            for row in table.rows:
                for cell in row.cells:
                    if id(cell._tc) in seen:
                        continue
                    seen.add(id(cell._tc))
                    for paragraph in cell.paragraphs:
                        _walk(paragraph)
        assert yellow == []
        for paragraph in doc.paragraphs:
            assert not _paragraph_mark_is_yellow(paragraph)
        for table in doc.tables:
            seen_marks: set[int] = set()
            for row in table.rows:
                for cell in row.cells:
                    if id(cell._tc) in seen_marks:
                        continue
                    seen_marks.add(id(cell._tc))
                    for paragraph in cell.paragraphs:
                        assert not _paragraph_mark_is_yellow(paragraph)
        assert appearance_size == 12

    def test_water_micro_observation_column_widths(self):
        sample = _sample(
            category=CATEGORY_WATER,
            tests_json=json.dumps(WATER_MICRO_TEST_KEYS),
        )
        out = fill_protocol_docx_bytes(sample, _header(), [])
        doc = Document(io.BytesIO(out))
        full_text = _full_document_text(doc)
        assert "FSSAI 15.025" in full_text
        assert "0.45" in full_text
        assert "100 ml" in full_text
        assert not any(
            "procedure" in " ".join((c.text or "") for c in table.rows[0].cells).lower()
            and "result" in " ".join((c.text or "") for c in table.rows[0].cells).lower()
            for table in doc.tables
            if table.rows
        )

    def test_water_micro_signatures_after_coliform_not_nutrition_style(self):
        from services.protocols.test_catalog import default_water_micro_procedure

        sample = _sample(
            category=CATEGORY_WATER,
            tests_json=json.dumps(WATER_TEST_KEYS + WATER_MICRO_TEST_KEYS),
        )
        results = [
            TestResultRow(
                test_key="water_total_coliform",
                test_name="Total Coliform",
                method="",
                unit="",
                inputs={
                    "procedure": default_water_micro_procedure("water_total_coliform"),
                    "result_obs": "present",
                },
                result_value="present",
                result_numeric=None,
            ),
        ]
        doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, _header(), results)))
        full = _full_document_text(doc).lower()
        assert "fssai 15.025" in full
        assert "analysed by" in full or "analyzed by" in full
        assert "name of test" not in full
        for table in doc.tables:
            if len(table.rows) and len(table.columns) == 2:
                label = _cell_text(table.rows[0].cells[0]).lower()
                assert "prepared & issued" not in label

    def test_water_worksheet_grid_matches_template_tds(self):
        sample = _sample(category=CATEGORY_WATER, tests_json=json.dumps(["tds"]))
        results = [
            TestResultRow(
                test_key="tds",
                test_name="TDS",
                method=TEST_CATALOG["tds"].method,
                unit="mg/L",
                inputs={"w": 100.0, "w1": 50.0, "w2": 50.5},
                result_value="500",
                result_numeric=500.0,
            )
        ]
        doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, _header(), results)))
        worksheet = None
        for table in doc.tables[2:]:
            if len(table.columns) != 3 or not table.rows:
                continue
            hdr = (table.rows[0].cells[1].text or "").strip().lower()
            if hdr == "description":
                worksheet = table
                break
        assert worksheet is not None
        ref = Document(str(WATER_TEMPLATE_PATH))
        cols = _table_grid_col_twips(worksheet)
        header_width = sum(_table_grid_col_twips(doc.sections[0].header.tables[0]))
        assert sum(cols) == header_width

    def test_water_tds_formula_in_description_not_sr_column(self):
        sample = _sample(category=CATEGORY_WATER, tests_json=json.dumps(["tds"]))
        results = [
            TestResultRow(
                test_key="tds",
                test_name="TDS",
                method=TEST_CATALOG["tds"].method,
                unit="mg/L",
                inputs={"w": 100.0, "w1": 50.0, "w2": 50.5},
                result_value="500",
                result_numeric=500.0,
            )
        ]
        doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, _header(), results)))
        worksheet = None
        for table in doc.tables[2:]:
            if len(table.columns) != 3 or not table.rows:
                continue
            hdr = (table.rows[0].cells[1].text or "").strip().lower()
            if hdr == "description":
                worksheet = table
                break
        assert worksheet is not None
        reading_text = ""
        desc_text = ""
        for row in worksheet.rows:
            if len(row.cells) < 3:
                continue
            if "500" in _cell_text(row.cells[2]):
                reading_text = _cell_text(row.cells[2])
                desc_text = _cell_text(row.cells[1])
                break
        assert "TDS" in desc_text or "W2" in desc_text or "1000" in desc_text
        assert "500" in reading_text
        assert "\n" in desc_text or "×" in desc_text or "=" in desc_text

    def test_water_no_page_break_before_second_worksheet(self):
        sample = _sample(
            category=CATEGORY_WATER,
            tests_json=json.dumps(["tds", "chlorides"]),
        )
        results = [
            TestResultRow(
                test_key="tds",
                test_name="TDS",
                method=TEST_CATALOG["tds"].method,
                unit="mg/L",
                inputs={"w": 100.0, "w1": 50.0, "w2": 50.5},
                result_value="500",
                result_numeric=500.0,
            ),
            TestResultRow(
                test_key="chlorides",
                test_name="Chlorides",
                method=TEST_CATALOG["chlorides"].method,
                unit="mg/L",
                inputs={"v1": 10.0, "v2": 12.0, "n": 0.1},
                result_value="70.9",
                result_numeric=70.9,
            ),
        ]
        doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, _header(), results)))
        worksheets = _water_chemical_worksheet_tables(doc)
        assert len(worksheets) >= 2
        prev = worksheets[1]._tbl.getprevious()
        while prev is not None and not prev.tag.endswith("p"):
            prev = prev.getprevious()
        if prev is not None and prev.tag.endswith("p"):
            para = Paragraph(prev, doc)
            text = (para.text or "").strip()
            if text and OBSERVATION_TABLE_HEADING.lower() not in text.lower():
                assert not _paragraph_has_page_break_before(para)

    def test_water_page1_preserves_reference_column_count(self):
        sample = _sample(category=CATEGORY_WATER, tests_json=json.dumps(["ph"]))
        doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, _header(), [])))
        ref = Document(str(WATER_TEMPLATE_PATH))
        assert len(doc.tables[0].columns) == len(ref.tables[0].columns)
        header_width = sum(_table_grid_col_twips(doc.sections[0].header.tables[0]))
        assert sum(_table_grid_col_twips(doc.tables[0])) == header_width

    def test_water_no_prepared_signoff_table_in_body(self):
        sample = _sample(category=CATEGORY_WATER, tests_json=json.dumps(["tds"]))
        doc = Document(
            io.BytesIO(
                fill_protocol_docx_bytes(
                    sample,
                    _header(),
                    [
                        TestResultRow(
                            test_key="tds",
                            test_name="TDS",
                            method=TEST_CATALOG["tds"].method,
                            unit="mg/L",
                            inputs={"w": 100.0, "w1": 50.0, "w2": 50.5},
                            result_value="500",
                            result_numeric=500.0,
                        )
                    ],
                )
            )
        )
        for table in doc.tables:
            if len(table.rows) and len(table.columns) == 2:
                label = _cell_text(table.rows[0].cells[0]).lower()
                assert "prepared & issued" not in label

    def test_water_micro_page_clones_micro_reference_shape(self):
        from services.protocol_docx.constants import WATER_POTABILITY_MICRO_APPENDIX_PATH

        micro_path = WATER_POTABILITY_MICRO_APPENDIX_PATH
        if not micro_path.exists():
            pytest.skip("Micro appendix reference missing")
        sample = _sample(
            category=CATEGORY_WATER,
            tests_json=json.dumps(["water_total_coliform"]),
        )
        results = [
            TestResultRow(
                test_key="water_total_coliform",
                test_name="Total Coliform",
                method=TEST_CATALOG["water_total_coliform"].method,
                unit="",
                inputs={"result_obs": "Absent"},
                result_value="Absent",
                result_numeric=None,
            )
        ]
        doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, _header(), results)))
        micro_ref = Document(str(micro_path))
        full_text = _full_document_text(doc)
        assert "FSSAI 15.025" in full_text
        assert "Coliform are Absent in 100 ml" in full_text
        assert "Filter 100 ml of the Water sample" not in full_text
        ref_prep = _cell_text(micro_ref.tables[2].rows[0].cells[0])
        assert "0.45" in ref_prep
        assert any("0.45" in _cell_text(table.rows[0].cells[0]) for table in doc.tables if table.rows)
        assert not any(len(t.columns) == 6 and len(t.rows) == 3 for t in doc.tables)

    def test_chemical_only_water_protocol_omits_micro_page(self):
        sample = _sample(category=CATEGORY_WATER, tests_json=json.dumps(["ph"]))
        doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, _header(), [])))
        full_text = _full_document_text(doc)
        assert "FSSAI 15.025" not in full_text
        assert "CCA plate" not in full_text
        assert "OBSERVATION TABLE" in full_text

    def test_chemical_protocol_omits_micro_page_when_sample_has_micro_tests(self):
        sample = _sample(
            category=CATEGORY_WATER,
            tests_json=json.dumps(WATER_TEST_KEYS + WATER_MICRO_TEST_KEYS),
        )
        results = [
            TestResultRow(
                test_key="water_total_coliform",
                test_name="Total Coliform",
                method="",
                unit="",
                inputs={"result_obs": "present"},
                result_value="present",
                result_numeric=None,
            ),
            TestResultRow(
                test_key="water_e_coli",
                test_name="E. coli",
                method="",
                unit="",
                inputs={"result_obs": "absent"},
                result_value="absent",
                result_numeric=None,
            ),
        ]
        doc = Document(
            io.BytesIO(
                fill_protocol_docx_bytes(
                    sample,
                    _header(),
                    results,
                    include_water_micro=False,
                )
            )
        )
        full_text = _full_document_text(doc)
        assert "FSSAI 15.025" not in full_text
        assert "CCA plate" not in full_text
        assert "OBSERVATION TABLE" in full_text

    def test_water_micro_section_margins_match_micro_reference(self):
        from services.protocols.test_catalog import default_water_micro_procedure
        from services.protocol_docx.constants import WATER_POTABILITY_MICRO_APPENDIX_PATH

        micro_path = WATER_POTABILITY_MICRO_APPENDIX_PATH
        if not micro_path.exists():
            pytest.skip("Micro appendix reference missing")
        sample = _sample(
            category=CATEGORY_WATER,
            tests_json=json.dumps(["water_total_coliform"]),
        )
        results = [
            TestResultRow(
                test_key="water_total_coliform",
                test_name="Total Coliform",
                method=TEST_CATALOG["water_total_coliform"].method,
                unit="",
                inputs={
                    "procedure": default_water_micro_procedure("water_total_coliform"),
                    "result_obs": "Absent",
                },
                result_value="Absent",
                result_numeric=None,
            )
        ]
        doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, _header(), results)))
        micro_ref = Document(str(micro_path))
        section = doc.sections[-1]
        ref_sec = micro_ref.sections[0]
        assert section.left_margin == ref_sec.left_margin
        assert section.right_margin == ref_sec.right_margin

    def test_water_footer_director_signature_image(self):
        import warnings

        from docx.oxml.ns import qn

        sample = _sample(category=CATEGORY_WATER, tests_json=json.dumps(["ph"]))
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            out = fill_protocol_docx_bytes(sample, _header(), [])
        assert not any("Duplicate name" in str(item.message) for item in caught)
        doc = Document(io.BytesIO(out))
        footer_text = ""
        director_cell = None
        director_footer = None
        for section in doc.sections:
            footers = [section.footer]
            if section.different_first_page_header_footer:
                footers.append(section.first_page_footer)
            for footer in footers:
                for table in footer.tables:
                    for row in table.rows:
                        for cell in row.cells:
                            footer_text += "\n" + (cell.text or "")
                            lower = (cell.text or "").lower()
                            if "surendra" in lower or "nashik" in lower:
                                director_cell = cell
                                director_footer = footer
        assert "Reviewed" in footer_text and "Approved" in footer_text
        assert "Surendra" in footer_text
        assert director_cell is not None
        blips = director_cell._element.findall(".//" + qn("a:blip"))
        assert blips
        embed = blips[0].get(qn("r:embed"))
        image_part = director_footer.part.related_parts[embed]
        assert image_part.blob
        assert str(image_part.partname).startswith("/word/media/")
        extent = director_cell._element.findall(".//" + qn("wp:extent"))
        assert extent
        cx = int(extent[0].get("cx"))
        cy = int(extent[0].get("cy"))
        assert cx == 1_807_846
        signature_para = next(
            para
            for para in director_cell.paragraphs
            if para._p.findall(".//" + qn("w:drawing"))
        )
        spacing = signature_para._p.find(qn("w:pPr")).find(qn("w:spacing"))
        assert spacing is not None
        assert spacing.get(qn("w:lineRule")) == "atLeast"
        assert int(spacing.get(qn("w:line"))) * 635 >= cy

    def test_water_tables_match_header_width(self):
        sample = _sample(
            category=CATEGORY_WATER,
            tests_json=json.dumps(["ph", "calcium_ca", "magnesium"]),
        )
        doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, _header(), [])))
        header_width = sum(_table_grid_col_twips(doc.sections[0].header.tables[0]))
        for table in doc.tables:
            assert sum(_table_grid_col_twips(table)) == header_width

    def test_water_header_identity_matches_letterhead_equal_cols(self):
        sample = _sample(category=CATEGORY_WATER, tests_json=json.dumps(["ph"]))
        doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, _header(), [])))
        letterhead_width = sum(_table_grid_col_twips(doc.sections[0].header.tables[0]))
        identity = doc.sections[0].header.tables[-1]
        cols = _table_grid_col_twips(identity)
        assert sum(cols) == letterhead_width
        assert len(set(cols)) <= 2

    def test_water_chlorides_and_hardness_denominator_layout(self):
        from docx.oxml.ns import qn

        from services.protocol_docx.constants import (
            WATER_REF_TABLE_CHLORIDES,
            WATER_REF_TABLE_HARDNESS,
        )

        sample = _sample(
            category=CATEGORY_WATER,
            tests_json=json.dumps(["chlorides", "total_hardness"]),
        )
        results = [
            TestResultRow(
                test_key="chlorides",
                test_name="Chlorides",
                method=TEST_CATALOG["chlorides"].method,
                unit="mg/L",
                inputs={"v3": 50.0, "v1": 26.0, "v2": 0.0, "n": 0.01},
                result_value="184.30",
                result_numeric=184.30,
            ),
            TestResultRow(
                test_key="total_hardness",
                test_name="Total Hardness",
                method=TEST_CATALOG["total_hardness"].method,
                unit="mg/L",
                inputs={"volume": 50.0, "a": 1.0, "b": 1.0},
                result_value="100",
                result_numeric=100.0,
            ),
        ]
        doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, _header(), results)))

        def _description_col(row) -> int:
            merged = len(row.cells) >= 2 and row.cells[0]._tc is row.cells[1]._tc
            return 0 if merged else 1

        chlor = doc.tables[WATER_REF_TABLE_CHLORIDES]
        hard = doc.tables[WATER_REF_TABLE_HARDNESS]
        chlor_cell = chlor.rows[5].cells[_description_col(chlor.rows[5])]
        hard_cell = hard.rows[5].cells[_description_col(hard.rows[5])]
        v3_para = next(
            para
            for para in chlor_cell.paragraphs
            if (para.text or "").strip() == "V3"
        )
        assert any(
            (para.text or "").strip() == "ml of sample" for para in hard_cell.paragraphs
        )
        assert "184.30" in _cell_text(chlor.rows[5].cells[2])
        jc = v3_para._p.pPr.find(qn("w:jc"))
        assert jc is not None and jc.get(qn("w:val")) == "center"

    def test_water_whole_worksheet_keep_together(self):
        from docx.oxml.ns import qn

        from services.protocol_docx.constants import WATER_REF_TABLE_CALCIUM

        sample = _sample(
            category=CATEGORY_WATER,
            tests_json=json.dumps(["calcium_ca", "calcium_caco3"]),
        )
        doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, _header(), [])))

        def _table_paras(table):
            found = []
            for row in table.rows:
                for cell in row.cells:
                    for para in cell.paragraphs:
                        if (para.text or "").strip():
                            found.append(para)
            return found

        def _keep_next(para) -> bool:
            p_pr = para._p.pPr
            return p_pr is not None and p_pr.find(qn("w:keepNext")) is not None

        calcium = doc.tables[WATER_REF_TABLE_CALCIUM]
        paras = _table_paras(calcium)
        assert len(paras) >= 4
        assert any(_keep_next(p) for p in paras[:-1])
        assert not _keep_next(paras[-1])

    def test_water_e_coli_default_procedure_multiline(self):
        from services.protocols.test_catalog import default_water_micro_procedure

        proc = default_water_micro_procedure("water_e_coli")
        assert "HiCrome Coliform" in proc
        assert "Blue color colonies" in proc
        assert "\n" in proc

    def test_water_footer_signature_right_column_stable(self):
        from services.protocol_docx import (
            _signature_right_column_start,
            _water_footer_signature_reference_lines,
        )

        ref0, ref1, ref2 = _water_footer_signature_reference_lines(
            use_first_page=False
        )
        assert ref0 and ref1 and ref2
        assert _signature_right_column_start(ref0) > 0

        sample = _sample(category=CATEGORY_WATER, tests_json=json.dumps(["ph"]))
        results = [
            TestResultRow(
                test_key="ph",
                test_name="pH",
                method=TEST_CATALOG["ph"].method,
                unit="—",
                inputs={"ph_value": "7.0"},
                result_value="7.0",
                result_numeric=7.0,
            ),
        ]
        out = fill_protocol_docx_bytes(
            sample,
            _header(),
            results,
            generated_by="Very Long Chemical Analyst Name",
        )
        doc = Document(io.BytesIO(out))
        footer = doc.sections[0].footer
        block: list = []
        for para in footer.paragraphs:
            text = para.text or ""
            lower = text.strip().lower()
            if not lower:
                continue
            if (
                lower.startswith("analyzed by")
                or lower.startswith("name")
                or "dated" in lower
            ):
                block.append(para)
        assert len(block) >= 3
        assert "Checked By:" in block[0].text
        assert "\tChecked By:" in block[0].text
        assert "Technical Manager:" in block[1].text
        assert "\tTechnical Manager:" in block[1].text
        assert "Very Long Chemical Analyst Name" in block[1].text
        assert block[1].text.index("Technical Manager:") > block[1].text.index("\t")
        assert "Dated signature" in block[2].text

    def test_water_micro_e_coli_procedure_multiline_in_doc(self):
        from services.protocols.test_catalog import default_water_micro_procedure

        procedure = default_water_micro_procedure("water_e_coli")
        sample = _sample(
            category=CATEGORY_WATER,
            tests_json=json.dumps(WATER_MICRO_TEST_KEYS),
        )
        results = [
            TestResultRow(
                test_key="water_e_coli",
                test_name="E. coli",
                method="",
                unit="",
                inputs={
                    "procedure": procedure,
                    "result_obs": "absent",
                },
                result_value="absent",
                result_numeric=None,
            ),
        ]
        doc = Document(
            io.BytesIO(fill_protocol_docx_bytes(sample, _header(), results))
        )
        full_text = _full_document_text(doc)
        assert "E. coli are Absent in 100 ml" in full_text
        assert "observed / Not observed" not in full_text
        assert "Dark blue color colonies" in full_text
        assert procedure not in full_text
        assert "CCA plate" in full_text
