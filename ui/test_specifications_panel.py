"""
ui/test_specifications_panel.py
-------------------------------
Admin deactivates a specification that was typed by mistake.
"""

from __future__ import annotations

import streamlit as st

from services.protocols.test_catalog import (
    CATEGORY_FOOD,
    CATEGORY_MICRO,
    CATEGORY_WATER,
    list_tests_for_select,
)
from services.test_specifications import (
    deactivate_specification,
    list_active_specifications,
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


def render_test_specifications_panel() -> None:
    """List active specifications for one test and deactivate a mistaken line."""
    render_section_title(
        "Saved specifications",
        "Reviewers type these lines and save them on a test. "
        "They choose one line when making a food report. "
        "Deactivate a line that was typed by mistake. The test stays available.",
    )
    options = _test_options()
    if not options:
        st.info("No tests are available.")
        return
    labels = [label for _key, label in options]
    label_to_key = {label: key for key, label in options}
    choice = st.selectbox("Test", options=labels, key="spec_lib_test")
    test_key = label_to_key[choice]
    saved = list_active_specifications(test_key)
    if not saved:
        st.caption("No specifications saved for this test.")
        return
    for index, text in enumerate(saved):
        with st.container(border=True):
            text_col, action_col = st.columns([5, 1])
            text_col.write(text)
            if action_col.button("Deactivate", key=f"spec_lib_off_{test_key}_{index}"):
                try:
                    deactivate_specification(test_key, text)
                except ValueError as exc:
                    st.error(str(exc))
                else:
                    st.rerun()
