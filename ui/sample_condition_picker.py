"""
ui/sample_condition_picker.py
-----------------------------
Searchable sample-condition picker. A new phrase is saved on Other (custom).
"""

from __future__ import annotations

import streamlit as st

from services.sample_condition_master import (
    get_or_create_sample_condition,
    search_sample_conditions,
)

CONDITION_OTHER = "Other (custom)"


def _default_choice(stored_value: str, option_texts: list[str]) -> str:
    stored = (stored_value or "").strip()
    if not stored:
        return ""
    if stored in option_texts:
        return stored
    return CONDITION_OTHER


def render_sample_condition_picker(
    key_prefix: str,
    stored_value: str,
    *,
    search_label: str = "Search condition",
    select_label: str = "Sample condition",
    custom_label: str = "Condition text",
    disabled: bool = False,
) -> tuple[str, str, str]:
    """
    Render search, select, and the condition text box.

    Returns ``(selectbox_choice, custom_text, search_text)``.
    """
    prefix = (key_prefix or "cond").strip()
    search_key = f"{prefix}_condition_search"
    search_kwargs: dict = {}
    if search_key not in st.session_state:
        search_kwargs["value"] = ""
    search_q = st.text_input(
        search_label,
        key=search_key,
        disabled=disabled,
        help=(
            "Type to filter saved conditions. Leave empty to show the full list. "
            "If Sample condition is Other (custom) and Condition text is empty, "
            "this text is saved."
        ),
        **search_kwargs,
    )
    matches = search_sample_conditions(search_q, limit=40)
    option_texts = [o.condition_text for o in matches]
    stored = (stored_value or "").strip()
    if stored and stored not in option_texts:
        option_texts = [stored] + option_texts
    select_key = f"{prefix}_condition_select"
    session_choice = str(st.session_state.get(select_key, "") or "").strip()
    if (
        session_choice
        and session_choice != CONDITION_OTHER
        and session_choice not in option_texts
    ):
        option_texts = [session_choice] + option_texts

    select_options = [""] + option_texts + [CONDITION_OTHER]
    default_choice = _default_choice(stored, option_texts)
    index = (
        select_options.index(default_choice)
        if default_choice in select_options
        else 0
    )
    select_kwargs: dict = {}
    if select_key not in st.session_state:
        select_kwargs["index"] = index
    choice = st.selectbox(
        select_label,
        options=select_options,
        key=select_key,
        disabled=disabled,
        help="Pick a saved condition, or Other (custom) to save typed text.",
        **select_kwargs,
    )
    custom_key = f"{prefix}_condition_custom"
    custom_kwargs: dict = {}
    if custom_key not in st.session_state:
        custom_kwargs["value"] = stored if default_choice == CONDITION_OTHER else ""
    custom = st.text_input(
        custom_label,
        key=custom_key,
        disabled=disabled,
        help="Saved when Sample condition is Other (custom). If empty, Search condition is saved.",
        **custom_kwargs,
    )
    return choice, custom, search_q


def resolve_sample_condition_text(choice: str, custom: str, search: str = "") -> str:
    """Map picker output to condition text. Other creates a master row."""
    if (choice or "").strip() == CONDITION_OTHER:
        typed = (custom or "").strip() or (search or "").strip()
        return get_or_create_sample_condition(typed).condition_text
    cleaned = (choice or "").strip()
    if not cleaned:
        raise ValueError("Sample condition is required.")
    return cleaned


def optional_sample_condition_text(choice: str, custom: str, search: str = "") -> str:
    """A blank picker stays blank and does not create a row."""
    selected = (choice or "").strip()
    typed = (custom or "").strip() or (search or "").strip()
    if selected == CONDITION_OTHER:
        if not typed:
            return ""
        return get_or_create_sample_condition(typed).condition_text
    return selected


def condition_text_from_prefix(key_prefix: str, fallback: str = "") -> str:
    """Read a rendered picker from session state. Falls back when it was not shown."""
    prefix = (key_prefix or "cond").strip()
    select_key = f"{prefix}_condition_select"
    if select_key not in st.session_state:
        return (fallback or "").strip()
    choice = str(st.session_state.get(select_key, "") or "")
    custom = str(st.session_state.get(f"{prefix}_condition_custom", "") or "")
    search = str(st.session_state.get(f"{prefix}_condition_search", "") or "")
    return optional_sample_condition_text(choice, custom, search)
