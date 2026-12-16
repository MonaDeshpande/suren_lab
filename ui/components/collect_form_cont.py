            verify_ready_to_issue = _yn_choice_to_bool(
                str(st.session_state.get(f"verify_ready_to_issue_{sr_no}", "") or "")
            )
            verify_conformity_statement = _yn_choice_to_bool(
                str(
                    st.session_state.get(f"verify_conformity_statement_{sr_no}", "")
                    or ""
                )
            )
        from ui.appearance_picker import appearance_text_from_prefix
        from ui.sample_condition_picker import condition_text_from_prefix

        appearance = appearance_text_from_prefix(
            f"f_appearance_{sr_no}",
            fallback=(old_sample.appearance if old_sample is not None else "") or "",
        )
        verify_sample_condition = condition_text_from_prefix(
            f"f_condition_{sr_no}",
            fallback=verify_sample_condition,
        )

        def _saved_or_widget(key: str, saved):
            if key in st.session_state:
                return st.session_state.get(key)
            return saved

        saved_meta = old_sample if old_sample is not None else None
        mfg_date = _saved_or_widget(
            f"f_mfg_date_{sr_no}",
            getattr(saved_meta, "mfg_date", None),
        )
        best_before = _saved_or_widget(
            f"f_best_before_{sr_no}",
            getattr(saved_meta, "best_before", None),
        )
        sampling_date = _saved_or_widget(
            f"f_sampling_date_{sr_no}",
            getattr(saved_meta, "sampling_date", None),
        )
        sample_drawn_by = sample_drawn_by_for_save(
            str(
                _saved_or_widget(
                    f"f_sample_drawn_by_{sr_no}",
                    getattr(saved_meta, "sample_drawn_by", "") or "",
                )
                or ""
            )
        )
        done_key = f"f_sampling_done_by_{sr_no}"
        if done_key in st.session_state:
            row_sampling_by_lab = sampling_by_lab_for_save(
                str(st.session_state.get(done_key) or "")
            )
        else:
            row_sampling_by_lab = (
                getattr(saved_meta, "sampling_by_lab", None) if saved_meta else None
            )
        sampling_method = str(
            _saved_or_widget(
                f"f_sampling_method_{sr_no}",
                getattr(saved_meta, "sampling_method", "") or "",
            )
            or ""
        )
        sampling_location = str(
            _saved_or_widget(
                f"f_sampling_location_{sr_no}",
                getattr(saved_meta, "sampling_location", "") or "",
            )
            or ""
        )
        row_storage = storage_temperature_for_save(
            str(st.session_state.get(f"f_storage_temperature_{sr_no}", "") or ""),
            str(st.session_state.get(f"f_storage_temperature_other_{sr_no}", "") or ""),
        )
        package_cleared = bool(st.session_state.get(f"intake_package_cleared_{sr_no}"))
        inactive_keys = list(st.session_state.get(f"intake_inactive_keys_{sr_no}", []))
        purge_keys = list(st.session_state.get(f"intake_package_purge_{sr_no}", []))
        samples.append(
            SampleRow(
                id=sample_id,
                sr_no=sr_no,
                sample_name=_cell_text(row.get("Name of sample")),
                batch_code=_cell_text(row.get("Code/batch no.")),
                quantity=_cell_text(row.get("Sample qty.")),
                parameters=(
                    parameters_field if row_category != CATEGORY_MICRO else params_text
                ),
                appearance=appearance,
                mfg_date=mfg_date,
                best_before=best_before,
                sampling_date=sampling_date,
                sampling_location=sampling_location,
                sampling_method=sampling_method,
                sample_drawn_by=sample_drawn_by,
                test_keys=list(row_keys),
                category=row_category,
                status=status,
                assigned_analyst_id=assigned_analyst_id,
                assigned_micro_analyst_id=assigned_micro_analyst_id,
                protocol_no=protocol_no,
                report_format=report_format,
                tests_with_logo=tests_with_logo,
                tests_without_logo=tests_without_logo,
                tests_inactive=inactive_keys,
                package_purge_keys=purge_keys,
                package_cleared=package_cleared,
                package_id=(
                    None
                    if package_cleared
                    else (resolved.package_id if resolved else None)
                ),
                package_version_no=(
                    None
                    if package_cleared
                    else (resolved.package_version_no if resolved else None)
                ),
                package_type=None if package_cleared else (ptype if row_category == CATEGORY_FOOD else None),
                parameters_select=parameters_select if row_category == CATEGORY_FOOD else "",
                storage_temperature=row_storage,
                sampling_by_lab=row_sampling_by_lab,
                decision_rule=_yn_local(
                    str(st.session_state.get(f"f_decision_choice_{sr_no}", "") or "")
                ),
                service_type=str(
                    st.session_state.get(f"f_service_type_{sr_no}", "") or ""
                ),
                delivery_mode=format_delivery_modes(
                    st.session_state.get(f"f_delivery_mode_{sr_no}", [])
                ),
                test_method_spec=str(
                    st.session_state.get(f"f_test_method_spec_{sr_no}", "") or ""
                ),
                verify_review_date=verify_review_date,
                verify_lab_code=verify_lab_code,
                verify_sample_code=verify_sample_code,
                verify_sample_condition=verify_sample_condition,
                verify_qty_checked=verify_qty_checked,
                verify_chemical_available=verify_chemical_available,
                verify_methods_available=verify_methods_available,
                verify_methods_informed=verify_methods_informed,
                verify_tat_informed=verify_tat_informed,
                verify_ready_to_issue=verify_ready_to_issue,
                verify_conformity_statement=verify_conformity_statement,
                chosen_methods={
                    key: str(
                        st.session_state.get(f"intake_method_{sr_no}_{key}", "") or ""
                    )
                    for key in row_keys
                },
                chosen_remarks={
                    key: str(
                        st.session_state.get(f"intake_remark_{sr_no}_{key}", "") or ""
                    )
                    for key in row_keys
                },
                named_pending_tests=[
                    {
                        "name": str((item or {}).get("name") or "").strip(),
                        "method": str((item or {}).get("method") or "").strip(),
                        "remark": str((item or {}).get("remark") or "").strip(),
                    }
                    for item in (
                        st.session_state.get(f"intake_named_tests_{sr_no}") or []
                    )
                    if str((item or {}).get("name") or "").strip()
                ],
            )
        )

    if customer_from_master and not edit_mode:
        from services.customers import get_customer_by_id

        cust_id = st.session_state.get("intake_customer_id")
        if not cust_id:
            st.error("Select a customer in the Customers tab or above before saving.")
            return None
        customer = get_customer_by_id(int(cust_id))
        if customer is None:
            st.error("Selected customer was not found. Pick another customer.")
            return None
    else:
        contacts = _read_contacts_from_session(contact_count)
        primary = contacts[0] if contacts else ContactPerson()
        p = p_holder[0] or _sync_customer_prefill(customer_prefill)
        customer = Customer(
            id=_resolved_customer_id(p, gst_number),
            customer_name=customer_name,
            address=address,
            contact_person=(primary.contact_name or "").strip(),
            contact_number=contact_number,
            email=(primary.email or "").strip(),
            gst_number=gst_number,
            contacts=contacts,
        )

    data = TestRequestData(
        customer=customer,
        request_date=request_date,
        lab_code=lab_code,
        number_of_samples=int(number_of_samples) if number_of_samples else None,
        sampling_by_lab=None,
        storage_temperature="",
        test_method_spec="",
        decision_rule=None,
        service_type="",
        delivery_mode="",
        payment_details=payment_details,
        sample_description=sample_description,
        samples=samples,
        request_id=request_prefill.request_id if request_prefill else None,
    )
    assign_derived_sample_codes(
        data,
        request_prefill if edit_mode else None,
    )
    return data, edit_reason, submit_action
