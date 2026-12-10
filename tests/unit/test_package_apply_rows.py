"""Unit tests for append-by-Apply test package intake rows."""

from __future__ import annotations

from types import SimpleNamespace

import pandas as pd

from ui.components import (
    INTAKE_PACKAGE_APPLY_STACK_KEY,
    _default_sample_rows,
    _normalize_ctr_df,
    build_sample_df_after_package_apply,
    clear_ctr_form_state,
    rebuild_sample_df_from_apply_stack,
)


def _pkg(name: str, *, package_type: str = "fssai") -> SimpleNamespace:
    return SimpleNamespace(
        id=101,
        sample_product_name=name,
        package_type=package_type,
        package_type_label="FSSAI",
        test_keys_with_logo=["moisture"],
        test_keys_without_logo=[],
    )


def test_apply_fills_single_empty_row_as_sr_1():
    empty = pd.DataFrame(_default_sample_rows(1))
    df, target_sr = build_sample_df_after_package_apply(empty, _pkg("Jaggery"))
    assert target_sr == 1
    assert len(df) == 1
    assert int(df.iloc[0]["Sr. No"]) == 1
    assert df.iloc[0]["Name of sample"] == "Jaggery"


def test_apply_appends_second_row():
    first = _normalize_ctr_df(
        pd.DataFrame(
            [
                {
                    "Sr. No": 1,
                    "Category": "Food",
                    "Name of sample": "Jaggery",
                    "Code/batch no.": "",
                    "Sample qty.": "500 g",
                    "Parameters": "FSSAI",
                    "_sample_id": None,
                    "_status": "pending",
                }
            ]
        )
    )
    df, target_sr = build_sample_df_after_package_apply(first, _pkg("Honey"))
    assert target_sr == 2
    assert len(df) == 2
    assert list(df["Sr. No"].astype(int)) == [1, 2]
    assert df.iloc[0]["Name of sample"] == "Jaggery"
    assert df.iloc[1]["Name of sample"] == "Honey"


def test_apply_appends_third_row_sequential_sr():
    two = _normalize_ctr_df(
        pd.DataFrame(
            [
                {
                    "Sr. No": 1,
                    "Category": "Food",
                    "Name of sample": "A",
                    "Code/batch no.": "",
                    "Sample qty.": "1",
                    "Parameters": "FSSAI",
                    "_sample_id": None,
                    "_status": "pending",
                },
                {
                    "Sr. No": 2,
                    "Category": "Food",
                    "Name of sample": "B",
                    "Code/batch no.": "",
                    "Sample qty.": "2",
                    "Parameters": "FSSAI",
                    "_sample_id": None,
                    "_status": "pending",
                },
            ]
        )
    )
    df, target_sr = build_sample_df_after_package_apply(two, _pkg("C"))
    assert target_sr == 3
    assert list(df["Sr. No"].astype(int)) == [1, 2, 3]
    assert df.iloc[2]["Name of sample"] == "C"


def _loader(*packages: SimpleNamespace):
    by_id = {p.id: p for p in packages}

    def load(pkg_id: int):
        return by_id.get(int(pkg_id))

    return load


def test_sync_keeps_renamed_sample_and_rebinds_package():
    from unittest.mock import patch

    from ui.components import (
        INTAKE_PACKAGE_APPLY_STACK_KEY,
        _SAMPLE_EDITOR_LIVE_KEY,
        sync_sample_table_from_apply_stack,
    )

    live = _normalize_ctr_df(
        pd.DataFrame(
            [
                {
                    "Sr. No": 1,
                    "Category": "Food",
                    "Name of sample": "Jaggery Black",
                    "Code/batch no.": "121",
                    "Sample qty.": "250 gm",
                    "Parameters": "FSSAI",
                    "_category_other": "",
                    "_sample_id": None,
                    "_status": "pending",
                }
            ]
        )
    )
    state = {
        INTAKE_PACKAGE_APPLY_STACK_KEY: [10],
        _SAMPLE_EDITOR_LIVE_KEY: live,
        "intake_wl_keys_1": ["moisture", "total_ash"],
    }
    with patch("ui.components.st") as mock_st:
        mock_st.session_state = state
        sync_sample_table_from_apply_stack()
    assert state["intake_row_package_id_1"] == 10
    assert state[_SAMPLE_EDITOR_LIVE_KEY].iloc[0]["Name of sample"] == "Jaggery Black"
    assert state["intake_wl_keys_1"] == ["moisture", "total_ash"]


