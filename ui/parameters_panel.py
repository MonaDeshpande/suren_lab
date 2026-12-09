"""
ui/parameters_panel.py
----------------------
Reception library of methods of analysis saved on each catalog test.
"""

from __future__ import annotations

import streamlit as st

from services.protocols.test_catalog import (
    CATEGORY_FOOD,
    CATEGORY_MICRO,
    CATEGORY_WATER,
    list_tests_for_select,
)
from services.test_methods import (
    add_method,
    catalog_method_text,
    deactivate_method,
    list_active_methods,
    update_method,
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


def _add_method_from_form() -> None:
    """Save the new method before the text box is created again."""
    test_key = str(st.session_state.get("_method_tab_test_key", "") or "")
    try:
        add_method(test_key, str(st.session_state.get("method_tab_new", "") or ""))
    except ValueError as exc:
        st.session_state["_method_tab_error"] = str(exc)
        return
    st.session_state["_method_tab_error"] = ""
    st.session_state["_method_tab_clear"] = True


def render_methods_panel() -> None:
    """Add, rename, and delete methods of analysis for a catalog test."""
    if st.session_state.pop("_method_tab_clear", False):
        st.session_state["method_tab_new"] = ""
    render_section_title(
        "Method of analysis",
        "Save a method of analysis for a test. "
        "It is offered the next time that test is selected on a sample. "
        "The catalog method stays available there as a suggestion until it is saved here.",
    )
    options = _test_options()
    if not options:
        st.info("No tests are available.")
        return
    labels = [label for _key, label in options]
    label_to_key = {label: key for key, label in options}
    choice = st.selectbox("Test", options=labels, key="method_tab_test")
    test_key = label_to_key[choice]
    st.session_state["_method_tab_test_key"] = test_key
    saved = list_active_methods(test_key)
    suggestion = catalog_method_text(test_key)
    if suggestion and suggestion.lower() not in {text.lower() for text in saved}:
        st.caption(f"Catalog method: {suggestion}")
    if not saved:
        st.caption("No methods saved for this test yet.")
    for method_text in saved:
        with st.container(border=True):
            st.markdown(f"**{method_text}**")
            edit_key = f"method_tab_edit_{test_key}_{method_text}"
            st.session_state.setdefault(edit_key, method_text)
            st.text_input(
                "Method of analysis",
                key=edit_key,
                label_visibility="collapsed",
                placeholder="Method of analysis",
            )
            save_col, delete_col = st.columns(2)
            with save_col:
                if st.button("Save method", key=f"method_tab_save_{test_key}_{method_text}"):
                    try:
                        update_method(
                            test_key,
                            method_text,
                            str(st.session_state.get(edit_key, "") or ""),
                        )
                    except ValueError as exc:
                        st.error(str(exc))
                    else:
                        st.rerun()
            with delete_col:
                if st.button("Delete", key=f"method_tab_delete_{test_key}_{method_text}"):
                    try:
                        deactivate_method(test_key, method_text)
                    except ValueError as exc:
                        st.error(str(exc))
                    else:
                        st.rerun()

    st.divider()
    st.text_input(
        "New method of analysis",
        key="method_tab_new",
        placeholder="Method of analysis for this test",
    )
    st.button(
        "Add method",
        type="primary",
        key="method_tab_add",
        on_click=_add_method_from_form,
    )
    add_error = str(st.session_state.get("_method_tab_error", "") or "")
    if add_error:
        st.error(add_error)
