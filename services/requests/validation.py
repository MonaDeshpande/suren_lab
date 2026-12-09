def validate_request(data: TestRequestData) -> list[str]:
    """
    Lightweight validation before save / PDF generation.

    Returns
    -------
    list[str]
        Human-readable error messages (empty list means OK).
    """
    errors: list[str] = []
    c = data.customer

    if not (c.customer_name or "").strip():
        errors.append("Customer details (name) are required.")
    gst = (c.gst_number or "").strip()
    if gst and not gst_ready_for_lookup(gst):
        errors.append(
            "GST number must be 15 alphanumeric characters when provided."
        )
    if not (c.contact_person or "").strip():
        errors.append("Name of contact person is required (Contact 1).")
    if not (c.contact_number or "").strip():
        errors.append("Contact number is required.")

    contacts = c.resolved_contacts()
    if len(contacts) > 5:
        errors.append("At most 5 contact persons are allowed.")
    for i, contact in enumerate(contacts, start=1):
        has_name = bool((contact.contact_name or "").strip())
        has_email = bool((contact.email or "").strip())
        if has_email and not has_name:
            errors.append(f"Contact {i}: name is required when email is provided.")

    if data.request_date is None:
        errors.append("Date is required.")
    if not (data.lab_code or "").strip():
        errors.append("Lab code is required.")

    filled = [s for s in data.samples if not s.is_empty()]
    if not filled:
        errors.append("Add at least one sample row (name + tests to perform).")
    else:
        assign_derived_sample_codes(data)
        seen_codes: set[str] = set()
        for s in filled:
            if not (s.sample_name or "").strip():
                errors.append(f"Sample Sr. {s.sr_no}: name of sample is required.")
            derived_code = normalize_sample_code(s.sample_code)
            if not derived_code:
                errors.append(
                    f"Sample Sr. {s.sr_no}: could not derive sample code from lab code."
                )
            elif not is_valid_sample_code_format(derived_code):
                errors.append(
                    f"Sample Sr. {s.sr_no}: sample code '{derived_code}' "
                    "is invalid (3–32 letters, numbers, dashes, underscores, slashes)."
                )
            elif derived_code in seen_codes:
                errors.append(
                    f"Sample Sr. {s.sr_no}: duplicate sample code '{derived_code}'."
                )
            else:
                seen_codes.add(derived_code)
            if not s.assigned_analyst_id:
                errors.append(f"Sample Sr. {s.sr_no}: assign a chemical analyst.")
            category = normalize_category(s.category)
            if category == CATEGORY_WATER:
                if not s.assigned_micro_analyst_id:
                    errors.append(f"Sample Sr. {s.sr_no}: assign a micro analyst.")
                elif (
                    s.assigned_analyst_id
                    and s.assigned_micro_analyst_id
                    and s.assigned_analyst_id == s.assigned_micro_analyst_id
                ):
                    errors.append(
                        f"Sample Sr. {s.sr_no}: chemical and micro analyst "
                        "must be different users."
                    )
            if not (s.protocol_no or "").strip():
                errors.append(f"Sample Sr. {s.sr_no}: protocol number is required.")
            if s.verify_review_date is None:
                errors.append(
                    f"Sample Sr. {s.sr_no}: verification review date is required."
                )
            if not (s.verify_lab_code or "").strip():
                errors.append(
                    f"Sample Sr. {s.sr_no}: verification lab code is required."
                )
            for field, label in (
                (s.verify_qty_checked, "Checked for Sample Quantity"),
                (s.verify_chemical_available, "Checked for Availability of Chemical"),
                (s.verify_methods_available, "Checked for Availability of Methods"),
                (s.verify_methods_informed, "Informed testing Methods to Customer"),
                (s.verify_tat_informed, "Informed turnaround time to Customer"),
                (s.verify_ready_to_issue, "Sample is ready to issue"),
                (s.verify_conformity_statement, "About statement of conformity"),
            ):
                if field is None:
                    errors.append(
                        f"Sample Sr. {s.sr_no}: verification '{label}' is required."
                    )
            if category == CATEGORY_FOOD:
                if not (s.sample_name or "").strip():
                    pass  # name error handled above
                else:
                    from services.test_packages import is_other_parameters_label

                    params_select = (s.parameters_select or "").strip()
                    stored = (s.parameters or "").strip()
                    if (
                        not params_select
                        and stored
                        and not is_other_parameters_label(stored)
                    ):
                        params_select = stored
                    if is_other_parameters_label(params_select):
                        if not (s.parameters or "").strip():
                            errors.append(
                                f"Sample Sr. {s.sr_no}: enter custom Parameters text for Other."
                            )
                    elif not params_select:
                        errors.append(
                            f"Sample Sr. {s.sr_no}: select a value in Parameters "
                            "(FSSAI, Basic Nutrition, Detailed Nutrition, or Other)."
                        )

                    wl = filter_keys_for_category(
                        list(s.tests_with_logo or []), category
                    )
                    nwl = filter_keys_for_category(
                        list(s.tests_without_logo or []), category
                    )
                    catalog = food_intake_catalog_keys()
                    errors.extend(
                        _validate_intake_tests_in_catalog(
                            s.sr_no, wl + nwl, catalog
                        )
                    )
                    named = [
                        str((item or {}).get("name") or "").strip()
                        for item in (getattr(s, "named_pending_tests", None) or [])
                    ]
                    named = [name for name in named if name]
                    if not wl and not nwl and not named:
                        errors.append(
                            f"Sample Sr. {s.sr_no}: select at least one food catalog "
                            "test (with logo and/or without logo), or register a "
                            "named test that is not customized yet."
                        )
                    errors.extend(
                        _validate_report_format_for_package(
                            s.sr_no, s.report_format, wl, nwl
                        )
                    )
            else:
                from services.sample_categories import (
                    OTHER_CATEGORY_LABEL,
                    is_known_sample_category,
                )

                available = tests_for_category(category)
                keys = filter_keys_for_category(list(s.test_keys or []), category)
                if (category or "").strip() == OTHER_CATEGORY_LABEL:
                    errors.append(
                        f"Sample Sr. {s.sr_no}: enter a category name for Other."
                    )
                elif is_known_sample_category(category):
                    if not keys and not (s.parameters or "").strip():
                        if not available:
                            errors.append(
                                f"Sample Sr. {s.sr_no}: no catalog tests are defined yet "
                                f"for category '{category}'."
                            )
                        else:
                            errors.append(
                                f"Sample Sr. {s.sr_no}: assign catalog tests for "
                                f"category '{category}'."
                            )
                    errors.extend(
                        _validate_report_format_for_package(
                            s.sr_no,
                            s.report_format,
                            keys if normalize_report_format(s.report_format)
                            != REPORT_FORMAT_WITHOUT_LOGO
                            else [],
                            keys
                            if normalize_report_format(s.report_format)
                            != REPORT_FORMAT_WITH_LOGO
                            else [],
                        )
                    )

    return errors
def validation_warnings(data: TestRequestData) -> list[str]:
    """Non-blocking warnings shown before save (does not block submission)."""
    warnings: list[str] = []
    gst = (data.customer.gst_number or "").strip()
    if gst and not gst_ready_for_lookup(gst):
        warnings.append(
            "GST number should be 15 alphanumeric characters when provided."
        )
    return warnings
