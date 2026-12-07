"""Saved sample conditions are reused instead of inserted again."""

from __future__ import annotations

from services.sample_condition_master import (
    SampleConditionOption,
    _normalized_key,
    get_or_create_sample_condition,
)
from ui.sample_condition_picker import (
    CONDITION_OTHER,
    optional_sample_condition_text,
    resolve_sample_condition_text,
)


def test_normalized_key_strips_and_lowercases():
    assert _normalized_key("  Packed In Plastic  ") == "packed in plastic"
    assert _normalized_key("") == ""


class _Cursor:
    def __init__(self, store: dict[str, tuple[int, str]]):
        self.store = store
        self.sql = ""
        self.params: tuple = ()

    def execute(self, sql, params):
        self.sql = sql
        self.params = params

    def fetchone(self):
        if "SELECT" in self.sql:
            return self.store.get(self.params[0])
        text, key = self.params
        row = (len(self.store) + 1, text)
        self.store[key] = row
        return row

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class _Conn:
    def __init__(self, store: dict[str, tuple[int, str]]):
        self.store = store

    def cursor(self):
        return _Cursor(self.store)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_custom_condition_is_saved_once_and_reused(monkeypatch):
    store: dict[str, tuple[int, str]] = {}
    monkeypatch.setattr(
        "services.sample_condition_master.get_db",
        lambda: _Conn(store),
    )
    first = get_or_create_sample_condition("Packed in plastic container")
    second = get_or_create_sample_condition("  packed in plastic container ")
    assert first == SampleConditionOption(1, "Packed in plastic container")
    assert second.id == first.id
    assert second.condition_text == first.condition_text
    assert len(store) == 1


def test_selected_condition_does_not_create_a_row(monkeypatch):
    def _create(text: str) -> SampleConditionOption:
        raise AssertionError(f"saved condition should not create a row: {text}")

    monkeypatch.setattr(
        "ui.sample_condition_picker.get_or_create_sample_condition",
        _create,
    )
    assert resolve_sample_condition_text(
        "Packed in plastic container", "ignored", "Packed"
    ) == "Packed in plastic container"


def test_blank_condition_does_not_create_a_row(monkeypatch):
    def _create(text: str) -> SampleConditionOption:
        raise AssertionError(f"blank condition should not create a row: {text}")

    monkeypatch.setattr(
        "ui.sample_condition_picker.get_or_create_sample_condition",
        _create,
    )
    assert optional_sample_condition_text("", "", "") == ""
    assert optional_sample_condition_text(CONDITION_OTHER, "", "") == ""


def test_other_saves_the_typed_condition(monkeypatch):
    captured: list[str] = []

    def _create(text: str) -> SampleConditionOption:
        captured.append(text)
        return SampleConditionOption(id=1, condition_text=text.strip())

    monkeypatch.setattr(
        "ui.sample_condition_picker.get_or_create_sample_condition",
        _create,
    )
    saved = resolve_sample_condition_text(CONDITION_OTHER, "", "Sealed pouch")
    assert saved == "Sealed pouch"
    assert captured == ["Sealed pouch"]
