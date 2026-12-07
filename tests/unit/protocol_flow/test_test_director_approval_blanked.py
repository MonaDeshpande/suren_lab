"""Tests for TestDirectorApprovalBlanked (part 1)."""

import tests.unit.protocol_flow.helpers as _helpers
from tests.unit.protocol_flow.helpers import *  # noqa: F403
globals().update(
    {k: getattr(_helpers, k) for k in dir(_helpers) if not k.startswith('__')}
)

class TestDirectorApprovalBlanked:
    """Food protocol footer keeps director name/signature from the nutrition template."""

    def test_nutrition_footer_keeps_surendra(self):
        sample = _sample(tests_json=json.dumps(["moisture"]))
        out = fill_protocol_docx_bytes(sample, _header(), [])
        doc = Document(io.BytesIO(out))
        footer_text = ""
        for section in doc.sections:
            for table in section.footer.tables:
                for row in table.rows:
                    for cell in row.cells:
                        footer_text += "\n" + _cell_text(cell)
            for para in section.footer.paragraphs:
                footer_text += "\n" + para.text
        assert "Surendra" in footer_text
        assert "Nashikkar" in footer_text
        assert "Approved" in footer_text
