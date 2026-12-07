"""Per-test method display and final-report gate."""

from services.test_methods import (
    format_test_with_method,
    report_block_reason_from_rows,
    append_named_tests,
)


def test_method_is_optional_on_the_display_line():
    assert format_test_with_method("Appearance", "") == "Appearance"
    assert format_test_with_method("Appearance", "   ") == "Appearance"


def test_method_is_shown_with_the_test_name():
    assert (
        format_test_with_method("Moisture", "IS 15279:2003")
        == "Moisture — IS 15279:2003"
    )


def test_named_test_is_appended_to_the_ctr_list():
    text = append_named_tests(
        "Moisture, Ash",
        [{"name": "Lead", "method": "AOAC"}, {"name": "Moisture", "method": ""}],
    )
    assert text == "Moisture, Ash, Lead"


def test_report_waits_for_customization_before_completion():
    reason = report_block_reason_from_rows(
        pending_names=["Lead"],
        incomplete_names=["Tin"],
    )
    assert reason is not None
    assert "Lead" in reason
    assert "Tin" not in reason


def test_report_waits_until_the_customized_test_is_completed():
    reason = report_block_reason_from_rows(
        pending_names=[],
        incomplete_names=["Lead"],
    )
    assert reason is not None
    assert "Lead" in reason


def test_report_is_allowed_when_nothing_is_waiting():
    assert (
        report_block_reason_from_rows(pending_names=[], incomplete_names=[])
        is None
    )
