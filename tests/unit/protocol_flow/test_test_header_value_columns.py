"""Tests for TestHeaderValueColumns (part 1)."""

import tests.unit.protocol_flow.helpers as _helpers
from tests.unit.protocol_flow.helpers import *  # noqa: F403
globals().update(
    {k: getattr(_helpers, k) for k in dir(_helpers) if not k.startswith('__')}
)

class TestHeaderValueColumns:
    """Sample name / dates go in the empty value cell beside each label."""

    def _assert_label_value(self, label: str, value: str, label_cell, value_cell):
        assert label in _cell_text(label_cell)
        assert value == _cell_text(value_cell)
        assert value not in _cell_text(label_cell) or _cell_text(label_cell) == label

    @pytest.mark.skipif(not NUTRITION_TEMPLATE_PATH.exists(), reason="Food protocol template missing")
    def test_fssai_food_header_values_in_next_column(self):
        sample = _sample(
            sample_name="Jaggery Lot A",
            lab_code="LAB/CTR/26/099",
            tests_json=json.dumps(["moisture"]),
        )
        header = _header()
        out = fill_protocol_docx_bytes(sample, header, [])
        doc = Document(io.BytesIO(out))
        t0 = doc.tables[0]
        assert _cell_text(t0.rows[0].cells[0]).startswith("Sample Name")
        assert _cell_text(t0.rows[0].cells[1]) == "Jaggery Lot A"
        assert "Jaggery Lot A" not in _cell_text(t0.rows[0].cells[0])
        assert _cell_text(t0.rows[0].cells[2]).startswith("Sample Received on")
        assert _cell_text(t0.rows[0].cells[3]) == "21/07/2026"
        assert _cell_text(t0.rows[1].cells[1]) == "LAB/CTR/26/099"
        assert _cell_text(t0.rows[1].cells[3]) == "21/07/2026"

    @pytest.mark.skipif(not WATER_TEMPLATE_PATH.exists(), reason="Water template missing")
    def test_water_header_values_in_next_column(self):
        sample = _sample(
            sample_name="Borewell Water",
            lab_code="LAB/CTR/26/088",
            category=CATEGORY_WATER,
            tests_json=json.dumps(["ph"]),
        )
        out = fill_protocol_docx_bytes(sample, _header(), [])
        doc = Document(io.BytesIO(out))
        proto, issued_to, issued_by = _water_section_header_identity(
            doc.sections[0]
        )
        assert proto == "P-001"
        assert issued_to == "Analyst A"
        assert issued_by == "Reception"
        assert "system" not in (issued_by or "").lower()
        section = doc.sections[0]
        assert section.different_first_page_header_footer
        first_row = section.first_page_header.tables[-1].rows[0]
        assert _cell_text(first_row.cells[1]) == "P-001"
        assert _cell_text(first_row.cells[3]) == "Analyst A"
        assert _cell_text(first_row.cells[5]) == "Reception"
        signature = [
            (paragraph.text or "").strip()
            for paragraph in section.first_page_footer.paragraphs
            if (paragraph.text or "").strip()
        ]
        analyzed = next(line for line in signature if line.lower().startswith("analyzed by"))
        name_line = next(line for line in signature if line.lower().startswith("name"))
        dated = next(line for line in signature if line.lower().startswith("dated"))
        assert "Checked By:" in analyzed
        assert "Technical Manager" not in analyzed
        assert "Technical Manager:" in name_line
        assert "Dated" not in name_line
        assert dated.lower().startswith("dated signature:")
        assert "Dated signature" in dated
        approval = section.first_page_footer.tables[0].rows[1]
        tr_pr = approval._tr.find(qn("w:trPr"))
        assert tr_pr is None or tr_pr.find(qn("w:trHeight")) is None
        t0 = doc.tables[0]
        assert _cell_text(t0.rows[0].cells[1]) == "Borewell Water"
        assert _cell_text(t0.rows[0].cells[3]) == "21/07/2026"
        assert _cell_text(t0.rows[1].cells[1]) == "LAB/CTR/26/088"
        assert _cell_text(t0.rows[1].cells[3]) == "21/07/2026"

    @pytest.mark.skipif(not NUTRITION_TEMPLATE_PATH.exists(), reason="Nutrition template missing")
    def test_nutrition_header_values_in_next_column(self):
        sample = _sample(
            sample_name="Protein Mix",
            lab_code="LAB/CTR/26/077",
            tests_json=json.dumps(["moisture"]),
        )
        out = fill_protocol_docx_bytes(sample, _header(), [])
        doc = Document(io.BytesIO(out))
        t0 = doc.tables[0]
        assert _cell_text(t0.rows[0].cells[1]) == "Protein Mix"
        assert "Protein Mix" not in _cell_text(t0.rows[0].cells[0])
        assert _cell_text(t0.rows[0].cells[3]) == "21/07/2026"
        assert _cell_text(t0.rows[1].cells[1]) == "LAB/CTR/26/077"
        assert _cell_text(t0.rows[1].cells[3]) == "21/07/2026"
        if PROTOCOL_HEADER_FOOTER_PATH.exists():
            assert _header_has_logo(doc)
            assert "P-001" not in _header_text(doc)
            assert "Protocol No" not in _header_text(doc)
