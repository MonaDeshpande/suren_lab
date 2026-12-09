"""
ui/test_remark_rows.py
----------------------
Optional remark for each selected test on this sample only.
"""

from __future__ import annotations

import streamlit as st

from services.protocols.test_catalog import get_test


def remark_state_key(sr_no: int, test_key: str) -> str:
    return f"intake_remark_{sr_no}_{test_key}"


def _test_label(test_key: str) -> str:
    try:
        return get_test(test_key).name
    except KeyError:
        return test_key


def remark_section_open(sr_no: int, test_keys: list[str]) -> bool:
    """Open when this sample already has a remark on a selected test."""
    seen: set[str] = set()
    for raw in test_keys:
        test_key = (raw or "").strip()
        if not test_key or test_key in seen:
            continue
        seen.add(test_key)
        if str(st.session_state.get(remark_state_key(sr_no, test_key), "") or "").strip():
            return True
    return False


def render_test_remark_rows(sr_no: int, test_keys: list[str], *, locked: bool) -> None:
    """One optional remark per selected test. Empty stays empty."""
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

    st.caption(
        "Optional, and only for this sample. "
        "Leave it blank when there is nothing specific to say. "
        "A remark entered here is printed in the Remark column of Review of Request. "
        "It is not kept for the next sample of the same product."
    )
    for test_key in keys:
        label = _test_label(test_key)
        st.text_input(
            f"{label} — remark (optional)",
            key=remark_state_key(sr_no, test_key),
            placeholder="Remark for this sample, if any",
            disabled=locked,
        )
