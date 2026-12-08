"""
ui/parameters_panel.py
----------------------
Reception library of parameter names locked to each test, with one default.
"""

from __future__ import annotations

import streamlit as st

from services.protocols.test_catalog import (
    CATEGORY_FOOD,
    CATEGORY_MICRO,
    CATEGORY_WATER,
    list_tests_for_select,
)
from services.test_parameters import (
    add_parameter,
    deactivate_parameter,
    list_parameters,
    set_default_parameter,
    update_parameter,
)
from ui.components import render_section_title


def _test_options() -> list[tuple[str, str]]:
    seen: set[str] = set()
    options: list[tuple[str, str]] = []
    for category in (CATEGORY_FOOD, CATEGORY_WATER, CATEGORY_MICRO):
        for key, label in list_tests_for_select(category):
            if key in seen:
                continue
            seen.add(key)
            options.append((key, label))
    return options


def _add_parameter_from_form() -> None:
    """Save the new name before the text box is created again."""
    test_key = str(st.session_state.get("_param_tab_test_key", "") or "")
    try:
        add_parameter(
            test_key,
            str(st.session_state.get("param_tab_new", "") or ""),
            make_default=bool(st.session_state.get("param_tab_new_default", False)),
        )
    except ValueError as exc:
        st.session_state["_param_tab_error"] = str(exc)
        return
    st.session_state["_param_tab_error"] = ""
    st.session_state["_param_tab_clear"] = True


def render_parameters_panel() -> None:
    """Add, edit, and choose the default parameter for a catalog test."""
    if st.session_state.pop("_param_tab_clear", False):
        st.session_state["param_tab_new"] = ""
        st.session_state["param_tab_new_default"] = False
    render_section_title(
        "Parameters",
        "Save a parameter name for a test. "
        "Review of Request prints the test name in the Parameters column "
        "and the method in Methods. It is not added onto the test name. "
        "One name is the default. A new sample starts with that name, "
        "and reception can change it for that sample only.",
    )
    options = _test_options()
    if not options:
        st.info("No tests are available.")
        return
    labels = [label for _key, label in options]
    label_to_key = {label: key for key, label in options}
    choice = st.selectbox("Test", options=labels, key="param_tab_test")
    test_key = label_to_key[choice]
    st.session_state["_param_tab_test_key"] = test_key
    saved = list_parameters(test_key)
    if not saved:
        st.caption("No parameters saved for this test yet.")
    for row in saved:
        with st.container(border=True):
            title = row.parameter_text
            if row.is_default:
                st.markdown(f"**{title}** · default")
            else:
                st.markdown(f"**{title}**")
            edit_key = f"param_tab_edit_{row.id}"
            st.session_state.setdefault(edit_key, row.parameter_text)
            st.text_input(
                "Parameter name",
                key=edit_key,
                label_visibility="collapsed",
                placeholder="Parameter name",
            )
            save_col, default_col, delete_col = st.columns(3)
            with save_col:
                if st.button("Save name", key=f"param_tab_save_{row.id}"):
                    try:
                        update_parameter(
                            test_key,
                            row.parameter_text,
                            str(st.session_state.get(edit_key, "") or ""),
                        )
                    except ValueError as exc:
                        st.error(str(exc))
                    else:
                        st.rerun()
            with default_col:
                if row.is_default:
                    st.caption("Used when a sample selects this test.")
                elif st.button("Make default", key=f"param_tab_default_{row.id}"):
                    try:
                        set_default_parameter(test_key, row.parameter_text)
                    except ValueError as exc:
                        st.error(str(exc))
                    else:
                        st.rerun()
            with delete_col:
                if st.button("Delete", key=f"param_tab_delete_{row.id}"):
                    try:
                        deactivate_parameter(test_key, row.parameter_text)
                    except ValueError as exc:
                        st.error(str(exc))
                    else:
                        st.rerun()

    st.divider()
    st.text_input(
        "New parameter",
        key="param_tab_new",
        placeholder="Parameter name for this test",
    )
    st.checkbox(
        "Use this name as the default",
        key="param_tab_new_default",
    )
    st.button(
        "Add parameter",
        type="primary",
        key="param_tab_add",
        on_click=_add_parameter_from_form,
    )
    add_error = str(st.session_state.get("_param_tab_error", "") or "")
    if add_error:
        st.error(add_error)
