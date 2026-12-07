"""
ui/customer_master_panel.py
-----------------------------
Standalone customer master CRUD for Reception (Tab 2).
"""

from __future__ import annotations

import streamlit as st

from services.customers import (
    MAX_CONTACTS,
    Customer,
    count_active_requests_for_customer,
    customer_data_changed,
    get_customer_by_gst,
    get_customer_by_id,
    gst_ready_for_lookup,
    hard_delete_customer,
    list_customers_with_same_name,
    upsert_customer,
)
from ui.components import (
    apply_customer_to_session,
    customer_picker,
    customer_picker_keys,
    customer_picker_option_label,
    edit_reason_field,
    read_customer_from_session,
    render_customer_details_form,
    render_section_title,
    require_edit_reason,
)

NEW_CUSTOMER_CHOICE = "— New customer —"


def is_new_customer_choice(choice: str | None) -> bool:
    """True when the lookup box is on a new customer rather than a saved row."""
    return not choice or choice == NEW_CUSTOMER_CHOICE


def resolve_customer_master_edit(
    *,
    creating_new: bool,
    gst_customer: Customer | None,
    loaded_customer: Customer | None,
) -> tuple[Customer | None, bool]:
    """
    Decide whether the Customers form is updating an existing row.

    A GST match is an update even from the new-customer choice. An explicit
    load on this screen is an update. A leftover prefill id is not, and is
    intentionally absent from this function.
    """
    if gst_customer is not None:
        return gst_customer, True
    if not creating_new and loaded_customer is not None:
        return loaded_customer, True
    return None, False


def assign_save_customer_id(
    customer: Customer,
    existing_record: Customer | None,
) -> Customer:
    """Point the save at the matched row, or clear the id so save inserts."""
    if existing_record is None or existing_record.id is None:
        customer.id = None
    else:
        customer.id = existing_record.id
    return customer


def blank_customer_form_state(session_state: dict) -> None:
    """Clear customer and contact widget keys so the next entry is a create."""
    session_state["_prefill_customer_key"] = "new"
    session_state.pop("_prefill_contacts_key", None)
    session_state["f_customer_name"] = ""
    session_state["f_address"] = ""
    session_state["f_contact_number"] = ""
    session_state["f_gst_number"] = ""
    session_state.pop("_gst_autoload_last", None)
    session_state.pop("customer_gst_autoload_msg", None)
    session_state["ctr_contact_count"] = 1
    for i in range(1, MAX_CONTACTS + 1):
        session_state[f"ctr_c{i}_name"] = ""
        session_state[f"ctr_c{i}_email"] = ""
    session_state.pop("cust_master_edit_reason", None)


def clear_loaded_customer_for_new_entry(
    session_state: dict,
    *,
    creating_new: bool,
) -> bool:
    """
    Drop a loaded customer when the picker is on New customer.

    Returns True when the form fields were cleared. A later call in the same
    new-customer session does not clear again, so typed values stay.
    """
    if not creating_new:
        return False
    had_id = session_state.get("cust_master_customer_id")
    session_state.pop("cust_master_customer_id", None)
    if not had_id:
        return False
    blank_customer_form_state(session_state)
    return True


def _select_loaded_customer(customer: Customer) -> None:
    """Keep the lookup box on this customer so a reload is not treated as new."""
    keys = customer_picker_keys("cust_master_")
    results = list(st.session_state.get(keys["results"]) or [])
    if not any(getattr(row, "id", None) == customer.id for row in results):
        results.insert(0, customer)
    st.session_state[keys["results"]] = results
    query = str(st.session_state.get(keys["search_q"]) or "")
    st.session_state[keys["prev_q"]] = query
    st.session_state[keys["select"]] = customer_picker_option_label(customer)


def _validate_customer_for_save(customer) -> list[str]:
    errors: list[str] = []
    if not (customer.customer_name or "").strip():
        errors.append("Customer name is required.")
    if not (customer.address or "").strip():
        errors.append("Address is required.")
    if not (customer.contact_number or "").strip():
        errors.append("Contact number is required.")
    contacts = customer.resolved_contacts()
    if not contacts or not (contacts[0].contact_name or "").strip():
        errors.append("Contact 1 name is required.")
    return errors


