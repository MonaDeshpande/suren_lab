"""
ui/test_specification_rows.py
-----------------------------
Reviewer picks one saved specification per test and can add another line.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from services.test_specifications import add_specification, list_active_specifications
from ui.reviewer_state import get_specs_df, set_specs_df

_BLANK = ""


def _save_new_specification(
    test_key: str,
    new_key: str,
    pending_key: str,
    error_key: str,
) -> None:
    """Save the typed line before the text box is created on this rerun."""
    try:
        saved_text = add_specification(
            test_key,
            str(st.session_state.get(new_key, "") or ""),
        )
    except ValueError as exc:
        st.session_state[error_key] = str(exc)
        return
    st.session_state[error_key] = ""
    st.session_state[new_key] = ""
    st.session_state[pending_key] = saved_text


def _library_key(row: pd.Series) -> str:
    key = str(row.get("Key") or "").strip()
    if key:
        return key
    return str(row.get("Test") or "").strip()


def render_food_specification_choices(sample_code: str) -> None:
    """One dropdown per food-report test, plus a box that saves a new line."""
    specs = get_specs_df(sample_code)
    if specs is None or getattr(specs, "empty", True):
        return
    if "Specification" not in specs.columns:
        return

    st.markdown("**Specification for each test**")
    st.caption(
        "Choose one saved specification for this report. "
        "A specification you add is saved on that test and shown the next time it is used. "
        "Leave the choice blank when this report should not print a specification."
    )
    working = specs.copy()
    changed = False
    for index, row in working.iterrows():
        test_key = _library_key(row)
        label = str(row.get("Test") or test_key or "Test").strip() or "Test"
        if not test_key:
            continue
        current = "" if row.get("Specification") is None else str(row.get("Specification")).strip()
        saved = list_active_specifications(test_key)
        options = [_BLANK] + saved
        if current and current not in options:
            options.append(current)
        pick_key = f"food_spec_pick_{sample_code}_{index}_{test_key}"
        pending_key = f"food_spec_pending_{sample_code}_{index}_{test_key}"
        pending = st.session_state.pop(pending_key, None)
        if pending and pending not in options:
            options.append(pending)
        if pending is not None and pending in options:
            st.session_state[pick_key] = pending
        elif pick_key not in st.session_state or st.session_state.get(pick_key) not in options:
            st.session_state[pick_key] = current if current in options else _BLANK

        new_key = f"food_spec_new_{sample_code}_{index}_{test_key}"
        error_key = f"food_spec_error_{sample_code}_{index}_{test_key}"
        with st.container(border=True):
            choice_col, new_col, add_col = st.columns([2.2, 2.2, 1.1])
            with choice_col:
                st.selectbox(
                    f"{label} — specification",
                    options=options,
                    format_func=lambda value: "— no specification —" if not value else value,
                    key=pick_key,
                )
            with new_col:
                st.text_input(
                    f"New specification for {label}",
                    key=new_key,
                    label_visibility="collapsed",
                    placeholder=f"Add a specification for {label}",
                )
            with add_col:
                st.button(
                    "Add specification",
                    key=f"food_spec_add_{sample_code}_{index}_{test_key}",
                    on_click=_save_new_specification,
                    args=(test_key, new_key, pending_key, error_key),
                )
            add_error = str(st.session_state.get(error_key, "") or "")
            if add_error:
                st.error(add_error)

        selected = str(st.session_state.get(pick_key, _BLANK) or "")
        if selected != current:
            working.at[index, "Specification"] = selected
            changed = True

    if changed:
        set_specs_df(sample_code, working)
        st.rerun()
