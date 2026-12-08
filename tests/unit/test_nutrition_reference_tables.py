"""Clear error when the nutrition protocol template is missing a layout table."""

import pytest

from services.document_templates import NUTRITION_PROTOCOL_PATH
from services.protocol_docx import _nutrition_reference_tables


class _Tables:
    def __init__(self, count: int):
        self._items = [object() for _ in range(count)]

    def __len__(self) -> int:
        return len(self._items)

    def __getitem__(self, index: int):
        return self._items[index]


class _Header:
    tables: list = []


class _Section:
    header = _Header()


class _Sections:
    def __init__(self, count: int = 1):
        self._items = [_Section() for _ in range(count)]

    def __len__(self) -> int:
        return len(self._items)

    def __getitem__(self, index: int):
        return self._items[index]


class _FakeDoc:
    def __init__(self, table_count: int, section_count: int = 1):
        self.tables = _Tables(table_count)
        self.sections = _Sections(section_count)


def test_missing_worksheet_table_names_template_and_index(monkeypatch):
    monkeypatch.setattr(
        "services.protocol_docx.Document",
        lambda _path: _FakeDoc(2),
    )
    with pytest.raises(IndexError, match="table index 3") as exc:
        _nutrition_reference_tables()
    message = str(exc.value)
    assert NUTRITION_PROTOCOL_PATH.name in message
    assert "2 body table" in message


def test_missing_sample_table_reports_index_zero(monkeypatch):
    monkeypatch.setattr(
        "services.protocol_docx.Document",
        lambda _path: _FakeDoc(0, section_count=0),
    )
    with pytest.raises(IndexError, match="table index 0"):
        _nutrition_reference_tables()


@pytest.mark.skipif(
    not NUTRITION_PROTOCOL_PATH.exists(),
    reason="Nutrition template missing",
)
def test_real_nutrition_template_still_loads_layout_tables():
    ref, sample_ref, summary_ref, worksheet_ref, _header_ref = (
        _nutrition_reference_tables()
    )
    assert sample_ref._tbl is ref.tables[0]._tbl
    assert summary_ref._tbl is ref.tables[1]._tbl
    assert worksheet_ref._tbl is ref.tables[3]._tbl
