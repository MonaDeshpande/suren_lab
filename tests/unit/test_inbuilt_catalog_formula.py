"""Read-only inbuilt catalog formula helpers."""

from services.protocols.test_catalog import get_test


def test_moisture_inbuilt_formula_text():
    test = get_test("moisture")
    assert "W1" in (test.formula_display or "")
    assert "W2" in (test.formula_display or "")
