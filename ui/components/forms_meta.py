def render_customer_details_form(
    *,
    section_no: int = 1,
    show_gst_autoload: bool = True,
    show_contact_controls: bool = True,
) -> int:
    """
    Editable customer + contact fields (shared by CTR intake and customer master).

    Returns active contact-person count.
    ``show_contact_controls=False`` when the caller draws those buttons itself
    (required inside ``st.form``, which cannot contain ``st.button``).
    """
    render_section_title(
        f"{section_no}. Customer details",
        "Saved to PostgreSQL. GST is optional; when provided it is the unique lookup key.",
    )
    c1, c2 = st.columns(2)
    with c1:
        st.text_input(
            "Customer Name *",
            key="f_customer_name",
        )
    with c2:
        st.text_area("Customer Address *", height=100, key="f_address")

    if show_contact_controls:
        contact_count = _render_contact_controls()
    else:
        contact_count = int(st.session_state.get("ctr_contact_count", 1) or 1)
        contact_count = max(1, min(contact_count, MAX_CONTACTS))

    render_section_title(
        f"{section_no + 1}. Contact persons",
        "Up to five contacts. Contact 1 name is required.",
    )
    for i in range(1, contact_count + 1):
        cc1, cc2 = st.columns(2)
        with cc1:
            st.text_input(
                f"Contact {i} — Name" + (" *" if i == 1 else " (optional)"),
                key=f"ctr_c{i}_name",
            )
        with cc2:
            st.text_input(
                f"Contact {i} — Email ID (optional)",
                key=f"ctr_c{i}_email",
            )

    c3, c4 = st.columns(2)
    with c3:
        st.text_input(
            "Contact Number *",
            key="f_contact_number",
            help="Primary phone number for the customer.",
        )
    with c4:
        st.text_input(
            "GST Number (optional)",
            key="f_gst_number",
            on_change=_on_gst_lookup if show_gst_autoload else None,
            help=(
                "Optional. Enter a saved 15-character GSTIN to auto-load "
                "name, address, and contacts."
                if show_gst_autoload
                else "Optional. Use customer lookup above to load a saved GSTIN."
            ),
        )
        if show_gst_autoload:
            gst_autoload_msg = st.session_state.get("customer_gst_autoload_msg")
            if gst_autoload_msg:
                st.info(gst_autoload_msg)
    return contact_count
def edit_reason_field(
    key: str = "edit_reason",
    *,
    label: str = "Reason for edit *",
    help_text: str = (
        "Required when changing existing customer or request data "
        "(minimum 10 characters)."
    ),
) -> str:
    """Render a mandatory edit-reason textarea."""
    return st.text_area(
        label,
        key=key,
        height=80,
        help=help_text,
        placeholder="Describe why this change is being made…",
    )
def require_edit_reason(reason: str) -> bool:
    """
    Show Streamlit error when edit reason is invalid.

    Returns True when valid, False after st.error (caller should return).
    """
    try:
        validate_edit_reason(reason)
        return True
    except ValueError as exc:
        st.error(str(exc))
        return False
def _bool_to_yn(value: Optional[bool]) -> str:
    if value is True:
        return "Yes"
    if value is False:
        return "No"
    return "Not specified"
_CTR_TABLE_COLUMNS = (
    "Sr. No",
    "Category",
    "Name of sample",
    "Code/batch no.",
    "Sample qty.",
    "Parameters",
    "_category_other",
    "_sample_id",
    "_status",
)
_CTR_TEXT_COLUMNS = (
    "Category",
    "Name of sample",
    "Code/batch no.",
    "Sample qty.",
    "Parameters",
    "_category_other",
    "_status",
)
_SAMPLE_EDITOR_KEY = "sample_editor"
_SAMPLE_EDITOR_WIDGET_KEY = "sample_editor_widget"
_SAMPLE_EDITOR_LIVE_KEY = "sample_editor_live"
INTAKE_PACKAGE_APPLY_STACK_KEY = "intake_package_apply_stack"
