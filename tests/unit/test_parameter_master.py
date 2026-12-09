"""Sample parameter names come from the database list, with Other last."""

from __future__ import annotations

import pytest

from services.parameter_master import (
    get_or_create_parameter,
    is_builtin_parameter,
    merge_parameter_options,
    parameter_dropdown_options,
    parameter_select_value,
    remember_custom_parameter,
)
from services.protocol_store import ProtocolHeader, sync_reception_protocol_header
from services.requests import SampleRow, _resolve_sample_tests
from services.test_packages import ctr_parameters_select_value


def test_merge_puts_pinned_names_first():
    options = merge_parameter_options(
        ["Borewell", "FSSAI", "Detailed Nutrition", "Basic Nutrition", "borewell"],
    )
    assert options == [
        "FSSAI",
        "Basic Nutrition",
        "Detailed Nutrition",
        "Borewell",
        "Other",
    ]


def test_dropdown_uses_saved_names_and_keeps_an_older_value(monkeypatch):
    monkeypatch.setattr(
        "services.parameter_master.custom_parameter_labels",
        lambda **_kwargs: [
            "FSSAI",
            "Basic Nutrition",
            "Detailed Nutrition",
            "Heavy metals",
        ],
    )
    options = parameter_dropdown_options()
    assert options == [
        "FSSAI",
        "Basic Nutrition",
        "Detailed Nutrition",
        "Heavy metals",
        "Other",
    ]
    with_old = parameter_dropdown_options(current="Potability")
    assert with_old == [
        "FSSAI",
        "Basic Nutrition",
        "Detailed Nutrition",
        "Heavy metals",
        "Potability",
        "Other",
    ]
    assert parameter_select_value("Heavy metals", options) == ("Heavy metals", "")
    assert parameter_select_value("NPK", options) == ("Other", "NPK")


def test_other_is_not_stored_and_standard_names_are():
    assert is_builtin_parameter("Other")
    assert is_builtin_parameter(" other ")
    assert not is_builtin_parameter("FSSAI")
    assert not is_builtin_parameter(" basic nutrition ")
    assert not is_builtin_parameter("Potability")
    assert remember_custom_parameter("Other") == "Other"
    assert remember_custom_parameter("  ") == ""
    with pytest.raises(ValueError):
        get_or_create_parameter("Other")


def test_food_select_keeps_saved_custom_name():
    assert (
        ctr_parameters_select_value(
            "Heavy metals",
            None,
            extra_options=["Heavy metals"],
        )
        == "Heavy metals"
    )
    assert ctr_parameters_select_value("Heavy metals", None) == "Other"


def test_cattle_parameter_text_is_kept_apart_from_test_names():
    sample = SampleRow(
        sr_no=1,
        sample_name="Feed",
        category="cattle_feed_fertilizer",
        parameters="NPK",
    )
    _keys, parameters_display, _tests, *_rest = _resolve_sample_tests(
        sample,
        "cattle_feed_fertilizer",
    )
    assert parameters_display == "NPK"


def test_reception_appearance_sync_writes_text_and_keeps_blank(monkeypatch):
    existing = ProtocolHeader(sample_id=4, appearance_text="Brown powder")
    captured: dict[str, ProtocolHeader] = {}

    monkeypatch.setattr(
        "services.protocol_store.get_protocol_header",
        lambda sample_id: existing,
    )

    def _upsert(header, actor=None):
        _ = actor
        captured["header"] = header

    monkeypatch.setattr("services.protocol_store.upsert_protocol_header", _upsert)

    sync_reception_protocol_header(
        4,
        protocol_no="P-1",
        issued_to="Analyst",
        issued_by="Reception",
        appearance_text=None,
    )
    assert captured["header"].appearance_text == "Brown powder"

    sync_reception_protocol_header(
        4,
        protocol_no="P-1",
        issued_to="Analyst",
        issued_by="Reception",
        appearance_text="Clear liquid",
    )
    assert captured["header"].appearance_text == "Clear liquid"
