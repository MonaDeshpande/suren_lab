"""
ui/test_method_rows.py
----------------------
Method dropdown for each selected test, and named tests that are not customized yet.
"""

from __future__ import annotations

import streamlit as st

from services.protocols.test_catalog import get_test
from services.test_methods import (
    add_method,
    deactivate_method,
    method_choices,
    method_is_saved,
    update_method,
)

_BLANK = ""


def _choice_key(sr_no: int, test_key: str) -> str:
    return f"intake_method_{sr_no}_{test_key}"


def _test_label(test_key: str) -> str:
    try:
        return get_test(test_key).name
    except KeyError:
        return test_key


def method_section_open(sr_no: int, test_keys: list[str]) -> bool:
    """Open when this sample already has a chosen method on a selected test."""
    seen: set[str] = set()
    for raw in test_keys:
        test_key = (raw or "").strip()
        if not test_key or test_key in seen:
            continue
        seen.add(test_key)
        if str(st.session_state.get(_choice_key(sr_no, test_key), "") or "").strip():
            return True
    return False


def render_test_method_rows(sr_no: int, test_keys: list[str], *, locked: bool) -> None:
    """One method control per selected test. Blank is allowed."""
    keys = []
    seen: set[str] = set()
    for key in test_keys:
        text = (key or "").strip()
        if not text or text in seen:
            continue
        seen.add(text)
        keys.append(text)
    if not keys:
        return

    st.caption(
        "Leave a method blank when it is not needed. "
        "A method you add is saved on that test and shown the next time it is selected."
    )
    for test_key in keys:
        label = _test_label(test_key)
        options = [_BLANK] + method_choices(test_key)
        state_key = _choice_key(sr_no, test_key)
        current = str(st.session_state.get(state_key, _BLANK) or "")
        if current not in options:
            options.append(current)
        selected = current
        show_edit = (not locked) and bool(selected) and method_is_saved(test_key, selected)
        with st.container(border=True):
            if locked:
                st.selectbox(
                    f"{label} — method",
                    options=options,
                    format_func=lambda value: "— no method —" if not value else value,
                    key=state_key,
                    disabled=True,
                )
                continue
            if show_edit:
                method_col, new_col, add_col, edit_col, save_col, delete_col = st.columns(
                    [2.1, 1.8, 0.9, 1.8, 0.9, 0.9]
                )
            else:
                method_col, new_col, add_col = st.columns([2.4, 2.2, 1])
            with method_col:
                st.selectbox(
                    f"{label} — method",
                    options=options,
                    format_func=lambda value: "— no method —" if not value else value,
                    key=state_key,
                    disabled=False,
                )
            selected = str(st.session_state.get(state_key, _BLANK) or "")
            with new_col:
                new_key = f"intake_method_new_{sr_no}_{test_key}"
                st.text_input(
                    f"New method for {label}",
                    key=new_key,
                    label_visibility="collapsed",
                    placeholder=f"Add a method for {label}",
                )
            with add_col:
                if st.button("Add method", key=f"intake_method_add_{sr_no}_{test_key}"):
                    try:
                        saved = add_method(
                            test_key, str(st.session_state.get(new_key, "") or "")
                        )
                    except ValueError as exc:
                        st.error(str(exc))
                    else:
                        st.session_state[state_key] = saved
                        st.session_state[new_key] = ""
                        st.rerun()
            if not show_edit:
                continue
            edit_key = f"intake_method_edit_{sr_no}_{test_key}"
            st.session_state.setdefault(edit_key, selected)
            if st.session_state.get(f"intake_method_edit_for_{sr_no}_{test_key}") != selected:
                st.session_state[edit_key] = selected
                st.session_state[f"intake_method_edit_for_{sr_no}_{test_key}"] = selected
            with edit_col:
                st.text_input(
                    f"Edit method for {label}",
                    key=edit_key,
                    label_visibility="collapsed",
                    placeholder="Edit method",
                )
            with save_col:
                if st.button("Save edit", key=f"intake_method_save_{sr_no}_{test_key}"):
                    try:
                        updated = update_method(
                            test_key,
                            selected,
                            str(st.session_state.get(edit_key, "") or ""),
                        )
                    except ValueError as exc:
                        st.error(str(exc))
                    else:
                        st.session_state[state_key] = updated
                        st.rerun()
            with delete_col:
                if st.button(
                    "Delete method", key=f"intake_method_del_{sr_no}_{test_key}"
                ):
                    try:
                        deactivate_method(test_key, selected)
                    except ValueError as exc:
                        st.error(str(exc))
                    else:
                        st.session_state[state_key] = _BLANK
                        st.rerun()


def render_named_uncustomized_tests(sr_no: int, *, locked: bool) -> None:
    """Register a named test that is not built-in or customized yet."""
    list_key = f"intake_named_tests_{sr_no}"
    st.session_state.setdefault(list_key, [])
    current = list(st.session_state.get(list_key) or [])
    with st.container(border=True):
        st.markdown("**Test not in the list**")
        st.caption(
            "Type the test name and, if you have one, the method. "
            "It is printed on the CTR. Admin is asked to customize it before the report."
        )
        if current:
            for index, item in enumerate(current):
                name = str((item or {}).get("name") or "").strip()
                method = str((item or {}).get("method") or "").strip()
                remark = str((item or {}).get("remark") or "").strip()
                shown = f"{name} — {method}" if method else name
                if remark:
                    shown = f"{shown} — {remark}"
                cols = st.columns([5, 1])
                cols[0].write(shown)
                if locked:
                    continue
                if cols[1].button("Remove", key=f"intake_named_remove_{sr_no}_{index}"):
                    updated = [
                        row
                        for row_index, row in enumerate(current)
                        if row_index != index
                    ]
                    st.session_state[list_key] = updated
                    st.rerun()
        if locked:
            return
        name_key = f"intake_named_name_{sr_no}"
        method_key = f"intake_named_method_{sr_no}"
        remark_key = f"intake_named_remark_{sr_no}"
        name_col, method_col, remark_col, add_col = st.columns([2, 2, 2, 1])
        with name_col:
            st.text_input("Test name", key=name_key, placeholder="Test name")
        with method_col:
            st.text_input(
                "Method (optional)",
                key=method_key,
                placeholder="Method, if any",
            )
        with remark_col:
            st.text_input(
                "Remark (optional)",
                key=remark_key,
                placeholder="Remark for this sample, if any",
            )
        with add_col:
            if st.button("Add this test", key=f"intake_named_add_{sr_no}"):
                name = str(st.session_state.get(name_key, "") or "").strip()
                method = str(st.session_state.get(method_key, "") or "").strip()
                remark = str(st.session_state.get(remark_key, "") or "").strip()
                if not name:
                    st.error("Enter the test name.")
                    return
                rows = list(st.session_state.get(list_key) or [])
                if any(
                    str(row.get("name") or "").strip().lower() == name.lower()
                    for row in rows
                ):
                    st.error(f"{name} is already on this sample.")
                    return
                rows.append({"name": name, "method": method, "remark": remark})
                st.session_state[list_key] = rows
                st.session_state[name_key] = ""
                st.session_state[method_key] = ""
                st.session_state[remark_key] = ""
                st.rerun()
