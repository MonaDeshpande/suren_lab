def customer_picker_option_label(customer: Customer) -> str:
    """Select-box label for one customer. Kept in one place so a reload can reselect it."""
    return (
        f"{customer.customer_name}  |  GST: {customer.gst_number}  (#{customer.id})"
    )
def customer_picker_keys(key_prefix: str = "ctr_") -> dict[str, str]:
    """Session/widget key names for a namespaced customer picker instance."""
    prefix = (key_prefix or "ctr_").strip()
    return {
        "search_q": f"{prefix}customer_search_q",
        "select": f"{prefix}customer_select",
        "prev_q": f"{prefix}_customer_search_prev_q",
        "results": f"{prefix}customer_search_results",
        "error": f"{prefix}customer_search_error",
    }
def _refresh_customer_search(key_prefix: str = "ctr_") -> None:
    """Run customer master search from the customer lookup box."""
    keys = customer_picker_keys(key_prefix)
    query = str(st.session_state.get(keys["search_q"]) or "")
    try:
        st.session_state[keys["results"]] = search_customers(query)
        st.session_state.pop(keys["error"], None)
    except Exception as exc:  # noqa: BLE001
        st.session_state[keys["error"]] = str(exc)
        st.session_state[keys["results"]] = []
def apply_customer_to_session(
    customer: Customer,
    *,
    autoload_msg: str | None = None,
) -> None:
    """Write permanent customer fields into CTR / customer-master widget keys."""
    _push_customer_to_session(customer, autoload_msg=autoload_msg)
def _push_customer_to_session(
    customer: Customer,
    *,
    autoload_msg: str | None = None,
) -> None:
    """Write permanent customer fields into CTR widget session keys."""
    selected_key = customer.id if customer.id is not None else "new"
    st.session_state["_prefill_customer_key"] = selected_key
    st.session_state["f_customer_name"] = customer.customer_name
    st.session_state["f_address"] = customer.address
    st.session_state["f_contact_number"] = customer.contact_number
    st.session_state["f_gst_number"] = customer.gst_number
    st.session_state["_gst_autoload_last"] = (customer.gst_number or "").strip().upper()
    _sync_contacts_prefill(customer)
    if autoload_msg:
        st.session_state["customer_gst_autoload_msg"] = autoload_msg
    else:
        st.session_state.pop("customer_gst_autoload_msg", None)
def _on_gst_lookup() -> None:
    """Auto-load permanent customer when a full GSTIN is entered in customer details."""
    gst_raw = str(st.session_state.get("f_gst_number") or "").strip()
    gst_norm = gst_raw.upper()
    if not gst_ready_for_lookup(gst_raw):
        if gst_norm != st.session_state.get("_gst_autoload_last"):
            st.session_state.pop("customer_gst_autoload_msg", None)
        return

    if gst_norm == st.session_state.get("_gst_autoload_last"):
        return

    try:
        existing = get_customer_by_gst(gst_raw)
    except Exception:  # noqa: BLE001
        st.session_state.pop("customer_gst_autoload_msg", None)
        return

    if existing is None:
        st.session_state["_gst_autoload_last"] = gst_norm
        st.session_state.pop("customer_gst_autoload_msg", None)
        return

    _push_customer_to_session(
        existing,
        autoload_msg=f"Loaded existing customer: {existing.customer_name}",
    )
def _resolved_customer_id(prefill: Customer, gst_number: str) -> Optional[int]:
    """Customer id for save — picker/GST autoload store id in session keys."""
    prefill_key = st.session_state.get("_prefill_customer_key")
    if isinstance(prefill_key, int):
        return prefill_key
    if prefill.id is not None:
        return prefill.id
    if gst_ready_for_lookup(gst_number):
        try:
            existing = get_customer_by_gst(gst_number)
        except Exception:  # noqa: BLE001
            return None
        if existing and existing.id is not None:
            return existing.id
    return None
def customer_picker(
    *,
    lookup_no: int,
    customer_details_no: int,
    key_prefix: str = "ctr_",
) -> Optional[Customer]:
    """
    Search / select an existing permanent customer.

    Returns
    -------
    Customer or None
        Selected customer to autofill the form, or None if user chose "New".
    """
    keys = customer_picker_keys(key_prefix)

    def _on_search_change() -> None:
        _refresh_customer_search(key_prefix)

    render_section_title(
        f"{lookup_no}. Existing customer lookup",
        "Search by GST or customer name — results update as you type. "
        f"Or enter a full 15-character GST in Section {customer_details_no} "
        "to auto-load saved details.",
    )

    query = st.text_input(
        "Search GST / customer name",
        placeholder="e.g. 27AAAAA0000A1Z5 or Acme Foods",
        key=keys["search_q"],
        on_change=_on_search_change,
    )

    prev_q = st.session_state.get(keys["prev_q"])
    if prev_q != query or keys["results"] not in st.session_state:
        st.session_state[keys["prev_q"]] = query
        _refresh_customer_search(key_prefix)

    search_error = st.session_state.get(keys["error"])
    if search_error:
        st.warning(f"Could not search customers: {search_error}")

    results: list[Customer] = st.session_state.get(keys["results"], [])
    if results:
        st.caption(
            f"{len(results)} customer(s) shown. Empty search lists recent customers."
        )

    options = ["— New customer —"] + [
        customer_picker_option_label(c) for c in results
    ]
    choice = st.selectbox("Select customer to autofill", options, key=keys["select"])

    if choice == "— New customer —" or not results:
        return None

    # Map label back to Customer object
    idx = options.index(choice) - 1
    selected = results[idx]
    # Re-fetch by id to ensure we have the latest DB row
    if selected.id is not None:
        fresh = get_customer_by_id(selected.id)
        return fresh or selected
    return selected
