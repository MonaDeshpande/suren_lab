"""Integration tests for custom formula validation (requires PostgreSQL)."""

from __future__ import annotations

import uuid

import pytest

from services.custom_formulas import (
    MODE_APP_FIRST,
    MODE_CALCULATOR_FIRST,
    CustomFormulaInput,
    activate_validated_formula,
    create_formula,
    custom_formulas_for_scope,
    deactivate_formula,
    get_formula,
    invalidate_cache,
    load_custom_lab_tests,
    record_validation_trial,
    reset_validation,
    trial_mode_for_index,
    update_formula,
    validation_state,
)
from services.protocols.test_catalog import (
    CATEGORY_FOOD,
    CATEGORY_MICRO,
    CATEGORY_WATER,
    get_test,
)
from services.sample_categories import create_category


def _pass_six_trials(formula_id: int, admin_answer: str = "30") -> None:
    """Six trials with inputs that yield 30 for ((W1-W2)*100)/W with W=10,W1=5,W2=2."""
    inputs = {"W": "10", "W1": "5", "W2": "2"}
    for _ in range(6):
        record_validation_trial(formula_id, inputs, admin_answer)


def _trial_inputs_and_answer() -> tuple[dict[str, str], str]:
    return {"W": "10", "W1": "5", "W2": "2"}, "30"


@pytest.mark.integration
def test_draft_not_in_catalog_until_activated(require_db):
    invalidate_cache()
    rec = create_formula(
        "Validation Gate Test",
        "Test",
        "%",
        CATEGORY_FOOD,
        None,
        "Test % = ((W1 - W2) * 100) / W",
        "((W1 - W2) * 100) / W",
        [
            CustomFormulaInput("W", "W", "g"),
            CustomFormulaInput("W1", "W1", "g"),
            CustomFormulaInput("W2", "W2", "g"),
        ],
    )
    assert not rec.is_validated
    assert not rec.is_active
    assert rec.package_type is None
    assert rec.test_key not in load_custom_lab_tests()
    assert not any(f.id == rec.id for f in custom_formulas_for_scope(CATEGORY_FOOD))

    _pass_six_trials(rec.id)
    state = validation_state(rec.id)
    assert state["can_activate"]

    activated = activate_validated_formula(rec.id)
    invalidate_cache()
    assert activated.is_validated and activated.is_active
    assert activated.test_key in load_custom_lab_tests()
    assert any(f.id == rec.id for f in custom_formulas_for_scope(CATEGORY_FOOD))

    test = get_test(activated.test_key)
    display, numeric = test.calculate({"W": "10", "W1": "5", "W2": "2"}, {})
    assert numeric == 30.0

    deactivate_formula(rec.id)
    invalidate_cache()


@pytest.mark.integration
def test_six_trials_record_modes_in_order(require_db):
    invalidate_cache()
    rec = create_formula(
        f"Mode Order {uuid.uuid4().hex[:6]}",
        "",
        "%",
        CATEGORY_WATER,
        None,
        "Pct = ((W1 - W2) * 100) / W",
        "((W1 - W2) * 100) / W",
        [
            CustomFormulaInput("W", "W", "g"),
            CustomFormulaInput("W1", "W1", "g"),
            CustomFormulaInput("W2", "W2", "g"),
        ],
    )
    inputs, answer = _trial_inputs_and_answer()
    for n in range(1, 7):
        state = validation_state(rec.id)
        assert not state["can_activate"]
        assert state["current_trial"] == n
        expected_mode = trial_mode_for_index(n)
        assert state["next_mode"] == expected_mode
        record_validation_trial(rec.id, inputs, answer)
        refreshed = get_formula(rec.id)
        assert refreshed is not None
        last = refreshed.validation_trials[-1]
        assert last["trial_no"] == n
        assert last["mode"] == expected_mode
        if n <= 3:
            assert expected_mode == MODE_CALCULATOR_FIRST
        else:
            assert expected_mode == MODE_APP_FIRST

    assert validation_state(rec.id)["can_activate"]
    deactivate_formula(rec.id)
    invalidate_cache()


