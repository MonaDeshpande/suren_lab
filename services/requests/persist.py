def _sync_water_parameter_row(cur, sample, category: str) -> None:
    """Write the water parameter table for a water sample; remove it otherwise."""
    from services.water_parameters import sync_water_sample_parameter

    if sample.id is None:
        return
    sync_water_sample_parameter(
        cur,
        int(sample.id),
        category,
        sample.parameters or "",
    )


def save_test_request(
    data: TestRequestData,
    actor=None,
    edit_reason: str | None = None,
) -> TestRequestData:
    """
    Persist customer (permanent) + request + sample rows in one transaction.

    Each non-empty sample gets:
      - auto-derived sample_code from lab code (+ /01, /02 for each sample)
      - tests_to_perform from parameters
      - status = pending
      - expires_at = NOW() + 50 days

    Returns
    -------
    TestRequestData
        Same object with `customer.id`, `request_id`, and each sample's
        `sample_code` populated.
    """
    saved_customer = upsert_customer(
        data.customer,
        edit_reason=edit_reason,
        actor=actor,
    )
    data.customer = saved_customer

    if saved_customer.id is None:
        raise RuntimeError("Customer was saved but no id was returned.")

    samples_to_save = [s for s in data.samples if not s.is_empty()]
    assign_derived_sample_codes(data)

    snap = request_snapshot_sql_values(saved_customer)
    insert_request_sql = """
        INSERT INTO test_requests (
            customer_id, request_date, lab_code, number_of_samples,
            sampling_by_lab, storage_temperature, test_method_spec,
            decision_rule, service_type, delivery_mode,
            payment_details, sample_description,
            snapshot_customer_name, snapshot_address, snapshot_contact_person,
            snapshot_contact_number, snapshot_email, snapshot_gst_number,
            snapshot_contacts_json
        )
        VALUES (
            %s, %s, %s, %s,
            %s, %s, %s,
            %s, %s, %s,
            %s, %s,
            %s, %s, %s, %s, %s, %s, %s
        )
        RETURNING id
    """
    request_values = (
        saved_customer.id,
        data.request_date,
        (data.lab_code or "").strip(),
        data.number_of_samples,
        data.sampling_by_lab,
        (data.storage_temperature or "").strip() or None,
        (data.test_method_spec or "").strip() or None,
        data.decision_rule,
        (data.service_type or "").strip() or None,
        (data.delivery_mode or "").strip() or None,
        (data.payment_details or "").strip() or None,
        (data.sample_description or "").strip() or None,
        *snap,
    )

    insert_sample_sql = """
        INSERT INTO request_samples (
            request_id, sr_no, sample_name, batch_code, quantity, parameters,
            sample_code, category, tests_to_perform, tests_json, status,
            assigned_analyst_id, assigned_micro_analyst_id, protocol_no,
            report_format, tests_with_logo_json,
            tests_without_logo_json, package_id, package_version_no, package_type,
            storage_temperature, sampling_by_lab, decision_rule,
            service_type, delivery_mode, test_method_spec,
            verify_review_date, verify_lab_code, verify_sample_code,
            verify_sample_condition,
            verify_qty_checked, verify_chemical_available, verify_methods_available,
            verify_methods_informed, verify_tat_informed, verify_ready_to_issue,
            verify_conformity_statement,
            mfg_date, best_before, sampling_date,
            sampling_location, sampling_method, sample_drawn_by,
            tests_inactive_json,
            expires_at
        )
        VALUES (
            %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, 'pending', %s, %s, %s, %s, %s,
            %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s,
            %s,
            NOW() + INTERVAL '50 days'
        )
        RETURNING id, sample_code
    """

    saved_samples: list[SampleRow] = []
    analyst_names = {
        u.id: analyst_full_name(u) for u in list_active_analysts()
    }

    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(insert_request_sql, request_values)
            request_id = cur.fetchone()[0]

            for sample in samples_to_save:
                assert_valid_analyst_assignee(sample.assigned_analyst_id)
                category = normalize_category(sample.category)
                if category == CATEGORY_WATER:
                    assert_valid_analyst_assignee(sample.assigned_micro_analyst_id)
                    if (
                        sample.assigned_analyst_id
                        and sample.assigned_micro_analyst_id
                        and sample.assigned_analyst_id
                        == sample.assigned_micro_analyst_id
                    ):
                        raise ValueError(
                            f"Sample Sr. {sample.sr_no}: chemical and micro "
                            "analyst must be different users."
                        )
                (
                    keys,
                    parameters_display,
                    tests_to_perform,
                    pkg_id,
                    pkg_ver,
                    pkg_type,
                ) = _resolve_sample_tests(sample, category)
                from services.test_methods import append_named_tests

                tests_to_perform = append_named_tests(
                    tests_to_perform,
                    sample.named_pending_tests,
                )
                if keys:
                    tests_json = json.dumps(keys)
                else:
                    tests_json = None
                code = allocate_sample_code(cur, requested=sample.sample_code)
                report_fmt = normalize_report_format(sample.report_format)
                cur.execute(
                    insert_sample_sql,
                    (
                        request_id,
                        sample.sr_no,
                        (sample.sample_name or "").strip() or None,
                        (sample.batch_code or "").strip() or None,
                        (sample.quantity or "").strip() or None,
                        parameters_display or None,
                        code,
                        category,
                        tests_to_perform or None,
                        tests_json,
                        sample.assigned_analyst_id,
                        sample.assigned_micro_analyst_id,
                        (sample.protocol_no or "").strip() or None,
                        report_fmt,
                        _tests_with_logo_json_for_save(sample),
                        _tests_without_logo_json_for_save(sample),
                        pkg_id,
                        pkg_ver,
                        pkg_type,
                        *_sample_request_details_tuple(sample),
                        *_verification_tuple(sample),
                        *_sample_intake_meta_tuple(sample),
                        tests_inactive_json_for_save(sample),
                    ),
                )
                new_id, returned_code = cur.fetchone()
                sample.id = new_id
                sync_sample_test_results(
                    cur,
                    new_id,
                    inactive_keys=list(sample.tests_inactive or []),
                    purge_keys=list(sample.package_purge_keys or []),
                    active_keys=list(keys or []),
                )
                sample.sample_code = returned_code
                if not (sample.verify_sample_code or "").strip():
                    sample.verify_sample_code = returned_code
                sample.category = category
                sample.parameters = parameters_display or ""
                _sync_water_parameter_row(cur, sample, category)
                sample.test_keys = keys
                sample.package_id = pkg_id
                sample.package_version_no = pkg_ver
                sample.package_type = pkg_type
                sample.assigned_analyst_name = analyst_names.get(
                    sample.assigned_analyst_id, ""
                )
                sample.assigned_micro_analyst_name = analyst_names.get(
                    sample.assigned_micro_analyst_id, ""
                )
                from services.test_methods import persist_sample_registration

                persist_sample_registration(
                    cur,
                    new_id,
                    sample.sample_code or "",
                    sample.chosen_methods,
                    sample.named_pending_tests,
                )
                from services.test_parameters import persist_sample_parameters
                from services.test_remarks import persist_sample_remarks

                persist_sample_parameters(cur, new_id, sample.chosen_parameters)
                persist_sample_remarks(cur, new_id, sample.chosen_remarks)
                saved_samples.append(sample)


    data.request_id = request_id
    data.samples = saved_samples
    _sync_food_product_memory_defaults(saved_samples, actor)
    _sync_reception_protocol_headers(saved_samples, actor, data.request_date)
    codes = ", ".join(s.sample_code for s in saved_samples if s.sample_code)
    log_from_user(
        actor,
        "request.save",
        "test_requests",
        request_id,
        details=f"samples={len(saved_samples)}" + (f" [{codes}]" if codes else ""),
    )
    return data
