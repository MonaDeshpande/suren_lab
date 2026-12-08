"""
ui/test_parameter_rows.py
-------------------------
Parameter name for each selected test on a sample.
"""

from __future__ import annotations

import streamlit as st

from services.protocols.test_catalog import get_test
from services.test_parameters import default_parameter_text, parameter_choices

_BLANK = ""


def parameter_state_key(sr_no: int, test_key: str) -> str:
    return f"intake_parameter_{sr_no}_{test_key}"


def _test_label(test_key: str) -> str:
    try:
        return get_test(test_key).name
    except KeyError:
        return test_key


def render_test_parameter_rows(sr_no: int, test_keys: list[str]) -> None:
    """One parameter name per selected test. The default fills an empty choice."""
    keys: list[str] = []
    seen: set[str] = set()
    for key in test_keys:
        text = (key or "").strip()
        if not text or text in seen:
            continue
        seen.add(text)
        keys.append(text)
    if not keys:
        return

    st.markdown("**Parameter for each test**")
    st.caption(
        "The default name is filled in when this test is selected. "
        "Pick another saved name, or type the parameter for this sample. "
        "Review of Request prints the test name in the Parameters column "
        "and the method in Methods. "
        "The test name on the CTR stays the test name."
    )
    for test_key in keys:
        label = _test_label(test_key)
        text_key = parameter_state_key(sr_no, test_key)
        if text_key not in st.session_state:
            st.session_state[text_key] = default_parameter_text(test_key)
        options = [_BLANK] + parameter_choices(test_key)
        current = str(st.session_state.get(text_key, _BLANK) or "")
        if current and current not in options:
            options.append(current)
        pick_key = f"intake_parameter_pick_{sr_no}_{test_key}"
        if pick_key not in st.session_state:
            st.session_state[pick_key] = current if current in options else _BLANK
        picked_now = str(st.session_state.get(pick_key, _BLANK) or "")
        if picked_now not in options:
            options.append(picked_now)
        last_key = f"intake_parameter_picked_{sr_no}_{test_key}"
        with st.container(border=True):
            st.selectbox(
                f"{label} — saved parameters",
                options=options,
                format_func=lambda value: "— no parameter —" if not value else value,
                key=pick_key,
            )
            picked = str(st.session_state.get(pick_key, _BLANK) or "")
            if last_key in st.session_state and st.session_state.get(last_key) != picked:
                st.session_state[text_key] = picked
            st.session_state[last_key] = picked
            st.text_input(
                f"Parameter for {label}",
                key=text_key,
                placeholder=f"Parameter for {label}",
            )