def test_rebuild_stack_keeps_renamed_sample_name():
    j = _pkg("Jaggery", package_type="fssai")
    j.id = 10
    preserved = [
        {
            "Name of sample": "Jaggery Black",
            "Code/batch no.": "121",
            "Sample qty.": "250 gm",
        }
    ]
    df = rebuild_sample_df_from_apply_stack(
        [10], preserved, get_package_fn=_loader(j)
    )
    assert df.iloc[0]["Name of sample"] == "Jaggery Black"
    assert df.iloc[0]["Code/batch no."] == "121"
    assert df.iloc[0]["Sample qty."] == "250 gm"


def test_rebuild_stack_one_product():
    j = _pkg("Jaggery", package_type="fssai")
    j.id = 10
    df = rebuild_sample_df_from_apply_stack([10], get_package_fn=_loader(j))
    assert len(df) == 1
    assert df.iloc[0]["Name of sample"] == "Jaggery"


def test_rebuild_stack_two_products_preserves_first_row_qty():
    j = _pkg("Jaggery")
    j.id = 10
    h = _pkg("Honey")
    h.id = 20
    preserved = [
        {
            "Code/batch no.": "B-01",
            "Sample qty.": "500 g",
        }
    ]
    df = rebuild_sample_df_from_apply_stack(
        [10, 20], preserved, get_package_fn=_loader(j, h)
    )
    assert len(df) == 2
    assert df.iloc[0]["Name of sample"] == "Jaggery"
    assert df.iloc[0]["Sample qty."] == "500 g"
    assert df.iloc[0]["Code/batch no."] == "B-01"
    assert df.iloc[1]["Name of sample"] == "Honey"


def test_rebuild_stack_same_product_twice_preserves_batches():
    d = _pkg("Dhane Powder")
    d.id = 10
    preserved = [
        {"Code/batch no.": "02", "Sample qty.": "100 gm"},
        {"Code/batch no.": "05", "Sample qty.": "200 gm"},
    ]
    df = rebuild_sample_df_from_apply_stack(
        [10, 10], preserved, get_package_fn=_loader(d)
    )
    assert len(df) == 2
    assert list(df["Name of sample"]) == ["Dhane Powder", "Dhane Powder"]
    assert df.iloc[0]["Code/batch no."] == "02"
    assert df.iloc[1]["Code/batch no."] == "05"
    assert list(df["Sr. No"].astype(int)) == [1, 2]


def test_rebuild_stack_appends_manual_suffix_row():
    j = _pkg("Jaggery")
    j.id = 10
    preserved = [
        {"Code/batch no.": "", "Sample qty.": "1 kg"},
        {
            "Sr. No": 2,
            "Category": "Water",
            "Name of sample": "Potable Water",
            "Code/batch no.": "W-1",
            "Sample qty.": "500 ml",
            "Parameters": "",
            "_sample_id": None,
            "_status": "pending",
        },
    ]
    df = rebuild_sample_df_from_apply_stack([10], preserved, get_package_fn=_loader(j))
    assert len(df) == 2
    assert df.iloc[0]["Name of sample"] == "Jaggery"
    assert df.iloc[1]["Category"] == "Water"
    assert df.iloc[1]["Name of sample"] == "Potable Water"
    assert list(df["Sr. No"].astype(int)) == [1, 2]


def _pending_row(sr_no: int, name: str, *, category: str = "Food") -> dict:
    return {
        "Sr. No": sr_no,
        "Category": category,
        "Name of sample": name,
        "Code/batch no.": "1452",
        "Sample qty.": "250 gm",
        "Parameters": "FSSAI",
        "_category_other": "",
        "_sample_id": None,
        "_status": "pending",
    }