def get_test_request(request_id: int) -> Optional[TestRequestData]:
    """Load a full test request with customer and sample rows."""
    header_sql = """
        SELECT id, customer_id, request_date, lab_code, number_of_samples,
               sampling_by_lab, storage_temperature, test_method_spec,
               decision_rule, service_type, delivery_mode,
               payment_details, sample_description,
               COALESCE(snapshot_customer_name, ''),
               COALESCE(snapshot_address, ''),
               COALESCE(snapshot_contact_person, ''),
               COALESCE(snapshot_contact_number, ''),
               COALESCE(snapshot_email, ''),
               COALESCE(snapshot_gst_number, ''),
               COALESCE(snapshot_contacts_json, '')
          FROM test_requests
         WHERE id = %s AND is_active = TRUE
    """
    sample_sql = """
        SELECT rs.id, rs.sr_no, rs.sample_name, rs.batch_code, rs.quantity,
               rs.parameters, rs.sample_code, rs.category, rs.tests_to_perform,
               rs.tests_json, rs.status, rs.assigned_analyst_id,
               COALESCE(u.full_name, u.username, ''),
               COALESCE(rs.report_format, 'with_logo'),
               COALESCE(rs.tests_with_logo_json, ''),
               COALESCE(rs.tests_without_logo_json, ''),
               rs.package_id, rs.package_version_no, rs.package_type,
               COALESCE(rs.protocol_no, ''),
               rs.assigned_micro_analyst_id,
               COALESCE(um.full_name, um.username, ''),
               COALESCE(rs.storage_temperature, ''),
               rs.sampling_by_lab,
               rs.decision_rule,
               COALESCE(rs.service_type, ''),
               COALESCE(rs.delivery_mode, ''),
               COALESCE(rs.test_method_spec, ''),
               rs.verify_review_date,
               COALESCE(rs.verify_lab_code, ''),
               COALESCE(rs.verify_sample_code, ''),
               COALESCE(rs.verify_sample_condition, ''),
               rs.verify_qty_checked,
               rs.verify_chemical_available,
               rs.verify_methods_available,
               rs.verify_methods_informed,
               rs.verify_tat_informed,
               rs.verify_ready_to_issue,
               rs.verify_conformity_statement,
               COALESCE(rs.tests_inactive_json, '[]'),
               rs.mfg_date,
               rs.best_before,
               rs.sampling_date,
               COALESCE(rs.sampling_location, ''),
               COALESCE(rs.sampling_method, ''),
               COALESCE(rs.sample_drawn_by, ''),
               COALESCE(sp.appearance_text, '')
          FROM request_samples rs
          LEFT JOIN users u ON u.id = rs.assigned_analyst_id
          LEFT JOIN users um ON um.id = rs.assigned_micro_analyst_id
          LEFT JOIN sample_protocols sp ON sp.sample_id = rs.id
         WHERE rs.request_id = %s AND rs.is_active = TRUE
         ORDER BY rs.sr_no
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(header_sql, (request_id,))
            header = cur.fetchone()
            if not header:
                return None
            cur.execute(sample_sql, (request_id,))
            sample_rows = cur.fetchall()

    customer = get_customer_by_id(header[1]) if header[1] else None
    if customer is None:
        snap_name = (header[13] or "").strip()
        if not snap_name:
            return None
        customer = customer_from_request_snapshot(
            customer_name=header[13],
            address=header[14],
            contact_person=header[15],
            contact_number=header[16],
            email=header[17],
            gst_number=header[18],
            contacts_json=header[19],
            customer_id=header[1],
        )

    samples: list[SampleRow] = []
    for row in sample_rows:
        keys: list[str] = []
        if row[9]:
            try:
                parsed = json.loads(row[9])
                if isinstance(parsed, list):
                    keys = [str(k) for k in parsed]
            except json.JSONDecodeError:
                keys = []
        logo_keys: list[str] = []
        if row[14]:
            try:
                parsed_logo = json.loads(row[14])
                if isinstance(parsed_logo, list):
                    logo_keys = [str(k) for k in parsed_logo]
            except json.JSONDecodeError:
                logo_keys = []
        nwl_keys: list[str] = []
        if row[15]:
            try:
                parsed_nwl = json.loads(row[15])
                if isinstance(parsed_nwl, list):
                    nwl_keys = [str(k) for k in parsed_nwl]
            except json.JSONDecodeError:
                nwl_keys = []
        samples.append(
            SampleRow(
                id=row[0],
                sr_no=row[1],
                sample_name=row[2] or "",
                batch_code=row[3] or "",
                quantity=row[4] or "",
                parameters=row[5] or "",
                sample_code=row[6] or "",
                category=row[7] or "food",
                test_keys=keys,
                status=row[10] or "pending",
                assigned_analyst_id=row[11],
                assigned_analyst_name=row[12] or "",
                report_format=row[13] or REPORT_FORMAT_WITH_LOGO,
                tests_with_logo=logo_keys,
                tests_without_logo=nwl_keys,
                package_id=row[16],
                package_version_no=row[17],
                package_type=row[18],
                protocol_no=row[19] or "",
                assigned_micro_analyst_id=row[20],
                assigned_micro_analyst_name=row[21] or "",
                storage_temperature=row[22] or "",
                sampling_by_lab=row[23],
                decision_rule=row[24],
                service_type=row[25] or "",
                delivery_mode=row[26] or "",
                test_method_spec=row[27] or "",
                verify_review_date=row[28],
                verify_lab_code=row[29] or "",
                verify_sample_code=row[30] or "",
                verify_sample_condition=row[31] or "",
                verify_qty_checked=row[32],
                verify_chemical_available=row[33],
                verify_methods_available=row[34],
                verify_methods_informed=row[35],
                verify_tat_informed=row[36],
                verify_ready_to_issue=row[37],
                verify_conformity_statement=row[38],
                tests_inactive=inactive_keys_from_json(row[39]),
                mfg_date=row[40] if len(row) > 40 else None,
                best_before=row[41] if len(row) > 41 else None,
                sampling_date=row[42] if len(row) > 42 else None,
                sampling_location=row[43] if len(row) > 43 else "",
                sampling_method=row[44] if len(row) > 44 else "",
                sample_drawn_by=row[45] if len(row) > 45 else "",
                appearance=row[46] if len(row) > 46 else "",
            )
        )

    from services.test_methods import attach_to_samples
    from services.test_parameters import attach_parameters_to_samples
    from services.test_remarks import attach_remarks_to_samples

    attach_to_samples(samples)
    attach_parameters_to_samples(samples)
    attach_remarks_to_samples(samples)

    return TestRequestData(
        customer=customer,
        request_date=header[2],
        lab_code=header[3] or "",
        number_of_samples=header[4],
        sampling_by_lab=header[5],
        storage_temperature=header[6] or "",
        test_method_spec=header[7] or "",
        decision_rule=header[8],
        service_type=header[9] or "",
        delivery_mode=header[10] or "",
        payment_details=header[11] or "",
        sample_description=header[12] or "",
        samples=samples,
        request_id=header[0],
    )
def recent_request_cutoff(now, days: int = 10):
    """Start of the window for requests entered in the last `days` days."""
    from datetime import timedelta

    return now - timedelta(days=days)


def _request_summaries_from_rows(rows) -> list[RequestSummary]:
    return [
        RequestSummary(
            request_id=r[0],
            lab_code=r[1] or "",
            request_date=r[2],
            customer_name=r[3] or "",
            sample_count=int(r[4] or 0),
            sample_codes=r[5] or "",
        )
        for r in rows
    ]


def list_recent_test_requests(days: int = 10, limit: int = 200) -> list[RequestSummary]:
    """Active requests entered within the last `days` days, newest first."""
    from datetime import datetime, timezone

    cutoff = recent_request_cutoff(datetime.now(timezone.utc), days=days)
    sql = """
        SELECT tr.id,
               COALESCE(tr.lab_code, ''),
               tr.request_date,
               COALESCE(c.customer_name, tr.snapshot_customer_name, ''),
               COUNT(s.id) AS sample_count,
               COALESCE(
                   string_agg(s.sample_code, ', ' ORDER BY s.sr_no),
                   ''
               ) AS sample_codes
          FROM test_requests tr
          LEFT JOIN customers c ON c.id = tr.customer_id AND c.is_active = TRUE
          LEFT JOIN request_samples s
            ON s.request_id = tr.id AND s.is_active = TRUE
         WHERE tr.is_active = TRUE
           AND tr.created_at >= %s
         GROUP BY tr.id, tr.lab_code, tr.request_date, tr.created_at,
                  COALESCE(c.customer_name, tr.snapshot_customer_name, '')
         ORDER BY tr.created_at DESC, tr.id DESC
         LIMIT %s
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (cutoff, limit))
            rows = cur.fetchall()
    return _request_summaries_from_rows(rows)


