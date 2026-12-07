"""Typed appearance text is saved when Other is selected."""

from services.appearance_master import AppearanceOption
from ui.appearance_picker import (
    APPEARANCE_OTHER,
    optional_appearance_text,
    resolve_appearance_text,
)


def test_other_uses_search_text_when_custom_box_is_empty(monkeypatch):
    captured: list[str] = []

    def _create(text: str) -> AppearanceOption:
        captured.append(text)
        return AppearanceOption(id=1, appearance_text=text.strip())

    monkeypatch.setattr("ui.appearance_picker.get_or_create_appearance", _create)
    saved = resolve_appearance_text(APPEARANCE_OTHER, "", "Clear Drinking Water")
    assert saved == "Clear Drinking Water"
    assert captured == ["Clear Drinking Water"]


def test_selected_master_value_is_unchanged(monkeypatch):
    def _create(text: str) -> AppearanceOption:
        raise AssertionError(f"master value should not create a row: {text}")

    monkeypatch.setattr("ui.appearance_picker.get_or_create_appearance", _create)
    assert resolve_appearance_text("Clear liquid", "ignored", "Clear Drinking Water") == (
        "Clear liquid"
    )


def test_blank_reception_appearance_does_not_create_a_row(monkeypatch):
    def _create(text: str) -> AppearanceOption:
        raise AssertionError(f"blank appearance should not create a row: {text}")

    monkeypatch.setattr("ui.appearance_picker.get_or_create_appearance", _create)
    assert optional_appearance_text("", "", "") == ""
    assert optional_appearance_text(APPEARANCE_OTHER, "", "") == ""