def test_remove_applied_sample_is_not_restored_by_sync():
    import streamlit as st

    from ui.components import (
        _SAMPLE_EDITOR_KEY,
        _SAMPLE_EDITOR_LIVE_KEY,
        remove_sample_row_at,
        sync_sample_table_from_apply_stack,
    )

    live = _normalize_ctr_df(
        pd.DataFrame(
            [
                _pending_row(1, "Jaggery Chikki"),
                _pending_row(2, "Jaggery Chikki"),
            ]
        )
    )
    st.session_state[INTAKE_PACKAGE_APPLY_STACK_KEY] = [10, 20]
    st.session_state[_SAMPLE_EDITOR_LIVE_KEY] = live
    st.session_state[_SAMPLE_EDITOR_KEY] = live.copy()
    st.session_state["intake_wl_keys_1"] = ["moisture"]
    st.session_state["intake_wl_keys_2"] = ["protein"]
    st.session_state["intake_row_package_id_2"] = 20
    st.session_state["intake_method_2_ash"] = "IS 12711"
    st.session_state["sample_row_param_0"] = "FSSAI"
    st.session_state["sample_row_param_1"] = "Basic Nutrition"
    try:
        remove_sample_row_at(0)
        sync_sample_table_from_apply_stack()
        table = st.session_state[_SAMPLE_EDITOR_LIVE_KEY]
        assert len(table) == 1
        assert int(table.iloc[0]["Sr. No"]) == 1
        assert st.session_state[INTAKE_PACKAGE_APPLY_STACK_KEY] == [20]
        assert st.session_state["intake_wl_keys_1"] == ["protein"]
        assert "intake_wl_keys_2" not in st.session_state
        assert st.session_state["intake_row_package_id_1"] == 20
        assert st.session_state["intake_method_1_ash"] == "IS 12711"
        assert "intake_method_2_ash" not in st.session_state
        assert st.session_state["sample_row_param_0"] == "Basic Nutrition"
        assert "sample_row_param_1" not in st.session_state
    finally:
        for key in (
            INTAKE_PACKAGE_APPLY_STACK_KEY,
            _SAMPLE_EDITOR_LIVE_KEY,
            _SAMPLE_EDITOR_KEY,
            "intake_wl_keys_1",
            "intake_wl_keys_2",
            "intake_row_package_id_1",
            "intake_row_package_id_2",
            "intake_method_1_ash",
            "intake_method_2_ash",
            "sample_row_param_0",
            "sample_row_param_1",
        ):
            st.session_state.pop(key, None)


def test_remove_manual_row_leaves_apply_stack():
    import streamlit as st

    from ui.components import (
        _SAMPLE_EDITOR_KEY,
        _SAMPLE_EDITOR_LIVE_KEY,
        remove_sample_row_at,
    )

    live = _normalize_ctr_df(
        pd.DataFrame(
            [
                _pending_row(1, "Jaggery Chikki"),
                _pending_row(2, "Potable Water", category="Water"),
            ]
        )
    )
    st.session_state[INTAKE_PACKAGE_APPLY_STACK_KEY] = [10]
    st.session_state[_SAMPLE_EDITOR_LIVE_KEY] = live
    st.session_state[_SAMPLE_EDITOR_KEY] = live.copy()
    try:
        remove_sample_row_at(1)
        table = st.session_state[_SAMPLE_EDITOR_LIVE_KEY]
        assert len(table) == 1
        assert table.iloc[0]["Name of sample"] == "Jaggery Chikki"
        assert st.session_state[INTAKE_PACKAGE_APPLY_STACK_KEY] == [10]
    finally:
        for key in (
            INTAKE_PACKAGE_APPLY_STACK_KEY,
            _SAMPLE_EDITOR_LIVE_KEY,
            _SAMPLE_EDITOR_KEY,
        ):
            st.session_state.pop(key, None)


def test_clear_ctr_form_state_removes_apply_stack():
    import streamlit as st

    st.session_state[INTAKE_PACKAGE_APPLY_STACK_KEY] = [1, 2]
    clear_ctr_form_state()
    assert INTAKE_PACKAGE_APPLY_STACK_KEY not in st.session_state

