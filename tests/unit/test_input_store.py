from services.input_store import merge_saved_inputs


def test_merge_replace_overwrites_primary_and_drops_recalc():
    existing = {"w1": "1.0", "recalc": {"w1": "2.0"}}
    new_form = {"w1": "3.0"}
    merged = merge_saved_inputs(existing, new_form, save_mode="replace")
    assert merged == {"w1": "3.0"}


def test_merge_recalc_keeps_second_column():
    existing = {"w1": "1.0"}
    new_form = {"w1": "2.0"}
    merged = merge_saved_inputs(existing, new_form, save_mode="recalc")
    assert merged["w1"] == "1.0"
    assert merged["recalc"]["w1"] == "2.0"