def render_customer_master_panel(actor) -> None:
    """Register or update permanent customers independent of sample intake."""
    render_section_title(
        "Customer master",
        "Save customer details and contact persons anytime. "
        "Use **New sample registration** to link a saved customer to a test request.",
    )

    notice = st.session_state.pop("cust_master_notice", None)
    if notice:
        st.success(notice)

    picker_keys = customer_picker_keys("cust_master_")
    if st.session_state.pop("cust_master_reset_form", None):
        blank_customer_form_state(st.session_state)
        st.session_state.pop("cust_master_customer_id", None)
        st.session_state[picker_keys["select"]] = NEW_CUSTOMER_CHOICE

    pending_id = st.session_state.pop("cust_master_pending_load_id", None)
    if pending_id:
        st.session_state["cust_master_customer_id"] = int(pending_id)
        st.session_state.pop("_prefill_customer_key", None)
        pending_customer = get_customer_by_id(int(pending_id))
        if pending_customer is not None:
            apply_customer_to_session(pending_customer)
            _select_loaded_customer(pending_customer)

    picked = customer_picker(
        lookup_no=1,
        customer_details_no=2,
        key_prefix="cust_master_",
    )
    choice = st.session_state.get(picker_keys["select"])
    prev_choice = st.session_state.get("cust_master_applied_select")
    creating_new = is_new_customer_choice(choice)
    if pending_id:
        creating_new = False
        st.session_state["cust_master_applied_select"] = choice
    elif creating_new:
        clear_loaded_customer_for_new_entry(
            st.session_state,
            creating_new=True,
        )
        st.session_state["cust_master_applied_select"] = NEW_CUSTOMER_CHOICE
    elif picked is not None:
        # The lookup selection is the explicit load. A shared prefill id must
        # not skip that, or the form stays a create and hides the edit reason.
        st.session_state["cust_master_customer_id"] = picked.id
        if (
            prev_choice != choice
            or st.session_state.get("_prefill_customer_key") != picked.id
        ):
            apply_customer_to_session(picked)
        st.session_state["cust_master_applied_select"] = choice
    elif st.session_state.get("cust_master_customer_id"):
        existing = get_customer_by_id(int(st.session_state["cust_master_customer_id"]))
        if (
            existing is not None
            and st.session_state.get("_prefill_customer_key") != existing.id
        ):
            apply_customer_to_session(existing)

    st.divider()
    contact_count = int(st.session_state.get("ctr_contact_count", 1) or 1)
    contact_count = max(1, min(contact_count, MAX_CONTACTS))

    draft = read_customer_from_session(contact_count=contact_count)
    gst_customer = None
    if gst_ready_for_lookup(draft.gst_number):
        gst_customer = get_customer_by_gst(draft.gst_number)
    loaded_customer = None
    loaded_id = st.session_state.get("cust_master_customer_id")
    if not creating_new and loaded_id:
        loaded_customer = get_customer_by_id(int(loaded_id))
    existing_record, editing_existing = resolve_customer_master_edit(
        creating_new=creating_new,
        gst_customer=gst_customer,
        loaded_customer=loaded_customer,
    )

    dup_name = (draft.customer_name or "").strip()
    if dup_name:
        dupes = list_customers_with_same_name(
            dup_name,
            exclude_id=existing_record.id if existing_record is not None else None,
        )
        if dupes:
            st.warning(
                f"**{len(dupes)} other active customer record(s)** share this name. "
                "Edit the correct one or delete duplicate copies below."
            )
            for dup in dupes:
                c1, c2, c3 = st.columns([3, 1, 1])
                with c1:
                    gst = (dup.gst_number or "").strip()
                    st.caption(
                        f"ID #{dup.id} — {dup.customer_name}"
                        + (f" · GST {gst}" if gst else " · no GST")
                    )
                with c2:
                    if st.button("Edit", key=f"cust_dup_edit_{dup.id}"):
                        st.session_state["cust_master_pending_load_id"] = dup.id
                        st.rerun()
                with c3:
                    req_n = count_active_requests_for_customer(dup.id)
                    confirm_key = f"cust_dup_del_confirm_{dup.id}"
                    if st.session_state.get(confirm_key):
                        if st.button("Confirm delete", key=f"cust_dup_del_yes_{dup.id}"):
                            try:
                                kept = hard_delete_customer(dup.id, actor=actor)
                                st.session_state.pop(confirm_key, None)
                                if st.session_state.get("cust_master_customer_id") == dup.id:
                                    st.session_state.pop("cust_master_customer_id", None)
                                st.success(
                                    f"Deleted customer ID #{dup.id}. "
                                    f"{kept} saved request(s) kept with snapshot details."
                                )
                                st.rerun()
                            except Exception as exc:  # noqa: BLE001
                                st.error(str(exc))
                        if st.button("Cancel", key=f"cust_dup_del_no_{dup.id}"):
                            st.session_state.pop(confirm_key, None)
                            st.rerun()
                    elif st.button("Delete client", key=f"cust_dup_del_{dup.id}"):
                        st.session_state[confirm_key] = True
                        st.rerun()

    # Enter in a text box must not save. enter_to_submit=False requires a click
    # on Save customer. Widget values are copied back only on the next run,
    # before the boxes are created.
    with st.form("cust_master_save_form", enter_to_submit=False, border=False):
        contact_count = render_customer_details_form(
            section_no=2,
            show_gst_autoload=False,
            show_contact_controls=False,
        )
        add_col, remove_col, _spacer = st.columns([1, 1, 4])
        with add_col:
            add_contact = st.form_submit_button(
                "Add contact person",
                disabled=contact_count >= MAX_CONTACTS,
                use_container_width=True,
            )
        with remove_col:
            remove_contact = st.form_submit_button(
                "Remove last contact",
                disabled=contact_count <= 1,
                use_container_width=True,
            )
        st.caption(
            f"Contact persons: {contact_count} of {MAX_CONTACTS} max. "
            "Each may have a different name and email."
        )
        edit_reason = ""
        if editing_existing:
            render_section_title(
                "Edit reason",
                "Required when updating an existing customer record.",
            )
            edit_reason = edit_reason_field(key="cust_master_edit_reason")
        save_clicked = st.form_submit_button("Save customer", type="primary")

    if add_contact:
        st.session_state["ctr_contact_count"] = min(contact_count + 1, MAX_CONTACTS)
        st.rerun()
    if remove_contact:
        st.session_state[f"ctr_c{contact_count}_name"] = ""
        st.session_state[f"ctr_c{contact_count}_email"] = ""
        st.session_state["ctr_contact_count"] = max(1, contact_count - 1)
        st.rerun()

    if save_clicked:
        customer = read_customer_from_session(contact_count=contact_count)
        assign_save_customer_id(customer, existing_record)
        errors = _validate_customer_for_save(customer)
        if errors:
            for err in errors:
                st.error(err)
            return
        needs_edit_reason = (
            existing_record is not None
            and customer_data_changed(existing_record, customer)
        )
        if needs_edit_reason and not require_edit_reason(edit_reason):
            return
        try:
            saved = upsert_customer(
                customer,
                edit_reason=edit_reason if needs_edit_reason else None,
                actor=actor,
            )
        except Exception as exc:  # noqa: BLE001
            st.error(str(exc))
            return
        gst = (saved.gst_number or "").strip()
        st.session_state["cust_master_notice"] = (
            f"Saved customer {saved.customer_name} (ID #{saved.id}"
            + (f", GST {gst}" if gst else "")
            + ")."
        )
        if existing_record is None:
            st.session_state["cust_master_reset_form"] = True
        else:
            st.session_state["cust_master_pending_load_id"] = saved.id
        st.rerun()
