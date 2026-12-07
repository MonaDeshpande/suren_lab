"""Unit tests for CTR verification checklist helpers."""

from __future__ import annotations

from datetime import date

from services.ctr_verification import (
    ctr_test_names_for_sample,
    verification_checklist_rows,
    verification_yes_no_remark,
)
from services.requests import SampleRow


def test_verification_yes_no_remark():
    assert "✓" in verification_yes_no_remark(True)
    assert "X" not in verification_yes_no_remark(True)
    assert verification_yes_no_remark(True) == "Yes ( ✓ ) No (  )"
    assert verification_yes_no_remark(False) == "Yes (  ) No ( ✓ )"
    assert verification_yes_no_remark(None) == "Yes (  ) No (  )"


def test_ctr_test_names_from_keys():
    sample = SampleRow(
        sr_no=1,
        sample_name="Jaggery",
        test_keys=["moisture", "total_ash"],
        category="food",
    )
    assert ctr_test_names_for_sample(sample) == [
        "Moisture",
        "Total ash on dry basis",
    ]


def test_ctr_lists_custom_tests_with_catalog_tests(monkeypatch):
    class _Custom:
        name = "Volatile Oil Content On Dry Weight Basis"

    def fake_get(key):
        if key == "volatile_oil_dwb":
            return _Custom()
        raise KeyError(key)

    monkeypatch.setattr("services.protocols.test_catalog.get_test", fake_get)
    sample = SampleRow(
        sr_no=1,
        sample_name="Sp. Garam Masala",
        category="food",
        test_keys=["moisture", "acid_insoluble_ash", "volatile_oil_dwb"],
    )
    assert ctr_test_names_for_sample(sample) == [
        "Moisture",
        "Ash Insoluble in dilute HCL on dry basis",
        "Volatile Oil Content On Dry Weight Basis",
    ]


def test_ctr_lists_saved_with_logo_tests_not_parameters_label(monkeypatch):
    class _Custom:
        name = "Volatile Oil Content On Dry Weight Basis"

    def fake_get(key):
        if key == "volatile_oil_dwb":
            return _Custom()
        from services.protocols.test_catalog import TEST_CATALOG

        if key in TEST_CATALOG:
            return TEST_CATALOG[key]
        raise KeyError(key)

    monkeypatch.setattr("services.protocols.test_catalog.get_test", fake_get)
    sample = SampleRow(
        sr_no=1,
        sample_name="Sunday special Goda Masala",
        category="food",
        parameters="FSSAI",
        report_format="with_logo",
        test_keys=[],
        tests_with_logo=[
            "appearance",
            "moisture",
            "total_ash",
            "acid_insoluble_ash",
            "volatile_oil_dwb",
        ],
    )
    names = ctr_test_names_for_sample(sample)
    assert names == [
        "Appearance",
        "Moisture",
        "Total ash on dry basis",
        "Ash Insoluble in dilute HCL on dry basis",
        "Volatile Oil Content On Dry Weight Basis",
    ]
    assert "FSSAI" not in names


def test_ctr_prints_parameter_in_front_of_the_test():
    sample = SampleRow(
        sr_no=1,
        sample_name="Jaggery",
        test_keys=["moisture", "total_ash"],
        category="food",
        chosen_methods={"moisture": "IS 15279:2003"},
        chosen_parameters={"moisture": "Moisture content"},
    )
    assert ctr_test_names_for_sample(sample) == [
        "Moisture content — Moisture — IS 15279:2003",
        "Total ash on dry basis",
    ]


def test_ctr_empty_food_sample_does_not_print_parameters_label():
    sample = SampleRow(
        sr_no=1,
        sample_name="Sunday special Goda Masala",
        category="food",
        parameters="FSSAI",
        test_keys=[],
    )
    assert ctr_test_names_for_sample(sample) == []


def test_verification_checklist_has_twelve_rows_with_storage_temp():
    sample = SampleRow(
        sr_no=1,
        sample_code="SLS-26-100-01",
        storage_temperature="4°C",
        verify_review_date=date(2026, 7, 30),
        verify_lab_code="LAB/001",
        verify_sample_code="SLS-26-100-01",
        verify_sample_condition="Ambient",
        verify_qty_checked=True,
        verify_conformity_statement=False,
    )
    rows = verification_checklist_rows(sample)
    assert len(rows) == 12
    assert rows[0].remark == "30/07/2026"
    assert rows[1].remark == "LAB/001"
    assert rows[2].remark == "SLS-26-100-01"
    assert rows[3].remark == "4°C"
    assert rows[5].remark == "Yes ( ✓ ) No (  )"
    assert rows[11].remark == "Yes (  ) No ( ✓ )"
