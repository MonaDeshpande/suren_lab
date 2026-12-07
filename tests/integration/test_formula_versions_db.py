"""Integration tests for selectable formula versions and non-math kinds."""

from __future__ import annotations

import uuid

import pytest

from services.custom_formulas import (
    FORMULA_KIND_STATUS,
    activate_formula,
    create_formula,
    CustomFormulaInput,
    invalidate_cache,
    list_formula_options,
    list_versions_for_base,
    resolve_lab_test,
)
from datetime import date

from services.customers import Customer
from services.protocol_store import save_test_result
from services.protocols.test_catalog import CATEGORY_FOOD, TEST_CATALOG
from services.requests import SampleRow, TestRequestData, save_test_request
from services.samples import get_by_code
from tests.conftest import sample_verification_kwargs


def _pass_six_trials(formula_id: int, admin_answer: str = "30") -> None:
    from services.custom_formulas import record_validation_trial

    inputs = {"W": "10", "W1": "5", "W2": "2"}
    for _ in range(6):
        record_validation_trial(formula_id, inputs, admin_answer)


@pytest.mark.integration
def test_builtin_test_lists_inbuilt_and_custom_versions(require_db):
    invalidate_cache()
    assert "moisture" in TEST_CATALOG
    rec = create_formula(
        "Moisture alt",
        "Oven B",
        "%",
        CATEGORY_FOOD,
        None,
        "Alternate moisture calculation",
        "((W1 - W2) * 100) / W",
        [
            CustomFormulaInput("W", "W", "g"),
            CustomFormulaInput("W1", "W1", "g"),
            CustomFormulaInput("W2", "W2", "g"),
        ],
        version_label="Oven method B",
        base_test_key="moisture",
    )
    _pass_six_trials(rec.id)
    activate_formula(rec.id)
    invalidate_cache()

    options = list_formula_options("moisture")
    labels = [o.label for o in options]
    assert "Inbuilt" in labels
    assert "Oven method B" in labels
    assert len(list_versions_for_base("moisture")) >= 1
    from services.custom_formulas import deactivate_formula

    deactivate_formula(rec.id)


@pytest.mark.integration
def test_status_formula_activate_and_calculate(require_db):
    invalidate_cache()
    rec = create_formula(
        "Added color custom",
        "",
        "",
        CATEGORY_FOOD,
        None,
        "Record Present or Absent.",
        "",
        [
            CustomFormulaInput(
                "color_result",
                "Added Color",
                field_type="choice",
                choices=["Present", "Absent"],
            )
        ],
        formula_kind=FORMULA_KIND_STATUS,
        version_label="Present / Absent",
    )
    activated = activate_formula(rec.id)
    assert activated.is_active and activated.is_validated
    lab = resolve_lab_test(activated.base_test_key, activated.id)
    display, numeric = lab.calculate({"color_result": "Absent"}, {})
    assert display == "Absent"
    assert numeric is None
    from services.custom_formulas import deactivate_formula

    deactivate_formula(rec.id)


@pytest.mark.integration
def test_save_custom_test_with_formula_id(require_db, qa_analyst_pair, db_test_gst):
    invalidate_cache()
    chem, _micro = qa_analyst_pair
    rec = create_formula(
        f"Save gate {uuid.uuid4().hex[:6]}",
        "T",
        "%",
        CATEGORY_FOOD,
        None,
        "Result = value",
        "",
        [CustomFormulaInput("result_value", "Result", field_type="number")],
        formula_kind="single_value",
        version_label="Direct entry",
    )
    activated = activate_formula(rec.id)
    invalidate_cache()
    base_key = activated.base_test_key
    data = TestRequestData(
        customer=Customer(
            customer_name="Formula Save Co",
            address="Test",
            contact_person="QA",
            contact_number="9999999999",
            email="save@example.com",
            gst_number=db_test_gst,
        ),
        request_date=date(2026, 7, 17),
        lab_code=f"SLS/26/{uuid.uuid4().hex[:3]}",
        samples=[
            SampleRow(
                sr_no=1,
                sample_name="Item",
                parameters="FSSAI",
                package_type="fssai",
                test_keys=[base_key],
                assigned_analyst_id=chem.id,
                protocol_no="P-SAVE-F",
                **sample_verification_kwargs(),
            )
        ],
    )
    saved = save_test_request(data, actor=None)
    sample = get_by_code(saved.samples[0].sample_code)
    assert sample is not None
    row = save_test_result(
        sample.id,
        base_key,
        {"result_value": "12.5"},
        formula_id=activated.id,
    )
    assert row.result_value == "12.50"
    assert row.formula_id == activated.id
    from services.custom_formulas import deactivate_formula

    deactivate_formula(rec.id)
