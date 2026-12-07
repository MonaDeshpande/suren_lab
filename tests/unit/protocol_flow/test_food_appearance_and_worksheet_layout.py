"""Food (unified FSSAI template): appearance box and worksheet layout regressions."""

import tests.unit.protocol_flow.helpers as _helpers
from tests.unit.protocol_flow.helpers import *  # noqa: F403

globals().update(
    {k: getattr(_helpers, k) for k in dir(_helpers) if not k.startswith("__")}
)


class TestFoodAppearanceAndWorksheetLayout:
    """Layout: appearance table, headers, alignment, unsplit worksheets (any food sample name)."""

    def _food_layout_results(self) -> list[TestResultRow]:
        return [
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
                inputs={
                    "empty_dish": 68.7246,
                    "w1": 73.7923,
                    "w": 5.0677,
                    "w2": 73.6292,
                },
                result_value="3.22",
                result_numeric=3.22,
            ),
            TestResultRow(
                test_key="sulphated_ash",
                test_name="Sulphated ash on dry basis",
                method=TEST_CATALOG["sulphated_ash"].method,
                unit="%",
                inputs={
                    "w1": 43.0958,
                    "w": 5.0854,
                    "w2": 45.114,
                },
                result_value="41.01",
                result_numeric=41.01,
            ),
        ]

    def _filled_food_layout_doc(self) -> Document:
        sample = _sample(
            sample_name="Sauce",
            lab_code="GLG/26/555",
            tests_json=json.dumps(["appearance", "moisture", "sulphated_ash"]),
            package_type="fssai",
            parameters="FSSAI",
        )
        out = fill_protocol_docx_bytes(
            sample,
            _header(),
            self._food_layout_results(),
        )
        return Document(io.BytesIO(out))

    def test_appearance_stays_bordered_table(self):
        doc = self._filled_food_layout_doc()
        app_table = _appearance_table(doc)
        assert app_table is not None
        assert "Red Colored Viscous" in _cell_text(app_table.rows[0].cells[0])
        for paragraph in doc.paragraphs:
            if "red colored viscous" in (paragraph.text or "").lower():
                pytest.fail("Appearance promoted to body paragraph")

    def test_moisture_worksheet_third_header_is_readings(self):
        doc = self._filled_food_layout_doc()
        moisture = _worksheet_table_with_text(doc, "stainless steel dish")
        assert moisture is not None
        third_hdr = _cell_text(moisture.rows[0].cells[2])
        assert third_hdr == "Readings"

    def test_summary_and_worksheet_borders(self):
        doc = self._filled_food_layout_doc()
        _assert_no_double_section_numbers(doc)
        summary = _find_summary_table(doc)
        assert summary is not None
        assert _table_has_borders(summary)
        moisture = _worksheet_table_with_text(doc, "stainless steel dish")
        assert moisture is not None
        assert _table_has_borders(moisture)

    def test_worksheet_rows_have_cant_split(self):
        doc = self._filled_food_layout_doc()
        moisture = _worksheet_table_with_text(doc, "stainless steel dish")
        assert moisture is not None
        assert all(_row_has_cant_split(row) for row in moisture.rows)

    def test_worksheet_section_title_has_keep_next(self):
        doc = self._filled_food_layout_doc()
        moisture = _worksheet_table_with_text(doc, "stainless steel dish")
        assert moisture is not None
        prev = moisture._tbl.getprevious()
        assert prev is not None and prev.tag.endswith("p")
        para = Paragraph(prev, doc)
        assert "MOISTURE" in (para.text or "").upper()
        assert _paragraph_has_keep_next(para)

    def test_footer_table_matches_reference_not_worksheet_width(self):
        doc = self._filled_food_layout_doc()
        canonical_width, canonical_ind = _canonical_worksheet_outer_frame()
        sample = doc.tables[0]
        footer = doc.sections[0].footer.tables[0]
        from services.protocol_docx import _protocol_layout_reference_path

        ref = Document(str(_protocol_layout_reference_path())).sections[0].footer.tables[0]
        assert _table_tbl_ind(sample) == canonical_ind
        assert _table_grid_sum_twips(sample) == canonical_width
        assert _table_grid_sum_twips(footer) == _table_grid_sum_twips(ref)
        assert _table_tbl_w(footer) == _table_tbl_w(ref)

    def test_section_header_uses_protocol_letterhead(self):
        doc = self._filled_food_layout_doc()
        if not PROTOCOL_HEADER_FOOTER_PATH.exists():
            pytest.skip("protocol.docx letterhead reference missing")
        assert _header_has_logo(doc)
        assert "SURENDRA" in _header_text(doc).upper()
        assert "Protocol No" not in _header_text(doc)
        assert "P-001" not in _header_text(doc)

    def test_page1_sample_table_shows_issued_to_and_issued_by(self):
        doc = self._filled_food_layout_doc()
        info = doc.tables[0]
        texts = [_cell_text(cell) for row in info.rows for cell in row.cells]
        assert "Sample Issued to" in texts
        assert "Analyst A" in texts
        assert "Sample Issued by" in texts
        assert "Reception" in texts
        if PROTOCOL_HEADER_FOOTER_PATH.exists():
            assert "Protocol No" not in _header_text(doc)

    def test_all_outer_boxes_share_width_and_indent(self):
        doc = self._filled_food_layout_doc()
        canonical_width, canonical_ind = _canonical_worksheet_outer_frame()
        outer_tables = [doc.tables[0], doc.tables[1], _appearance_table(doc)]
        outer_tables.extend(
            t
            for t in doc.tables
            if "description" in _cell_text(t.rows[0].cells[0]).lower()
        )
        if not PROTOCOL_HEADER_FOOTER_PATH.exists():
            outer_tables.append(doc.sections[0].header.tables[0])

        for table in outer_tables:
            assert table is not None
            assert _table_tbl_ind(table) == canonical_ind
            assert _table_grid_sum_twips(table) == canonical_width
            assert _table_outer_right_edge_twips(table) == int(canonical_ind[0]) + canonical_width

    def test_appearance_value_on_single_line(self):
        doc = self._filled_food_layout_doc()
        app_table = _appearance_table(doc)
        assert app_table is not None
        text = _cell_text(app_table.rows[0].cells[0])
        assert "APPEARANCE:" in text.upper()
        assert "Red Colored Viscous" in text
        assert "\n" not in text.strip()

    def test_blank_line_before_result_table(self):
        doc = self._filled_food_layout_doc()
        assert _has_blank_line_before_result_table(doc)

    def test_result_table_title_uses_cambria_bold_13pt(self):
        doc = self._filled_food_layout_doc()
        for paragraph in doc.paragraphs:
            if (paragraph.text or "").strip() == "Result Table:":
                assert paragraph.text == "Result Table:"
                name, size, bold = _paragraph_run_font(paragraph)
                assert name == "Cambria"
                assert size == "26"
                assert bold
                return
        pytest.fail("Result Table: paragraph not found")

    def test_result_table_header_row_bold_11pt(self):
        doc = self._filled_food_layout_doc()
        summary = doc.tables[1]
        for cell in summary.rows[0].cells:
            name, size, bold = _cell_run_font(cell)
            assert name == "Cambria"
            assert size == "22"
            assert bold

    def test_result_table_data_cells_all_10pt(self):
        doc = self._filled_food_layout_doc()
        summary = doc.tables[1]
        for row in summary.rows[1:]:
            for cell in row.cells:
                name, size, bold = _cell_run_font(cell)
                if name is None and size is None:
                    continue
                assert name == "Cambria"
                assert size == "20"
                assert not bold

    def test_worksheet_data_cells_all_10pt(self):
        doc = self._filled_food_layout_doc()
        moisture = _worksheet_table_with_text(doc, "stainless steel dish")
        assert moisture is not None
        desc_cell = moisture.rows[1].cells[0]
        reading_cell = moisture.rows[1].cells[1]
        for cell in (desc_cell, reading_cell):
            name, size, bold = _cell_run_font(cell)
            assert name == "Cambria"
            assert size == "20"
            assert not bold

    def test_food_layout_preview_written(self):
        doc_bytes = fill_protocol_docx_bytes(
            _sample(
                sample_name="Sauce",
                lab_code="GLG/26/555",
                tests_json=json.dumps(["appearance", "moisture", "sulphated_ash"]),
                package_type="fssai",
                parameters="FSSAI",
            ),
            _header(),
            self._food_layout_results(),
        )
        preview_docx = PROJECT_ROOT / "tmp" / "Protocol_Sauce_layout_preview.docx"
        preview_docx.parent.mkdir(parents=True, exist_ok=True)
        preview_docx.write_bytes(doc_bytes)
        assert preview_docx.stat().st_size > 1000