def search_test_requests(query: str, limit: int = 20) -> list[RequestSummary]:
    """Search requests by lab code, sample code, or customer name."""
    q = (query or "").strip()
    if not q:
        return []

    pattern = f"%{q}%"
    sql = """
        SELECT tr.id,
               COALESCE(tr.lab_code, ''),
               tr.request_date,
               COALESCE(c.customer_name, tr.snapshot_customer_name, ''),
               COUNT(s.id) AS sample_count,
               COALESCE(
                   string_agg(s.sample_code, ', ' ORDER BY s.sr_no),
                   ''
               ) AS sample_codes
          FROM test_requests tr
          LEFT JOIN customers c ON c.id = tr.customer_id AND c.is_active = TRUE
          LEFT JOIN request_samples s
            ON s.request_id = tr.id AND s.is_active = TRUE
         WHERE tr.is_active = TRUE
           AND (tr.lab_code ILIKE %s
            OR COALESCE(c.customer_name, tr.snapshot_customer_name, '') ILIKE %s
            OR s.sample_code ILIKE %s
            OR s.sample_name ILIKE %s)
         GROUP BY tr.id, tr.lab_code, tr.request_date,
                  COALESCE(c.customer_name, tr.snapshot_customer_name, '')
         ORDER BY tr.id DESC
         LIMIT %s
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (pattern, pattern, pattern, pattern, limit))
            rows = cur.fetchall()

    return _request_summaries_from_rows(rows)
def update_test_request(
    data: TestRequestData,
    edit_reason: str,
    actor=None,
) -> TestRequestData:
    """
    Update an existing test request and its samples.

    Archives a version snapshot before applying changes.
    """
    if data.request_id is None:
        raise ValueError("Request ID is required to update a test request.")

    validate_edit_reason(edit_reason)
    existing = get_test_request(data.request_id)
    if existing is None:
        raise ValueError(f"Test request #{data.request_id} was not found.")

    save_version(
        "test_requests",
        data.request_id,
        request_snapshot(data.request_id),
        edit_reason,
        actor=actor,
    )

    saved_customer = upsert_customer(
        data.customer,
        edit_reason=edit_reason,
        actor=actor,
    )
    data.customer = saved_customer

    existing_by_id = {s.id: s for s in existing.samples if s.id is not None}
    submitted = [s for s in data.samples if not s.is_empty()]
    submitted_ids = {s.id for s in submitted if s.id is not None}
    assign_derived_sample_codes(data, existing)

    snap = request_snapshot_sql_values(saved_customer)
    update_request_sql = """
        UPDATE test_requests SET
            customer_id = %s,
            request_date = %s,
            lab_code = %s,
            number_of_samples = %s,
            sampling_by_lab = %s,
            storage_temperature = %s,
            test_method_spec = %s,
            decision_rule = %s,
            service_type = %s,
            delivery_mode = %s,
            payment_details = %s,
            sample_description = %s,
            snapshot_customer_name = %s,
            snapshot_address = %s,
            snapshot_contact_person = %s,
            snapshot_contact_number = %s,
            snapshot_email = %s,
            snapshot_gst_number = %s,
            snapshot_contacts_json = %s
         WHERE id = %s
    """
    request_values = (
        saved_customer.id,
        data.request_date,
        (data.lab_code or "").strip(),
        data.number_of_samples,
        data.sampling_by_lab,
        (data.storage_temperature or "").strip() or None,
        (data.test_method_spec or "").strip() or None,
        data.decision_rule,
        (data.service_type or "").strip() or None,
        (data.delivery_mode or "").strip() or None,
        (data.payment_details or "").strip() or None,
        (data.sample_description or "").strip() or None,
        *snap,
        data.request_id,
    )

    update_sample_sql = """
        UPDATE request_samples SET
            sr_no = %s,
            sample_name = %s,
            batch_code = %s,
            quantity = %s,
            parameters = %s,
            sample_code = %s,
            category = %s,
            tests_to_perform = %s,
            tests_json = %s,
            assigned_analyst_id = %s,
            assigned_micro_analyst_id = %s,
            protocol_no = %s,
            report_format = %s,
            tests_with_logo_json = %s,
            tests_without_logo_json = %s,
            package_id = %s,
            package_version_no = %s,
            package_type = %s,
            storage_temperature = %s,
            sampling_by_lab = %s,
            decision_rule = %s,
            service_type = %s,
            delivery_mode = %s,
            test_method_spec = %s,
            verify_review_date = %s,
            verify_lab_code = %s,
            verify_sample_code = %s,
            verify_sample_condition = %s,
            verify_qty_checked = %s,
            verify_chemical_available = %s,
            verify_methods_available = %s,
            verify_methods_informed = %s,
            verify_tat_informed = %s,
            verify_ready_to_issue = %s,
            verify_conformity_statement = %s,
            mfg_date = %s,
            best_before = %s,
            sampling_date = %s,
            sampling_location = %s,
            sampling_method = %s,
            sample_drawn_by = %s,
            tests_inactive_json = %s,
            updated_at = NOW()
         WHERE id = %s
    """
    insert_sample_sql = """
        INSERT INTO request_samples (
            request_id, sr_no, sample_name, batch_code, quantity, parameters,
            sample_code, category, tests_to_perform, tests_json, status,
            assigned_analyst_id, assigned_micro_analyst_id, protocol_no,
            report_format, tests_with_logo_json,
            tests_without_logo_json, package_id, package_version_no, package_type,
            storage_temperature, sampling_by_lab, decision_rule,
            service_type, delivery_mode, test_method_spec,
            verify_review_date, verify_lab_code, verify_sample_code,
            verify_sample_condition,
            verify_qty_checked, verify_chemical_available, verify_methods_available,
            verify_methods_informed, verify_tat_informed, verify_ready_to_issue,
            verify_conformity_statement,
            mfg_date, best_before, sampling_date,
            sampling_location, sampling_method, sample_drawn_by,
            tests_inactive_json,
            expires_at
        )
        VALUES (
            %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, 'pending', %s, %s, %s, %s, %s,
            %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s,
            %s,
            NOW() + INTERVAL '50 days'
        )
        RETURNING id, sample_code
    """

    saved_samples: list[SampleRow] = []
    analyst_names = {
        u.id: analyst_full_name(u) for u in list_active_analysts()
    }

    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(update_request_sql, request_values)

            for old in existing.samples:
                if old.id is not None and old.id not in submitted_ids:
                    if old.status != "pending":
                        raise ValueError(
                            f"Cannot remove sample '{old.sample_code}' "
                            f"because status is '{old.status}'."
                        )
                    cur.execute(
                        "DELETE FROM request_samples WHERE id = %s",
                        (old.id,),
                    )

            for sample in submitted:
                assert_valid_analyst_assignee(sample.assigned_analyst_id)
                category = normalize_category(sample.category)
                if category == CATEGORY_WATER:
                    assert_valid_analyst_assignee(sample.assigned_micro_analyst_id)
                    if (
                        sample.assigned_analyst_id
                        and sample.assigned_micro_analyst_id
                        and sample.assigned_analyst_id
                        == sample.assigned_micro_analyst_id
                    ):
                        raise ValueError(
                            f"Sample Sr. {sample.sr_no}: chemical and micro "
                            "analyst must be different users."
                        )
                (
                    keys,
                    parameters_display,
                    tests_to_perform,
                    pkg_id,
                    pkg_ver,
                    pkg_type,
                ) = _resolve_sample_tests(sample, category)
                from services.test_methods import append_named_tests

                tests_to_perform = append_named_tests(
                    tests_to_perform,
                    sample.named_pending_tests,
                )
                tests_json = json.dumps(keys) if keys else None

                if sample.id is not None:
                    old = existing_by_id.get(sample.id)
                    if old is None:
                        raise ValueError(
                            f"Sample id {sample.id} does not belong to this request."
                        )
                    new_code = normalize_sample_code(sample.sample_code)
                    if not new_code:
                        raise ValueError(
                            f"Sample Sr. {sample.sr_no}: sample code is required."
                        )
                    if old.status != "pending" and new_code != normalize_sample_code(
                        old.sample_code
                    ):
                        raise ValueError(
                            f"Cannot change sample code '{old.sample_code}' "
                            f"because status is '{old.status}'."
                        )
                    if (
                        old.status != "pending"
                        and sample.assigned_analyst_id != old.assigned_analyst_id
                    ):
                        raise ValueError(
                            f"Cannot reassign analyst for sample '{old.sample_code}' "
                            f"because status is '{old.status}'."
                        )
                    if (
                        old.status != "pending"
                        and sample.assigned_micro_analyst_id
                        != old.assigned_micro_analyst_id
                    ):
                        raise ValueError(
                            f"Cannot reassign micro analyst for sample "
                            f"'{old.sample_code}' because status is '{old.status}'."
                        )
                    if old.status != "pending" and (
                        (sample.protocol_no or "").strip()
                        != (old.protocol_no or "").strip()
                    ):
                        raise ValueError(
                            f"Cannot change protocol number for sample '{old.sample_code}' "
                            f"because status is '{old.status}'."
                        )
                    if old.status != "pending":
                        sample.protocol_no = old.protocol_no or ""
                    new_fmt = normalize_report_format(sample.report_format)
                    old_fmt = normalize_report_format(old.report_format)
                    if old.status != "pending" and (
                        new_fmt != old_fmt
                        or sample.tests_with_logo != old.tests_with_logo
                        or sample.tests_without_logo != old.tests_without_logo
                    ):
                        raise ValueError(
                            f"Cannot change report format for sample '{old.sample_code}' "
                            f"because status is '{old.status}'."
                        )
                    if new_code != normalize_sample_code(old.sample_code):
                        allocate_sample_code(
                            cur,
                            sample.sample_code,
                            exclude_sample_id=sample.id,
                        )
                    cur.execute(
                        update_sample_sql,
                        (
                            sample.sr_no,
                            (sample.sample_name or "").strip() or None,
                            (sample.batch_code or "").strip() or None,
                            (sample.quantity or "").strip() or None,
                            parameters_display or None,
                            new_code,
                            category,
                            tests_to_perform or None,
                            tests_json,
                            sample.assigned_analyst_id,
                            sample.assigned_micro_analyst_id,
                            (sample.protocol_no or "").strip() or None,
                            new_fmt,
                            _tests_with_logo_json_for_save(sample),
                            _tests_without_logo_json_for_save(sample),
                            pkg_id,
                            pkg_ver,
                            pkg_type,
                            *_sample_request_details_tuple(sample),
                            *_verification_tuple(sample),
                            *_sample_intake_meta_tuple(sample),
                            tests_inactive_json_for_save(sample),
                            sample.id,
                        ),
                    )
                    sync_sample_test_results(
                        cur,
                        sample.id,
                        inactive_keys=list(sample.tests_inactive or []),
                        purge_keys=list(sample.package_purge_keys or []),
                        active_keys=list(keys or []),
                    )
                    sample.sample_code = new_code or old.sample_code
                    sample.category = category
                    sample.parameters = parameters_display or ""
                    _sync_water_parameter_row(cur, sample, category)
                    sample.test_keys = keys
                    sample.package_id = pkg_id
                    sample.package_version_no = pkg_ver
                    sample.package_type = pkg_type
                    sample.status = old.status
                    sample.assigned_analyst_name = analyst_names.get(
                        sample.assigned_analyst_id, ""
                    ) or old.assigned_analyst_name
                    sample.assigned_micro_analyst_name = analyst_names.get(
                        sample.assigned_micro_analyst_id, ""
                    ) or getattr(old, "assigned_micro_analyst_name", "")
                    from services.test_methods import persist_sample_registration

                    persist_sample_registration(
                        cur,
                        sample.id,
                        sample.sample_code or "",
                        sample.chosen_methods,
                        sample.named_pending_tests,
                    )
                    from services.test_parameters import persist_sample_parameters
                    from services.test_remarks import persist_sample_remarks

                    persist_sample_parameters(
                        cur, sample.id, sample.chosen_parameters
                    )
                    persist_sample_remarks(cur, sample.id, sample.chosen_remarks)
                    saved_samples.append(sample)
                else:
                    code = allocate_sample_code(cur, sample.sample_code)
                    cur.execute(
                        insert_sample_sql,
                        (
                            data.request_id,
                            sample.sr_no,
                            (sample.sample_name or "").strip() or None,
                            (sample.batch_code or "").strip() or None,
                            (sample.quantity or "").strip() or None,
                            parameters_display or None,
                            code,
                            category,
                            tests_to_perform or None,
                            tests_json,
                            sample.assigned_analyst_id,
                            sample.assigned_micro_analyst_id,
                            (sample.protocol_no or "").strip() or None,
                            normalize_report_format(sample.report_format),
                            _tests_with_logo_json_for_save(sample),
                            _tests_without_logo_json_for_save(sample),
                            pkg_id,
                            pkg_ver,
                            pkg_type,
                            *_sample_request_details_tuple(sample),
                            *_verification_tuple(sample),
                            *_sample_intake_meta_tuple(sample),
                            tests_inactive_json_for_save(sample),
                        ),
                    )
                    new_id, returned_code = cur.fetchone()
                    sample.id = new_id
                    sync_sample_test_results(
                        cur,
                        new_id,
                        inactive_keys=list(sample.tests_inactive or []),
                        purge_keys=list(sample.package_purge_keys or []),
                        active_keys=list(keys or []),
                    )
                    sample.sample_code = returned_code
                    if not (sample.verify_sample_code or "").strip():
                        sample.verify_sample_code = returned_code
                    sample.category = category
                    sample.parameters = parameters_display or ""
                    _sync_water_parameter_row(cur, sample, category)
                    sample.test_keys = keys
                    sample.package_id = pkg_id
                    sample.package_version_no = pkg_ver
                    sample.package_type = pkg_type
                    sample.status = "pending"
                    sample.assigned_analyst_name = analyst_names.get(
                        sample.assigned_analyst_id, ""
                    )
                    sample.assigned_micro_analyst_name = analyst_names.get(
                        sample.assigned_micro_analyst_id, ""
                    )
                    from services.test_methods import persist_sample_registration

                    persist_sample_registration(
                        cur,
                        new_id,
                        sample.sample_code or "",
                        sample.chosen_methods,
                        sample.named_pending_tests,
                    )
                    from services.test_parameters import persist_sample_parameters
                    from services.test_remarks import persist_sample_remarks

                    persist_sample_parameters(cur, new_id, sample.chosen_parameters)
                    persist_sample_remarks(cur, new_id, sample.chosen_remarks)
                    saved_samples.append(sample)

    data.samples = saved_samples
    _sync_food_product_memory_defaults(saved_samples, actor)
    _sync_reception_protocol_headers(saved_samples, actor, data.request_date)
    codes = ", ".join(s.sample_code for s in saved_samples if s.sample_code)
    log_from_user(
        actor,
        "request.update",
        "test_requests",
        data.request_id,
        details=f"samples={len(saved_samples)}" + (f" [{codes}]" if codes else ""),
        edit_reason=edit_reason,
    )
    return data
