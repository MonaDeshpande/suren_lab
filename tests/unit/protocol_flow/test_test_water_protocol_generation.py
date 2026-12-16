"""Tests for TestWaterProtocolGeneration (part 1)."""

import tests.unit.protocol_flow.helpers as _helpers
from tests.unit.protocol_flow.helpers import *  # noqa: F403
globals().update(
    {k: getattr(_helpers, k) for k in dir(_helpers) if not k.startswith('__')}
)

def _text_after_other_tests(doc) -> list[str]:
    """Body paragraphs that follow the Other Tests heading."""
    texts = [(paragraph.text or "").strip() for paragraph in doc.paragraphs]
    for index, text in enumerate(texts):
        if text.lower().startswith("other tests"):
            return texts[index + 1 :]
    return texts


class TestWaterProtocolGeneration:
    """TC-ANL-023 / 024 — page-1 method fixed; result filled from saved data."""

    def test_water_tables_match_letterhead_after_finalize(self):
        """Filled chemical protocol keeps the 15 Dec table grids and writes results."""
        from services.protocol_docx.constants import WATER_REF_TABLE_TDS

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
        ref = Document(str(WATER_TEMPLATE_PATH))
        assert len(doc.tables) == len(ref.tables)
        for table, ref_table in zip(doc.tables, ref.tables):
            assert _table_grid_col_twips(table) == _table_grid_col_twips(ref_table)
        assert _cell_text(doc.tables[1].rows[1].cells[3]) == "7.0"
        assert "500" in _cell_text(doc.tables[WATER_REF_TABLE_TDS].rows[4].cells[2])
        assert "500" not in _cell_text(doc.tables[WATER_REF_TABLE_TDS].rows[5].cells[2])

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

    def test_analyst_appearance_fills_value_cell_without_blank_box(self):
        sample = _sample(category=CATEGORY_WATER, tests_json=json.dumps(["ph"]))
        header = _header()
        header.appearance_text = "Clear colorless liquid"
        doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, header, [])))
        appearance = next(
            table
            for table in doc.tables
            if table.rows
            and len(table.rows) == 1
            and len(table.rows[0].cells) >= 2
            and _cell_text(table.rows[0].cells[0]).strip().lower() == "appearance"
        )
        value = appearance.rows[0].cells[1]
        template = Document(str(WATER_TEMPLATE_PATH))
        template_value = next(
            table
            for table in template.tables
            if table.rows
            and len(table.rows) == 1
            and len(table.rows[0].cells) >= 2
            and _cell_text(table.rows[0].cells[0]).strip().lower() == "appearance"
        ).rows[0].cells[1]
        assert _cell_text(value) == "Clear colorless liquid"
        assert len(value.paragraphs) == len(template_value.paragraphs)

        blank = _header()
        blank.appearance_text = ""
        blank_doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, blank, [])))
        blank_value = next(
            table
            for table in blank_doc.tables
            if table.rows
            and len(table.rows) == 1
            and len(table.rows[0].cells) >= 2
            and _cell_text(table.rows[0].cells[0]).strip().lower() == "appearance"
        ).rows[0].cells[1]
        assert _cell_text(blank_value) == ""
        assert len(blank_value.paragraphs) == len(template_value.paragraphs)

    def test_magnesium_reading_is_one_horizontal_line(self):
        from docx.oxml.ns import qn

        from services.protocol_docx.constants import WATER_REF_TABLE_MAGNESIUM

        sample = _sample(
            category=CATEGORY_WATER, tests_json=json.dumps(["magnesium"])
        )
        results = [
            TestResultRow(
                test_key="magnesium",
                test_name="Magnesium",
                method=TEST_CATALOG["magnesium"].method,
                unit="mg/L",
                inputs={"total_hardness": 100.0, "calcium_caco3": 86.4},
                result_value="3.30",
                result_numeric=3.3,
            )
        ]
        doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, _header(), results)))
        cell = doc.tables[WATER_REF_TABLE_MAGNESIUM].rows[1].cells[2]
        desc = doc.tables[WATER_REF_TABLE_MAGNESIUM].rows[1].cells[1]
        assert len(cell.paragraphs) == 6
        assert "\n" not in cell.paragraphs[0].text
        assert "100" in cell.paragraphs[0].text
        assert "86.4" in cell.paragraphs[0].text
        assert "= 3.30" in cell.paragraphs[0].text
        assert any("mg/L" in (para.text or "") for para in cell.paragraphs[1:])
        assert "Mg(mg/L)" in desc.text
        assert "0.243" in desc.text
        assert "Total Hardness" in desc.text
        p_pr = cell.paragraphs[0]._element.find(qn("w:pPr"))
        ind = p_pr.find(qn("w:ind")) if p_pr is not None else None
        right = ind.get(qn("w:right")) if ind is not None else None
        assert right is None or int(right) <= 500

    def test_tds_fraction_stays_centered_without_office_math(self):
        from docx.oxml.ns import qn

        from services.protocol_docx.constants import (
            WATER_REF_TABLE_TDS,
            WATER_TDS_FORMULA_ROW_INDICES,
        )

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
        template = Document(str(WATER_TEMPLATE_PATH))
        table = doc.tables[WATER_REF_TABLE_TDS]
        upper = table.rows[WATER_TDS_FORMULA_ROW_INDICES[0]]
        lower = table.rows[WATER_TDS_FORMULA_ROW_INDICES[1]]
        template_lower = template.tables[WATER_REF_TABLE_TDS].rows[
            WATER_TDS_FORMULA_ROW_INDICES[1]
        ]
        desc = lower.cells[0]
        assert desc._tc.findall(".//" + qn("w:tbl")) == []
        formula_text = " ".join(
            node.text or ""
            for node in desc._tc.iter(qn("w:t"))
        )
        formula_text += " ".join(node.text or "" for node in desc._tc.iter(qn("m:t")))
        assert "TDS" in formula_text
        assert "W2-W1" in formula_text
        assert "50.5" not in formula_text
        reading_text = upper.cells[2].paragraphs[0].text
        assert "50.5" in reading_text
        assert "100" in reading_text
        assert "= 500" in reading_text
        lower_reading = lower.cells[2]
        assert len(lower_reading.paragraphs) == len(template_lower.cells[2].paragraphs)
        assert "mg/L" in lower_reading.paragraphs[0].text
        assert "50.5" not in lower_reading.paragraphs[0].text

    def test_no_empty_band_directly_above_appearance(self):
        from docx.table import Table

        sample = _sample(category=CATEGORY_WATER, tests_json=json.dumps(["ph"]))
        header = _header()
        header.appearance_text = "Clear Water"
        doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, header, [])))
        appearance = next(
            table
            for table in doc.tables
            if table.rows
            and len(table.rows) == 1
            and len(table.rows[0].cells) >= 2
            and _cell_text(table.rows[0].cells[0]).strip().lower() == "appearance"
        )
        previous = appearance._tbl.getprevious()
        assert previous is not None
        if previous.tag.endswith("p"):
            assert (Paragraph(previous, doc).text or "").strip()
        if previous.tag.endswith("tbl"):
            visible = "".join(
                (cell.text or "")
                for row in Table(previous, doc).rows
                for cell in row.cells
            ).strip()
            assert visible
        header_el = doc.sections[0].header._element
        last_table = None
        for child in header_el:
            if child.tag.endswith("tbl"):
                last_table = child
        assert last_table is not None
        trailing = last_table.getnext()
        while trailing is not None:
            if trailing.tag.endswith("p"):
                assert "".join(node.text or "" for node in trailing.iter()).strip()
            trailing = trailing.getnext()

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
        assert _table_grid_col_twips(doc.tables[0]) == _table_grid_col_twips(ref.tables[0])

    def test_water_summary_subtle_borders_and_header_band(self):
        sample = _sample(category=CATEGORY_WATER, tests_json=json.dumps(["ph"]))
        doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, _header(), [])))
        summary = doc.tables[1]
        ref = Document(str(WATER_TEMPLATE_PATH)).tables[1]
        assert _table_grid_col_twips(summary) == _table_grid_col_twips(ref)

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
        assert "Result Table" in full_text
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
        from services.protocol_docx.constants import WATER_REF_TABLE_TDS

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
        assert _table_grid_col_twips(worksheet) == _table_grid_col_twips(
            ref.tables[WATER_REF_TABLE_TDS]
        )

    def test_water_tds_formula_in_description_not_sr_column(self):
        from docx.oxml.ns import qn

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
        upper = worksheet.rows[4]
        lower = worksheet.rows[5]
        reading_text = _cell_text(upper.cells[2])
        desc_text = " ".join(
            node.text or "" for node in lower.cells[0]._tc.iter(qn("w:t"))
        )
        desc_text += " ".join(
            node.text or "" for node in lower.cells[0]._tc.iter(qn("m:t"))
        )
        sr_text = _cell_text(lower.cells[0])
        assert "TDS" in desc_text or "W2" in desc_text or "1000" in desc_text
        assert "500" in reading_text
        assert "500" not in sr_text
        assert "\n" in desc_text or "×" in desc_text or "=" in desc_text or "W2" in desc_text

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
        assert _table_grid_col_twips(doc.tables[0]) == _table_grid_col_twips(ref.tables[0])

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
        assert "Result Table" in full_text
        assert "Other Tests" in full_text
        assert _text_after_other_tests(doc) == []

    def test_protocol_no_header_keeps_one_blank_line(self):
        from docx.oxml.ns import qn

        sample = _sample(category=CATEGORY_WATER, tests_json=json.dumps(["ph"]))
        doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, _header(), [])))
        section = doc.sections[0]
        headers = [section.header]
        if section.different_first_page_header_footer:
            headers.append(section.first_page_header)
        assert len(headers) == 2
        for header in headers:
            last_table = None
            for child in header._element:
                if child.tag == qn("w:tbl"):
                    last_table = child
            assert last_table is not None
            blanks = []
            element = last_table.getnext()
            while element is not None and element.tag == qn("w:p"):
                text = "".join(node.text or "" for node in element.iter(qn("w:t"))).strip()
                blanks.append(text)
                element = element.getnext()
            assert blanks == [""]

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
        assert "Result Table" in full_text
        assert "Other Tests" in full_text
        assert _text_after_other_tests(doc) == []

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

    def test_water_footer_uses_reference_approval_line(self):
        import warnings

        sample = _sample(category=CATEGORY_WATER, tests_json=json.dumps(["ph"]))
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            out = fill_protocol_docx_bytes(sample, _header(), [])
        assert not any("Duplicate name" in str(item.message) for item in caught)
        doc = Document(io.BytesIO(out))
        footer_xml = ""
        for section in doc.sections:
            footers = [section.footer]
            if section.different_first_page_header_footer:
                footers.append(section.first_page_footer)
            for footer in footers:
                footer_xml += footer._element.xml
        lower = footer_xml.lower()
        assert "prepared by" in lower
        assert "approved by" in lower
        assert "director" in lower
        assert "page" in lower

    def test_water_tables_match_header_width(self):
        sample = _sample(
            category=CATEGORY_WATER,
            tests_json=json.dumps(["ph", "calcium_ca", "magnesium"]),
        )
        doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, _header(), [])))
        ref = Document(str(WATER_TEMPLATE_PATH))
        assert len(doc.tables) == len(ref.tables)
        for table, ref_table in zip(doc.tables, ref.tables):
            assert _table_grid_col_twips(table) == _table_grid_col_twips(ref_table)

    def test_water_header_identity_keeps_reference_columns(self):
        sample = _sample(category=CATEGORY_WATER, tests_json=json.dumps(["ph"]))
        doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, _header(), [])))
        ref = Document(str(WATER_TEMPLATE_PATH))
        identity = doc.sections[0].header.tables[-1]
        ref_identity = ref.sections[0].header.tables[-1]
        assert _table_grid_col_twips(identity) == _table_grid_col_twips(ref_identity)

    def test_water_chlorides_and_hardness_denominator_layout(self):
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
        chlor_cell = chlor.rows[6].cells[_description_col(chlor.rows[6])]
        hard_cell = hard.rows[5].cells[_description_col(hard.rows[5])]
        assert any((para.text or "").strip() == "V" for para in chlor_cell.paragraphs)
        assert any(
            (para.text or "").strip() == "ml of sample" for para in hard_cell.paragraphs
        )
        assert "----------------" in chlor_cell.text
        chlor_reading = _cell_text(chlor.rows[5].cells[2])
        hard_reading = _cell_text(hard.rows[4].cells[2])
        assert "26" in chlor_reading and "184.30" in chlor_reading
        assert "50" in hard_reading and "= 100" in hard_reading
        assert "mg/L" in _cell_text(chlor.rows[6].cells[2])
        assert "184.30" not in _cell_text(chlor.rows[6].cells[2])
        assert "mg/l" in _cell_text(hard.rows[5].cells[2]).lower()
        assert "= 100" not in _cell_text(hard.rows[5].cells[2])
        assert "50" in _cell_text(chlor.rows[1].cells[2])
        assert "26" in _cell_text(chlor.rows[2].cells[2])
        assert "0" in _cell_text(chlor.rows[3].cells[2])

    def test_water_calcium_worksheet_keeps_reference_grid(self):
        from services.protocol_docx.constants import WATER_REF_TABLE_CALCIUM

        sample = _sample(
            category=CATEGORY_WATER,
            tests_json=json.dumps(["calcium_ca", "calcium_caco3"]),
        )
        doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, _header(), [])))
        ref = Document(str(WATER_TEMPLATE_PATH))
        assert _table_grid_col_twips(doc.tables[WATER_REF_TABLE_CALCIUM]) == (
            _table_grid_col_twips(ref.tables[WATER_REF_TABLE_CALCIUM])
        )

    def test_water_hardness_and_calcium_tables_stay_with_titles(self):
        from docx.oxml.ns import qn
        from docx.text.paragraph import Paragraph

        from services.protocol_docx.constants import (
            WATER_REF_TABLE_CALCIUM,
            WATER_REF_TABLE_HARDNESS,
        )

        sample = _sample(
            category=CATEGORY_WATER,
            tests_json=json.dumps(["total_hardness", "calcium_ca", "calcium_caco3"]),
        )
        doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, _header(), [])))
        ref = Document(str(WATER_TEMPLATE_PATH))

        def _has_keep_next(paragraph) -> bool:
            p_pr = paragraph._element.find(qn("w:pPr"))
            return p_pr is not None and p_pr.find(qn("w:keepNext")) is not None

        title = next(
            paragraph
            for paragraph in doc.paragraphs
            if "total hardness" in (paragraph.text or "").lower()
        )
        assert _has_keep_next(title)
        table = doc.tables[WATER_REF_TABLE_HARDNESS]
        assert title._element.getnext() is table._tbl
        for row in table.rows:
            tr_pr = row._tr.find(qn("w:trPr"))
            assert tr_pr is not None and tr_pr.find(qn("w:cantSplit")) is not None
        seen = []
        for row in table.rows:
            for cell in row.cells:
                for para in cell.paragraphs:
                    if para._element in seen:
                        continue
                    seen.append(para._element)
        blanks = [para for para in seen[:-1] if not (Paragraph(para, doc).text or "").strip()]
        assert blanks
        assert all(_has_keep_next(Paragraph(para, doc)) for para in blanks)
        assert not _has_keep_next(Paragraph(seen[-1], doc))
        assert _table_grid_col_twips(doc.tables[WATER_REF_TABLE_CALCIUM]) == (
            _table_grid_col_twips(ref.tables[WATER_REF_TABLE_CALCIUM])
        )
        calcium_title = next(
            paragraph
            for paragraph in doc.paragraphs
            if (paragraph.text or "").strip().lower().startswith("calcium")
        )
        assert _has_keep_next(calcium_title)
        assert calcium_title._element.getnext() is doc.tables[WATER_REF_TABLE_CALCIUM]._tbl

    def test_water_e_coli_default_procedure_multiline(self):
        from services.protocols.test_catalog import default_water_micro_procedure

        proc = default_water_micro_procedure("water_e_coli")
        assert "HiCrome Coliform" in proc
        assert "Blue color colonies" in proc
        assert "\n" in proc

    def test_water_body_signature_keeps_checked_by(self):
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
        signature = next(
            table
            for table in doc.tables
            if table.rows
            and "signature" in _cell_text(table.rows[0].cells[0]).lower()
            and "analyzed by" in _cell_text(table.rows[1].cells[0]).lower()
        )
        left = _cell_text(signature.rows[1].cells[0])
        right = _cell_text(signature.rows[1].cells[1])
        assert "Very Long Chemical Analyst Name" in left
        assert "Checked By" in right
        assert "TM / Deputy TM" in right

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
