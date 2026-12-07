"""
ui/appearance_picker.py
-----------------------
Searchable appearance master picker for Analyst forms.
"""

from __future__ import annotations

import streamlit as st

from services.appearance_master import get_or_create_appearance, search_appearances

APPEARANCE_OTHER = "Other (custom)"


def _default_choice(stored_value: str, option_texts: list[str]) -> str:
    stored = (stored_value or "").strip()
    if not stored:
        return ""
    if stored in option_texts:
        return stored
    return APPEARANCE_OTHER


def render_appearance_picker(
    key_prefix: str,
    stored_value: str,
    *,
    search_label: str = "Search appearance",
    select_label: str = "Appearance",
    custom_label: str = "Appearance text",
    disabled: bool = False,
) -> tuple[str, str, str]:
    """
    Render search, select, and the appearance text box.

    The text box is always shown so it is present inside ``st.form`` before Save.
    Returns ``(selectbox_choice, custom_text, search_text)``.
    """
    prefix = (key_prefix or "app").strip()
    search_key = f"{prefix}_appearance_search"
    search_kwargs: dict = {}
    if search_key not in st.session_state:
        search_kwargs["value"] = ""
    search_q = st.text_input(
        search_label,
        key=search_key,
        disabled=disabled,
        help=(
            "Type to filter the master list. Leave empty to show recent entries. "
            "If Appearance is Other (custom) and Appearance text is empty, this text is saved."
        ),
        **search_kwargs,
    )
    matches = search_appearances(search_q, limit=40)
    option_texts = [o.appearance_text for o in matches]
    stored = (stored_value or "").strip()
    if stored and stored not in option_texts:
        option_texts = [stored] + option_texts
    select_key = f"{prefix}_appearance_select"
    session_choice = str(st.session_state.get(select_key, "") or "").strip()
    if (
        session_choice
        and session_choice != APPEARANCE_OTHER
        and session_choice not in option_texts
    ):
        option_texts = [session_choice] + option_texts

    select_options = [""] + option_texts + [APPEARANCE_OTHER]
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
        help="Pick from the master list, or Other (custom) to save typed text.",
        **select_kwargs,
    )
    custom_key = f"{prefix}_appearance_custom"
    custom_kwargs: dict = {}
    if custom_key not in st.session_state:
        custom_kwargs["value"] = stored if default_choice == APPEARANCE_OTHER else ""
    custom = st.text_input(
        custom_label,
        key=custom_key,
        disabled=disabled,
        help="Saved when Appearance is Other (custom). If empty, Search appearance is saved.",
        **custom_kwargs,
    )
    return choice, custom, search_q


def resolve_appearance_text(choice: str, custom: str, search: str = "") -> str:
    """Map picker output to canonical appearance text (creates master row if custom)."""
    if (choice or "").strip() == APPEARANCE_OTHER:
        typed = (custom or "").strip() or (search or "").strip()
        return get_or_create_appearance(typed).appearance_text
    cleaned = (choice or "").strip()
    if not cleaned:
        raise ValueError("Appearance text is required.")
    return cleaned


def appearance_text_from_prefix(key_prefix: str, fallback: str = "") -> str:
    """Read a rendered picker from session state. Falls back when it was not shown."""
    prefix = (key_prefix or "app").strip()
    select_key = f"{prefix}_appearance_select"
    if select_key not in st.session_state:
        return (fallback or "").strip()
    choice = str(st.session_state.get(select_key, "") or "")
    custom = str(st.session_state.get(f"{prefix}_appearance_custom", "") or "")
    search = str(st.session_state.get(f"{prefix}_appearance_search", "") or "")
    return optional_appearance_text(choice, custom, search)


def optional_appearance_text(choice: str, custom: str, search: str = "") -> str:
    """Reception variant: a blank picker stays blank and does not create a row."""
    selected = (choice or "").strip()
    typed = (custom or "").strip() or (search or "").strip()
    if selected == APPEARANCE_OTHER:
        if not typed:
            return ""
        return get_or_create_appearance(typed).appearance_text
    return selected