def _sync_contacts_prefill(prefill: Customer) -> None:
    """Keep up to five contact-person widget keys aligned with picker selection."""
    contacts = prefill.resolved_contacts()
    selected_key = prefill.id if prefill.id is not None else "new"
    contacts_key = f"contacts:{selected_key}"

    if st.session_state.get("_prefill_contacts_key") != contacts_key:
        st.session_state["_prefill_contacts_key"] = contacts_key
        st.session_state["ctr_contact_count"] = max(1, min(len(contacts), MAX_CONTACTS))
        for i in range(1, MAX_CONTACTS + 1):
            if i <= len(contacts):
                st.session_state[f"ctr_c{i}_name"] = contacts[i - 1].contact_name
                st.session_state[f"ctr_c{i}_email"] = contacts[i - 1].email
            else:
                st.session_state[f"ctr_c{i}_name"] = ""
                st.session_state[f"ctr_c{i}_email"] = ""

    st.session_state.setdefault("ctr_contact_count", 1)
    for i in range(1, MAX_CONTACTS + 1):
        default_name = contacts[i - 1].contact_name if i <= len(contacts) else ""
        default_email = contacts[i - 1].email if i <= len(contacts) else ""
        st.session_state.setdefault(f"ctr_c{i}_name", default_name)
        st.session_state.setdefault(f"ctr_c{i}_email", default_email)
def _sync_customer_prefill(prefill: Optional[Customer]) -> Customer:
    """
    Keep permanent customer fields in session_state so selecting a customer
    from the picker actually updates the form widgets.

    Streamlit only honours widget `value=` on first creation; after that we
    must write into st.session_state[key] when the selected customer changes.
    """
    empty = Customer(
        customer_name="",
        address="",
        contact_person="",
        contact_number="",
        email="",
        gst_number="",
    )
    p = prefill or empty
    selected_key = p.id if p.id is not None else "new"

    # When the picker selection changes, push values into widget session keys
    if st.session_state.get("_prefill_customer_key") != selected_key:
        if selected_key == "new":
            st.session_state["_prefill_customer_key"] = selected_key
            st.session_state["f_customer_name"] = p.customer_name
            st.session_state["f_address"] = p.address
            st.session_state["f_contact_number"] = p.contact_number
            st.session_state["f_gst_number"] = p.gst_number
            st.session_state.pop("_gst_autoload_last", None)
            st.session_state.pop("customer_gst_autoload_msg", None)
            _sync_contacts_prefill(p)
        else:
            _push_customer_to_session(p)

    # Ensure keys exist even on first run with no picker change
    for key, default in [
        ("f_customer_name", p.customer_name),
        ("f_address", p.address),
        ("f_contact_number", p.contact_number),
        ("f_gst_number", p.gst_number),
    ]:
        st.session_state.setdefault(key, default)

    _sync_contacts_prefill(p)

    return p
def _render_contact_controls() -> int:
    """Add/remove contact rows (max five). Returns active contact count."""
    count = int(st.session_state.get("ctr_contact_count", 1))
    count = max(1, min(count, MAX_CONTACTS))
    st.session_state["ctr_contact_count"] = count

    btn_add, btn_remove, _ = st.columns([1, 1, 4])
    with btn_add:
        if st.button(
            "Add contact person",
            disabled=count >= MAX_CONTACTS,
            use_container_width=True,
            key="ctr_add_contact",
        ):
            st.session_state["ctr_contact_count"] = count + 1
            st.rerun()
    with btn_remove:
        if st.button(
            "Remove last contact",
            disabled=count <= 1,
            use_container_width=True,
            key="ctr_remove_contact",
        ):
            st.session_state[f"ctr_c{count}_name"] = ""
            st.session_state[f"ctr_c{count}_email"] = ""
            st.session_state["ctr_contact_count"] = count - 1
            st.rerun()

    st.caption(
        f"Contact persons: {count} of {MAX_CONTACTS} max. "
        "Each may have a different name and email."
    )
    return count
def _read_contacts_from_session(count: int) -> list[ContactPerson]:
    contacts: list[ContactPerson] = []
    for i in range(1, count + 1):
        contacts.append(
            ContactPerson(
                position=i,
                contact_name=str(st.session_state.get(f"ctr_c{i}_name", "") or ""),
                email=str(st.session_state.get(f"ctr_c{i}_email", "") or ""),
            )
        )
    return contacts
def read_customer_from_session(
    *,
    contact_count: int | None = None,
    prefill: Customer | None = None,
) -> Customer:
    """Build a Customer from intake / customer-master widget session keys."""
    count = contact_count
    if count is None:
        count = int(st.session_state.get("ctr_contact_count", 1))
    count = max(1, min(int(count), MAX_CONTACTS))
    contacts = _read_contacts_from_session(count)
    primary = contacts[0] if contacts else ContactPerson()
    gst_number = str(st.session_state.get("f_gst_number", "") or "")
    p = prefill or Customer(
        customer_name="",
        address="",
        contact_person="",
        contact_number="",
        email="",
        gst_number="",
    )
    return Customer(
        id=_resolved_customer_id(p, gst_number),
        customer_name=str(st.session_state.get("f_customer_name", "") or ""),
        address=str(st.session_state.get("f_address", "") or ""),
        contact_person=(primary.contact_name or "").strip(),
        contact_number=str(st.session_state.get("f_contact_number", "") or ""),
        email=(primary.email or "").strip(),
        gst_number=gst_number,
        contacts=contacts,
    )