@pytest.mark.integration
def test_custom_formula_visible_for_water_and_micro(require_db):
    invalidate_cache()
    for category in (CATEGORY_WATER, CATEGORY_MICRO):
        rec = create_formula(
            f"Scope {category} {uuid.uuid4().hex[:4]}",
            "",
            "%",
            category,
            None,
            "X = W",
            "W",
            [CustomFormulaInput("W", "W", "g")],
        )
        record_validation_trial(rec.id, {"W": "7"}, "7")
        for _ in range(5):
            record_validation_trial(rec.id, {"W": "7"}, "7")
        activate_validated_formula(rec.id)
        invalidate_cache()
        assert rec.test_key in load_custom_lab_tests()
        assert any(f.id == rec.id for f in custom_formulas_for_scope(category))
        deactivate_formula(rec.id)
        invalidate_cache()


@pytest.mark.integration
def test_custom_formula_with_new_category(require_db):
    invalidate_cache()
    key = f"qa_cf_{uuid.uuid4().hex[:8]}"
    create_category(key, "QA Custom Category")
    rec = create_formula(
        "Pharma-style test",
        "Method",
        "%",
        key,
        None,
        "Pct = W",
        "W",
        [CustomFormulaInput("W", "W", "g")],
    )
    _pass_six_trials(rec.id, admin_answer="10")
    activate_validated_formula(rec.id)
    invalidate_cache()
    scoped = custom_formulas_for_scope(key)
    assert any(f.id == rec.id for f in scoped)
    deactivate_formula(rec.id)
    invalidate_cache()


@pytest.mark.integration
def test_mismatch_resets_all_trials(require_db):
    invalidate_cache()
    rec = create_formula(
        "Mismatch Reset Test",
        "",
        "%",
        CATEGORY_WATER,
        None,
        "Pct = ((W1 - W2) * 100) / W",
        "((W1 - W2) * 100) / W",
        [
            CustomFormulaInput("W", "W", "g"),
            CustomFormulaInput("W1", "W1", "g"),
            CustomFormulaInput("W2", "W2", "g"),
        ],
    )
    inputs = {"W": "10", "W1": "5", "W2": "2"}
    record_validation_trial(rec.id, inputs, "30")
    assert validation_state(rec.id)["completed_matches"] == 1

    with pytest.raises(ValueError, match="reset"):
        record_validation_trial(rec.id, inputs, "99")

    assert validation_state(rec.id)["completed_matches"] == 0
    deactivate_formula(rec.id)


@pytest.mark.integration
def test_activate_blocked_until_six_trials(require_db):
    invalidate_cache()
    rec = create_formula(
        "Activate Block Test",
        "",
        "%",
        CATEGORY_WATER,
        None,
        "X = W",
        "W",
        [CustomFormulaInput("W", "W", "g")],
    )
    with pytest.raises(ValueError, match="6 matching"):
        activate_validated_formula(rec.id)

    record_validation_trial(rec.id, {"W": "10"}, "10")
    with pytest.raises(ValueError, match="6 matching"):
        activate_validated_formula(rec.id)

    reset_validation(rec.id)
    deactivate_formula(rec.id)


@pytest.mark.integration
def test_validated_update_clones_row_and_deactivates_old(require_db):
    invalidate_cache()
    rec = create_formula(
        "Copy On Write Test",
        "Test",
        "%",
        CATEGORY_FOOD,
        None,
        "Test % = ((W1 - W2) * 100) / W",
        "((W1 - W2) * 100) / W",
        [
            CustomFormulaInput("W", "W", "g"),
            CustomFormulaInput("W1", "W1", "g"),
            CustomFormulaInput("W2", "W2", "g"),
        ],
    )
    _pass_six_trials(rec.id)
    activate_validated_formula(rec.id)
    invalidate_cache()

    updated = update_formula(
        rec.id,
        "Copy On Write Test v2",
        "Test",
        "%",
        "Test % = W",
        "W",
        [CustomFormulaInput("W", "W", "g")],
        "Changed formula definition for copy-on-write QA",
    )
    invalidate_cache()

    assert updated.id != rec.id
    assert updated.is_active is True
    assert updated.current_version_no == 2
    assert get_formula(rec.id).is_active is False
    assert updated.test_key == rec.test_key
    assert any(f.id == updated.id for f in custom_formulas_for_scope(CATEGORY_FOOD))

    deactivate_formula(updated.id)
    invalidate_cache()
