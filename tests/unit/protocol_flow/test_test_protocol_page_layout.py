"""Tests for TestProtocolPageLayout (part 1)."""

import tests.unit.protocol_flow.helpers as _helpers
from tests.unit.protocol_flow.helpers import *  # noqa: F403
globals().update(
    {k: getattr(_helpers, k) for k in dir(_helpers) if not k.startswith('__')}
)

class TestProtocolPageLayout:
    """Page 1 = result summary only; page 2+ = observation worksheets."""

    def _fssai_panel_results(self) -> list[TestResultRow]:
        return [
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

    def test_food_fssai_has_observation_heading_and_page_break(self):
        sample = _sample(tests_json=json.dumps(["moisture"]))
        out = fill_protocol_docx_bytes(sample, _header(), self._fssai_panel_results())
        doc = Document(io.BytesIO(out))
        assert _observation_heading_index(doc) is not None
        assert _document_has_page_break(doc)
        assert _page_break_before_observation(doc)

    def test_food_fssai_summary_headers_match_reference(self):
        sample = _sample(tests_json=json.dumps(["moisture"]))
        out = fill_protocol_docx_bytes(sample, _header(), self._fssai_panel_results())
        doc = Document(io.BytesIO(out))
        summary_idx = _summary_table_index(doc)
        assert summary_idx is not None
        headers = [_cell_text(cell) for cell in doc.tables[summary_idx].rows[0].cells]
        assert headers[:5] == list(SUMMARY_HEADER_LABELS)

    def test_food_fssai_margins_match_reference(self):
        sample = _sample(tests_json=json.dumps(["moisture"]))
        out = fill_protocol_docx_bytes(sample, _header(), self._fssai_panel_results())
        doc = Document(io.BytesIO(out))
        section = doc.sections[0]
        assert section.left_margin == Inches(1)
        assert section.right_margin == Inches(1)
        assert section.top_margin == Inches(1)
        assert section.bottom_margin == Inches(1)

    def test_food_fssai_worksheet_starts_after_summary_block(self):
        sample = _sample(tests_json=json.dumps(["moisture"]))
        out = fill_protocol_docx_bytes(sample, _header(), self._fssai_panel_results())
        doc = Document(io.BytesIO(out))
        summary_body_idx = _body_index_after_summary(doc)
        worksheet_body_idx = _first_worksheet_body_index(doc)
        obs_body_idx = next(
            (
                idx
                for idx, child in enumerate(doc.element.body)
                if child.tag.endswith("p")
                and "observation table"
                in next(
                    (p.text or "").lower()
                    for p in doc.paragraphs
                    if p._element is child
                )
            ),
            None,
        )
        assert summary_body_idx is not None
        assert worksheet_body_idx is not None
        assert summary_body_idx < worksheet_body_idx

    @pytest.mark.skipif(
        not NUTRITION_TEMPLATE_PATH.exists(), reason="Nutrition template missing"
    )
    def test_nutrition_page_break_before_observation(self):
        sample = _sample(
            tests_json=json.dumps(["moisture"]),
            package_type="basic_nutrition",
        )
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
        assert _observation_heading_index(doc) is not None
        assert _page_break_before_observation(doc)

    @pytest.mark.skipif(not WATER_TEMPLATE_PATH.exists(), reason="Water template missing")
    def test_water_page_break_and_footer(self):
        sample = _sample(category=CATEGORY_WATER, tests_json=json.dumps(["ph"]))
        results = [
            TestResultRow(
                test_key="ph",
                test_name="pH",
                method=TEST_CATALOG["ph"].method,
                unit="—",
                inputs={"ph_reading": "7.0"},
                result_value="7.0",
                result_numeric=7.0,
            )
        ]
        out = fill_protocol_docx_bytes(sample, _header(), results)
        doc = Document(io.BytesIO(out))
        assert _observation_heading_index(doc) is not None
        footer = _footer_text(doc)
        assert "Surendra" in footer
        assert "Reviewed" in footer and "Approved" in footer
        ref_sec = Document(str(WATER_TEMPLATE_PATH)).sections[0]
        section = doc.sections[0]
        assert section.left_margin == ref_sec.left_margin
        assert section.right_margin == ref_sec.right_margin

    def test_food_fssai_reference_page1_sample_table(self):
        sample = _sample(tests_json=json.dumps(["moisture"]))
        out = fill_protocol_docx_bytes(sample, _header(), self._fssai_panel_results())
        doc = Document(io.BytesIO(out))
        canonical_width, canonical_ind = _canonical_worksheet_outer_frame()
        t0 = doc.tables[0]
        assert len(t0.rows) == 3
        assert _cell_text(t0.rows[0].cells[0]).startswith("Sample Name")
        assert _cell_text(t0.rows[2].cells[0]).startswith("Sample Issued to")
        assert _cell_text(t0.rows[2].cells[2]).startswith("Sample Issued by")
        assert _cell_text(doc.tables[1].rows[0].cells[0]).startswith("Sr")
        assert _table_tbl_ind(t0) == canonical_ind
        assert _table_grid_sum_twips(t0) == canonical_width
        tbl_pr = t0._tbl.tblPr
        assert tbl_pr is None or tbl_pr.find(qn("w:tblpPr")) is None

    def test_repeating_section_letterhead_has_logo(self):
        sample = _sample(tests_json=json.dumps(["moisture"]))
        out = fill_protocol_docx_bytes(sample, _header(), self._fssai_panel_results())
        doc = Document(io.BytesIO(out))
        if PROTOCOL_HEADER_FOOTER_PATH.exists():
            assert _header_has_logo(doc)
            assert "Protocol No" not in _header_text(doc)
            assert "P-001" not in _header_text(doc)
        else:
            hdr_tables = doc.sections[0].header.tables
            assert hdr_tables
            hdr_text = _cell_text(hdr_tables[0].rows[0].cells[0])
            assert "Protocol No" in hdr_text
            assert _cell_text(hdr_tables[0].rows[0].cells[1]) == "P-001"

    def test_appearance_worksheet_filled(self):
        sample = _sample(tests_json=json.dumps(["appearance", "moisture"]))
        results = [
            TestResultRow(
                test_key="appearance",
                test_name="Appearance",
                method="",
                unit="",
                inputs={},
                result_value="Red Colored Viscous",
                result_numeric=None,
            ),
            *self._fssai_panel_results(),
        ]
        out = fill_protocol_docx_bytes(sample, _header(), results)
        doc = Document(io.BytesIO(out))
        app_table = _appearance_table(doc)
        assert app_table is not None
        assert "Red Colored Viscous" in _cell_text(app_table.rows[0].cells[0])

    def test_bare_unit_placeholders_cleared(self):
        sample = _sample(tests_json=json.dumps(["moisture"]))
        out = fill_protocol_docx_bytes(sample, _header(), self._fssai_panel_results())
        doc = Document(io.BytesIO(out))
        table = _worksheet_table_with_text(doc, "stainless steel dish")
        assert table is not None
        for row in table.rows[1:]:
            desc = _cell_text(row.cells[0])
            if "After drying" in desc and "W2" not in desc:
                joined = " ".join(_cell_text(c) for c in row.cells[1:])
                assert joined.strip() not in ("g", "g g")
                break
        else:
            pytest.fail("Expected unfilled After drying row in moisture worksheet")

    def test_worksheet_section_numbering_sequential(self):
        sample = _sample(tests_json=json.dumps(["appearance", "moisture"]))
        results = [
            TestResultRow(
                test_key="appearance",
                test_name="Appearance",
                method="",
                unit="",
                inputs={},
                result_value="Normal",
                result_numeric=None,
            ),
            *self._fssai_panel_results(),
        ]
        out = fill_protocol_docx_bytes(sample, _header(), results)
        doc = Document(io.BytesIO(out))
        section_titles: list[str] = []
        seen_obs = False
        for child in doc.element.body:
            if child.tag.endswith("p"):
                text = next(
                    (p.text or "").strip()
                    for p in doc.paragraphs
                    if p._element is child
                )
                if not text:
                    continue
                if "observation table" in text.lower():
                    seen_obs = True
                    continue
                if not seen_obs or text == "Result Table:":
                    continue
                first_line = text.split("\n", 1)[0].strip()
                if first_line.endswith(":"):
                    section_titles.append(first_line)
            elif child.tag.endswith("tbl") and seen_obs:
                table = next(t for t in doc.tables if t._tbl is child)
                if (
                    len(table.rows) == 1
                    and len(table.rows[0].cells) == 1
                    and "appearance" in _cell_text(table.rows[0].cells[0]).lower()
                ):
                    section_titles.append(
                        _cell_text(table.rows[0].cells[0]).split("\n")[0]
                    )
        assert section_titles[0].startswith("1.")
        assert any(
            title.startswith("2.") and "MOISTURE" in title.upper()
            for title in section_titles
        )

    @pytest.mark.skipif(
        not NUTRITION_TEMPLATE_PATH.exists(), reason="Nutrition template missing"
    )
    def test_food_fssai_table_grids_fit_nutrition_house_style(self):
        """Food (FSSAI panel) protocols must not overflow after Nutrition margins."""
        sample = _sample(
            tests_json=json.dumps(["appearance", "moisture", "sulphated_ash"]),
            package_type="fssai",
            sample_name="Sauce",
            lab_code="GLG/26/555",
        )
        results = [
            TestResultRow(
                test_key="appearance",
                test_name="Appearance",
                method="",
                unit="",
                inputs={},
                result_value="Red Colored Viscous",
                result_numeric=None,
            ),
            TestResultRow(
                test_key="moisture",
                test_name="Moisture",
                method=TEST_CATALOG["moisture"].method,
                unit="%",
                inputs={"w1": 73.7923, "w": 5.0677, "w2": 73.6292},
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

        ref = Document(str(NUTRITION_TEMPLATE_PATH))
        ref_summary_grid = _table_grid_col_inches(ref.tables[1])
        ref_max_width = sum(ref_summary_grid)
        canonical_width, _ = _canonical_worksheet_outer_frame()
        canonical_max_width = canonical_width / 1440
        food_overflow_threshold = 7.2

        summary_idx = _summary_table_index(doc)
        assert summary_idx is not None
        summary = doc.tables[summary_idx]
        assert sum(_table_grid_col_inches(summary)) == canonical_max_width
        assert sum(_table_grid_col_inches(summary)) <= ref_max_width + 0.1
        assert sum(_table_grid_col_inches(summary)) < food_overflow_threshold

        for table in doc.tables:
            grid_sum = sum(_table_grid_col_inches(table))
            if grid_sum <= 0:
                continue
            assert grid_sum == canonical_max_width, (
                f"table grid {grid_sum:.2f}in != canonical {canonical_max_width:.2f}in"
            )

        for table in doc.sections[0].header.tables:
            grid_sum = sum(_table_grid_col_inches(table))
            if grid_sum > 0:
                if PROTOCOL_HEADER_FOOTER_PATH.exists():
                    ref_hdr = Document(str(PROTOCOL_HEADER_FOOTER_PATH)).sections[0].header
                    if ref_hdr.tables:
                        ref_hdr_width = sum(_table_grid_col_inches(ref_hdr.tables[0]))
                        assert abs(grid_sum - ref_hdr_width) < 0.05
                        continue
                assert grid_sum <= ref_max_width + 0.05

    @pytest.mark.skipif(
        not NUTRITION_TEMPLATE_PATH.exists(), reason="Nutrition template missing"
    )
    def test_food_fssai_table_indents_match_nutrition_reference(self):
        sample = _sample(
            tests_json=json.dumps(["appearance", "moisture"]),
            package_type="fssai",
            sample_name="Sauce",
        )
        results = [
            TestResultRow(
                test_key="appearance",
                test_name="Appearance",
                method="",
                unit="",
                inputs={},
                result_value="Red Colored Viscous",
                result_numeric=None,
            ),
            TestResultRow(
                test_key="moisture",
                test_name="Moisture",
                method=TEST_CATALOG["moisture"].method,
                unit="%",
                inputs={"w1": 73.7923, "w": 5.0677, "w2": 73.6292},
                result_value="3.22",
                result_numeric=3.22,
            ),
        ]
        out = fill_protocol_docx_bytes(sample, _header(), results)
        doc = Document(io.BytesIO(out))
        canonical_width, canonical_ind = _canonical_worksheet_outer_frame()

        summary_idx = _summary_table_index(doc)
        assert summary_idx is not None
        assert _table_tbl_ind(doc.tables[summary_idx]) == canonical_ind

        worksheet = _worksheet_table_with_text(doc, "stainless steel dish")
        assert worksheet is not None
        assert _table_tbl_ind(worksheet) == canonical_ind

        assert _table_tbl_ind(doc.tables[0]) == canonical_ind
        assert _table_grid_sum_twips(doc.tables[0]) == canonical_width

    @pytest.mark.skipif(
        not NUTRITION_TEMPLATE_PATH.exists(), reason="Nutrition template missing"
    )
    def test_food_fssai_no_spacer_run_before_observation(self):
        sample = _sample(
            tests_json=json.dumps(["moisture"]),
            package_type="fssai",
        )
        out = fill_protocol_docx_bytes(sample, _header(), self._fssai_panel_results())
        doc = Document(io.BytesIO(out))
        assert _empty_paragraphs_between_summary_and_observation(doc) <= 1

    @pytest.mark.skipif(
        not NUTRITION_TEMPLATE_PATH.exists(), reason="Nutrition template missing"
    )
    def test_basic_nutrition_five_test_summary_and_tail_signatures(self):
        keys = ["moisture", "total_fat", "protein", "carbohydrate", "calories"]
        sample = _sample(
            tests_json=json.dumps(keys),
            package_type="basic_nutrition",
        )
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
                test_key="total_fat",
                test_name=TEST_CATALOG["total_fat"].name,
                method=TEST_CATALOG["total_fat"].method,
                unit="%",
                inputs={"w1": 1.0, "w2": 1.1, "w": 5.0},
                result_value="2.0",
                result_numeric=2.0,
            ),
            TestResultRow(
                test_key="protein",
                test_name=TEST_CATALOG["protein"].name,
                method=TEST_CATALOG["protein"].method,
                unit="%",
                inputs={"blank_br": 10.0, "sample_br": 8.0, "wt": 1.0, "normality": 0.1},
                result_value="5.0",
                result_numeric=5.0,
            ),
            TestResultRow(
                test_key="carbohydrate",
                test_name=TEST_CATALOG["carbohydrate"].name,
                method=TEST_CATALOG["carbohydrate"].method,
                unit="%",
                inputs={},
                result_value="88.0",
                result_numeric=88.0,
            ),
            TestResultRow(
                test_key="calories",
                test_name=TEST_CATALOG["calories"].name,
                method=TEST_CATALOG["calories"].method,
                unit="Kcal/100g",
                inputs={},
                result_value="380",
                result_numeric=380.0,
            ),
        ]
        out = fill_protocol_docx_bytes(sample, _header(), results)
        doc = Document(io.BytesIO(out))
        summary_idx = _summary_table_index(doc)
        assert summary_idx is not None
        data_rows = doc.tables[summary_idx].rows[1:]
        assert len(data_rows) >= 5
        summary_names = " ".join(_cell_text(row.cells[1]) for row in data_rows).lower()
        for fragment in ("moisture", "protein", "carbohydrate", "energy", "fat"):
            assert fragment in summary_names
        footer = _footer_text(doc)
        assert "Surendra" in footer
        assert "Approved" in footer
        assert _trailing_body_is_signature_block(doc)
        full = _full_document_text(doc)
        protein_pos = full.lower().find("total protein")
        analysed_pos = full.lower().rfind("analysed by")
        assert protein_pos >= 0 and analysed_pos > protein_pos
        protein_title = None
        for para in doc.paragraphs:
            first = (para.text or "").split("\n", 1)[0].strip().lower()
            if "total protein" in first and first[0:1].isdigit():
                protein_title = para
                break
        assert protein_title is not None
        assert _paragraph_has_keep_lines(protein_title)

    @pytest.mark.skipif(
        not NUTRITION_TEMPLATE_PATH.exists(), reason="Nutrition template missing"
    )
    def test_food_no_page_break_before_second_worksheet(self):
        sample = _sample(
            tests_json=json.dumps(["appearance", "moisture", "total_ash"]),
            package_type="fssai",
        )
        results = [
            TestResultRow(
                test_key="appearance",
                test_name="Appearance",
                method="",
                unit="",
                inputs={},
                result_value="Brown",
                result_numeric=None,
            ),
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
                test_key="total_ash",
                test_name=TEST_CATALOG["total_ash"].name,
                method=TEST_CATALOG["total_ash"].method,
                unit="%",
                inputs={"w1": 10.0, "w": 5.0, "w2": 10.5},
                result_value="10.0",
                result_numeric=10.0,
            ),
        ]
        doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, _header(), results)))
        moisture_table = _worksheet_table_with_text(doc, "stainless steel dish")
        assert moisture_table is not None
        prev = moisture_table._tbl.getprevious()
        while prev is not None and not prev.tag.endswith("p"):
            prev = prev.getprevious()
        if prev is not None and prev.tag.endswith("p"):
            para = Paragraph(prev, doc)
            text = (para.text or "").strip()
            if text and OBSERVATION_TABLE_HEADING.lower() not in text.lower():
                assert not _paragraph_has_page_break_before(para)
        for row in moisture_table.rows:
            assert _row_has_cant_split(row)

    @pytest.mark.skipif(
        not NUTRITION_TEMPLATE_PATH.exists(), reason="Nutrition template missing"
    )
    def test_food_fssai_multi_test_no_consecutive_page_break_only_paragraphs(self):
        """Prune + layout must not leave double page-break paragraphs."""
        keys = [
            "appearance",
            "moisture",
            "total_ash",
            "acid_insoluble_ash",
            "sucrose",
        ]
        sample = _sample(tests_json=json.dumps(keys), package_type="fssai")
        results = [
            TestResultRow(
                test_key="appearance",
                test_name="Appearance",
                method="",
                unit="",
                inputs={},
                result_value="Brown",
                result_numeric=None,
            ),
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
                test_key="total_ash",
                test_name=TEST_CATALOG["total_ash"].name,
                method=TEST_CATALOG["total_ash"].method,
                unit="%",
                inputs={"w1": 10.0, "w": 5.0, "w2": 10.5},
                result_value="10.0",
                result_numeric=10.0,
            ),
            TestResultRow(
                test_key="acid_insoluble_ash",
                test_name=TEST_CATALOG["acid_insoluble_ash"].name,
                method=TEST_CATALOG["acid_insoluble_ash"].method,
                unit="%",
                inputs={"w1": 10.0, "w": 5.0, "w2": 10.1},
                result_value="2.0",
                result_numeric=2.0,
            ),
            TestResultRow(
                test_key="sucrose",
                test_name=TEST_CATALOG["sucrose"].name,
                method=TEST_CATALOG["sucrose"].method,
                unit="%",
                inputs={"reading": "95.0"},
                result_value="95.0",
                result_numeric=95.0,
            ),
        ]
        out = fill_protocol_docx_bytes(sample, _header(), results)
        doc = Document(io.BytesIO(out))
        assert _consecutive_page_break_only_pairs(doc) == 0

    @pytest.mark.skipif(
        not NUTRITION_TEMPLATE_PATH.exists(), reason="Nutrition template missing"
    )
    def test_food_section_title_has_no_leading_spacer(self):
        sample = _sample(
            tests_json=json.dumps(["moisture", "acid_insoluble_ash"]),
            package_type="fssai",
        )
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
                test_key="acid_insoluble_ash",
                test_name=TEST_CATALOG["acid_insoluble_ash"].name,
                method=TEST_CATALOG["acid_insoluble_ash"].method,
                unit="%",
                inputs={"w1": 10.0, "w": 5.0, "w2": 10.1},
                result_value="2.0",
                result_numeric=2.0,
            ),
        ]
        doc = Document(io.BytesIO(fill_protocol_docx_bytes(sample, _header(), results)))
        title = None
        for paragraph in doc.paragraphs:
            if "ash insoluble" in (paragraph.text or "").lower():
                title = paragraph
                break
        assert title is not None
        spacing = _paragraph_spacing_attrs(title)
        assert spacing.get("before") == "0"
        assert spacing.get("line") == "240"
        prev = title._element.getprevious()
        assert prev is not None and prev.tag.endswith("p")
        assert not (Paragraph(prev, doc).text or "").strip()
        before_blank = prev.getprevious()
        assert before_blank is not None
        if before_blank.tag.endswith("p"):
            assert (Paragraph(before_blank, doc).text or "").strip()
        compat = doc.settings.element.find(qn("w:compat"))
        assert compat is not None
        flag = compat.find(qn("w:suppressSpacingAtTopOfPage"))
        assert flag is not None
        assert (flag.get(qn("w:val")) or "true").lower() in ("true", "1", "on")
