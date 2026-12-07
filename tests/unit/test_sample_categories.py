"""Unit tests for admin-defined sample categories."""

from __future__ import annotations

from services.protocols.test_catalog import category_label, normalize_category
from services.sample_categories import (
    BUILTIN_SAMPLE_CATEGORIES,
    CATEGORY_CATTLE_FEED_FERTILIZER,
    CATEGORY_FOOD,
    CATEGORY_WATER,
    SampleCategory,
    all_sample_categories,
    category_select_options,
    is_valid_category_key,
    normalize_sample_category,
)


def test_builtin_keys_present_without_db():
    cats = all_sample_categories()
    for key in BUILTIN_SAMPLE_CATEGORIES:
        assert key in cats


def test_valid_category_key():
    assert is_valid_category_key("pharma")
    assert is_valid_category_key("feed_additives")
    assert not is_valid_category_key("P")
    assert not is_valid_category_key("Pharma!")


def test_normalize_pharma_when_listed(monkeypatch):
    monkeypatch.setattr(
        "services.sample_categories.list_categories",
        lambda active_only=True: [
            SampleCategory("food", "Food", is_builtin=True, sort_order=10),
            SampleCategory("pharma", "Pharma", is_builtin=False, sort_order=100),
        ],
    )
    assert normalize_sample_category("pharma") == "pharma"
    assert normalize_category("pharma") == "pharma"
    options = category_select_options()
    labels = [lbl for _, lbl in options]
    assert "Pharma" in labels


def test_typed_other_name_is_not_rewritten_to_food():
    assert normalize_sample_category("Soil") == "Soil"
    assert normalize_category("Soil") == "Soil"
    assert category_label("Soil") == "Soil"
    assert normalize_sample_category("Water") == CATEGORY_WATER
    assert normalize_sample_category("Cattle Feed / Fertilizer") == (
        CATEGORY_CATTLE_FEED_FERTILIZER
    )
    assert normalize_sample_category("") == CATEGORY_FOOD
    assert category_label("water") == "Water"
