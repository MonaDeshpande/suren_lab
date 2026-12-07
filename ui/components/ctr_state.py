def clear_ctr_form_state() -> None:
    """Remove CTR intake widget keys so a fresh form can be created."""
    prefixes = (
        "f_",
        "ctr_c",
        "workflow_",
        "custom_tests_sr_",
        "intake_",
        "verify_",
        "test_package_type_",
        "parameters_other_",
        "food_parameters_",
        "cust_master_",
        "ctr_edit_",
        "sample_row_",
    )
    exact = {
        "_prefill_request_key",
        "_prefill_customer_key",
        "_prefill_contacts_key",
        "_gst_autoload_last",
        "customer_gst_autoload_msg",
        "sample_category_select",
        "ctr_contact_count",
        _SAMPLE_EDITOR_KEY,
        _SAMPLE_EDITOR_LIVE_KEY,
        _SAMPLE_EDITOR_WIDGET_KEY,
    }
    for key in list(st.session_state.keys()):
        if key in exact or key.startswith(prefixes):
            st.session_state.pop(key, None)
