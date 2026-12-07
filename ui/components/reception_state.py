def should_clear_ctr_form_on_mode_change(old_mode: str, new_mode: str) -> bool:
    """Clear intake draft only when switching between new registration and edit."""
    intake_modes = {RECEPTION_TAB_NEW, RECEPTION_TAB_EDIT}
    return (
        old_mode in intake_modes
        and new_mode in intake_modes
        and old_mode != new_mode
    )
def apply_reception_workspace_selection(current_workspace: str) -> None:
    """Update Reception navigation once per rerun when workspace radio changes."""
    current = str(current_workspace or RECEPTION_TAB_NEW)
    previous = str(
        st.session_state.get("_reception_tab_last")
        or st.session_state.get("_reception_mode_last")
        or RECEPTION_TAB_NEW
    )
    if previous != current:
        mark_reception_tab(current)
    else:
        st.session_state["reception_tab"] = current
        st.session_state["_reception_tab_last"] = current
        st.session_state["_reception_mode_last"] = current
def mark_reception_tab(tab_name: str) -> None:
    """Track active Reception tab; persist/clear CTR draft on tab switches."""
    new_mode = str(tab_name or RECEPTION_TAB_NEW)
    old_mode = str(
        st.session_state.get("_reception_tab_last")
        or st.session_state.get("_reception_mode_last")
        or RECEPTION_TAB_NEW
    )
    if old_mode == RECEPTION_TAB_NEW and new_mode != RECEPTION_TAB_NEW:
        persist_sample_editor_state()
    if should_clear_ctr_form_on_mode_change(old_mode, new_mode):
        clear_ctr_form_state()
    st.session_state["_reception_tab_last"] = new_mode
    st.session_state["_reception_mode_last"] = new_mode
    st.session_state["reception_tab"] = new_mode
def handle_reception_mode_change() -> None:
    """Legacy radio on_change — delegates to mark_reception_tab."""
    mark_reception_tab(
        str(st.session_state.get("reception_mode") or RECEPTION_TAB_NEW)
    )
def handle_reception_tab_change() -> None:
    """Tab/select on_change — delegates to mark_reception_tab."""
    mark_reception_tab(str(st.session_state.get("reception_tab") or RECEPTION_TAB_NEW))
def food_intake_packages_ready(
    rows: list[dict],
    category: str,
    *,
    session: Optional[dict] = None,
) -> tuple[bool, list[str]]:
    """
    True when at least one named Food sample row exists (tests validated on save).
    """
    from services.protocols.test_catalog import CATEGORY_FOOD, normalize_category
    from services.sample_categories import category_select_options

    if normalize_category(category) != CATEGORY_FOOD:
        return True, []

    _ = session
    has_named_row = False
    cat_options = category_select_options()
    cat_key_by_label = {lbl: key for key, lbl in cat_options}

    for row in rows:
        if not _sample_row_nonempty(row):
            continue
        row_category = _category_key_from_row(row, cat_key_by_label)
        if normalize_category(row_category) != CATEGORY_FOOD:
            continue
        sample_name = _cell_text(row.get("Name of sample")).strip()
        if not sample_name:
            continue
        has_named_row = True

    if not has_named_row:
        return False, ["Enter at least one sample product name in the table below"]

    return True, []
def intake_auto_test_keys_for_row(
    row: dict,
    cat_key_by_label: dict[str, str],
) -> list[str]:
    """Fixed-catalog test keys for Water/Micro rows (empty for other categories)."""
    from services.protocols.test_catalog import (
        CATEGORY_MICRO,
        CATEGORY_WATER,
        default_test_keys_for_category,
        normalize_category,
    )

    row_category = normalize_category(_category_key_from_row(row, cat_key_by_label))
    if row_category == CATEGORY_WATER:
        return list(default_test_keys_for_category(CATEGORY_WATER))
    if row_category == CATEGORY_MICRO:
        return list(default_test_keys_for_category(CATEGORY_MICRO))
    return []
def ctr_section_numbers(
    *,
    sample_first: bool,
    include_customer_picker: bool,
    filter_category: str,
    food_package_first: bool = False,
) -> dict[str, int]:
    """Sequential section numbers matching on-screen display order in collect_form."""
    from services.protocols.test_catalog import CATEGORY_FOOD, normalize_category

    include_test_selection = normalize_category(filter_category) == CATEGORY_FOOD
    _ = sample_first  # legacy parameter

    order = ["category"]
    if food_package_first and include_test_selection:
        if include_customer_picker:
            order.append("customer_lookup")
        order.extend(
            [
                "customer_details",
                "contact_persons",
                "request_details",
                "lab_code",
                "sample_table",
                "test_selection",
            ]
        )
    else:
        if include_customer_picker:
            order.append("customer_lookup")
        order.extend(
            [
                "customer_details",
                "contact_persons",
                "request_details",
                "lab_code",
                "sample_table",
            ]
        )
        if include_test_selection:
            order.append("test_selection")
    order.append("lab_workflow")

    return {name: index + 1 for index, name in enumerate(order)}
