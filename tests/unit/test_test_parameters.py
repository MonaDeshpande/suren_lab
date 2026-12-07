"""Per-test parameter names printed on the CTR and analyst-change notices."""

from services.test_parameters import (
    format_test_with_parameter,
    parameter_change_message,
)


def test_parameter_is_printed_in_front_of_the_test():
    assert (
        format_test_with_parameter("Protein", "Crude protein", "IS 7219")
        == "Crude protein — Protein — IS 7219"
    )


def test_parameter_without_a_method_still_leads_the_test_name():
    assert format_test_with_parameter("Protein", "Crude protein", "") == (
        "Crude protein — Protein"
    )


def test_blank_parameter_leaves_the_method_line_unchanged():
    assert format_test_with_parameter("Moisture", "", "IS 15279:2003") == (
        "Moisture — IS 15279:2003"
    )
    assert format_test_with_parameter("Moisture", "   ", "") == "Moisture"


def test_notice_names_the_sample_test_and_both_parameter_names():
    message = parameter_change_message(
        "SLS/26/880/01",
        "Protein",
        "Crude protein",
        "Crude protein (dry basis)",
    )
    assert "SLS/26/880/01" in message
    assert "Protein" in message
    assert "Crude protein" in message
    assert "Crude protein (dry basis)" in message
    assert "regenerate the CTR" in message


def test_notice_says_blank_when_a_name_was_cleared():
    message = parameter_change_message("SLS/26/880/01", "Protein", "Crude protein", "")
    assert "blank" in message
    assert "Crude protein" in message
