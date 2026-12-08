def _tests_with_logo_json_for_save(sample: SampleRow) -> Optional[str]:
    """Serialize with-logo test keys for storage."""
    fmt = normalize_report_format(sample.report_format)
    if fmt == REPORT_FORMAT_WITHOUT_LOGO:
        return None
    keys = [k for k in (sample.tests_with_logo or []) if k]
    return json.dumps(keys) if keys else None
def _tests_without_logo_json_for_save(sample: SampleRow) -> Optional[str]:
    """Serialize without-logo test keys for storage."""
    fmt = normalize_report_format(sample.report_format)
    if fmt == REPORT_FORMAT_WITH_LOGO:
        return None
    keys = [k for k in (sample.tests_without_logo or []) if k]
    return json.dumps(keys) if keys else None
def _apply_package_report_format_sets(
    sample: SampleRow,
    with_logo_keys: list[str],
    without_logo_keys: list[str],
) -> list[str]:
    """Set per-format logo lists on sample and return analyst test_keys union."""
    fmt = normalize_report_format(sample.report_format)
    wl = list(with_logo_keys)
    nwl = list(without_logo_keys)
    if fmt == REPORT_FORMAT_WITH_LOGO:
        sample.tests_with_logo = wl
        sample.tests_without_logo = []
        return wl
    if fmt == REPORT_FORMAT_WITHOUT_LOGO:
        sample.tests_with_logo = []
        sample.tests_without_logo = nwl
        return nwl
    sample.tests_with_logo = wl
    sample.tests_without_logo = nwl
    return _merge_test_key_lists(wl, nwl)
def _validate_report_format_for_package(
    sr_no: int,
    report_format: str,
    with_logo_keys: list[str],
    without_logo_keys: list[str],
) -> list[str]:
    """Validate report format against intake-selected logo test sets."""
    errors: list[str] = []
    fmt = normalize_report_format(report_format)
    if fmt not in REPORT_FORMATS:
        errors.append(
            f"Sample Sr. {sr_no}: choose a valid report format "
            "(A With Logo, B Without Logo, or Both)."
        )
        return errors
    overlap = set(with_logo_keys) & set(without_logo_keys)
    if overlap:
        names = [
            TEST_CATALOG[k].name for k in sorted(overlap) if k in TEST_CATALOG
        ]
        errors.append(
            f"Sample Sr. {sr_no}: the same test cannot be in both with-logo "
            f"and without-logo lists: {', '.join(names) or ', '.join(sorted(overlap))}."
        )
    if fmt == REPORT_FORMAT_WITH_LOGO and not with_logo_keys:
        errors.append(
            f"Sample Sr. {sr_no}: select at least one with-logo test for "
            "report format A — With Logo."
        )
    elif fmt == REPORT_FORMAT_WITHOUT_LOGO and not without_logo_keys:
        errors.append(
            f"Sample Sr. {sr_no}: select at least one without-logo test for "
            "report format B — Without Logo."
        )
    elif fmt == REPORT_FORMAT_BOTH:
        if not with_logo_keys:
            errors.append(
                f"Sample Sr. {sr_no}: select at least one with-logo test for "
                "report format Both."
            )
        if not without_logo_keys:
            errors.append(
                f"Sample Sr. {sr_no}: select at least one without-logo test for "
                "report format Both."
            )
    return errors
def _validate_intake_tests_in_catalog(
    sr_no: int,
    selected_keys: list[str],
    allowed_keys: list[str],
) -> list[str]:
    """Ensure intake selections are a subset of the food catalog."""
    allowed = set(allowed_keys)
    invalid = [k for k in selected_keys if k not in allowed]
    if not invalid:
        return []
    names: list[str] = []
    for key in invalid:
        try:
            names.append(get_test(key).name)
        except KeyError:
            names.append(key)
    return [
        f"Sample Sr. {sr_no}: invalid test selection outside the food catalog: "
        f"{', '.join(names)}."
    ]
def union_package_test_lists(
    package_wl: list[str],
    package_nwl: list[str],
    sample_wl: list[str],
    sample_nwl: list[str],
) -> tuple[list[str], list[str]]:
    """Keep every package test and add sample tests that are not already on it.

    A sample that omits a package test does not remove it. A key already on
    one package list is not copied onto the other list.
    """

    def _unique(keys: list[str]) -> list[str]:
        out: list[str] = []
        seen: set[str] = set()
        for key in keys or []:
            if key and key not in seen:
                seen.add(key)
                out.append(key)
        return out

    wl = _unique(package_wl)
    nwl = _unique(package_nwl)
    occupied = set(wl) | set(nwl)
    for key in _unique(sample_wl):
        if key not in occupied:
            wl.append(key)
            occupied.add(key)
    for key in _unique(sample_nwl):
        if key not in occupied:
            nwl.append(key)
            occupied.add(key)
    return wl, nwl


def _applied_package_product_name(sample: SampleRow) -> str:
    """Product name of the package already chosen for this sample, if it is active."""
    if getattr(sample, "package_cleared", False) or sample.package_id is None:
        return ""
    from services.test_packages import get_package

    pkg = get_package(int(sample.package_id))
    if pkg is None or not getattr(pkg, "is_active", True):
        return ""
    return (pkg.sample_product_name or "").strip()


def _report_name_keeps_applied_package(sample: SampleRow) -> bool:
    """True when the table name is a report label for the package already applied."""
    pkg_name = _applied_package_product_name(sample)
    sample_name = " ".join((sample.sample_name or "").strip().lower().split())
    if not pkg_name or not sample_name:
        return False
    return sample_name != " ".join(pkg_name.lower().split())


def _sync_food_product_memory_defaults(
    samples: list[SampleRow],
    actor,
) -> None:
    """Remember tests added at reception without dropping package tests."""
    for sample in samples:
        if normalize_category(sample.category) != CATEGORY_FOOD:
            continue
        if _report_name_keeps_applied_package(sample):
            continue
        name = (sample.sample_name or "").strip()
        if not name:
            continue
        wl = list(sample.tests_with_logo or [])
        nwl = list(sample.tests_without_logo or [])
        if not wl and not nwl:
            continue
        try:
            memory = resolve_package_for_product(name, category=CATEGORY_FOOD)
            if memory is not None:
                wl, nwl = union_package_test_lists(
                    list(memory.saved_test_keys_with_logo or []),
                    list(memory.saved_test_keys_without_logo or []),
                    wl,
                    nwl,
                )
            mem = upsert_food_product_defaults(name, wl, nwl, actor=actor)
            sample.package_id = mem.id
            sample.package_version_no = mem.current_version_no
        except ValueError:
            continue
def _resolve_sample_tests(
    sample: SampleRow,
    category: str,
) -> tuple[list[str], str, str, Optional[int], Optional[int], Optional[str]]:
    """
    Resolve catalog keys and display text for a sample row.

    Returns (
        test_keys,
        parameters_display,
        tests_to_perform,
        package_id,
        package_version_no,
        package_type,
    ).
    """
    cat = normalize_category(category)
    if cat == CATEGORY_FOOD:
        wl = filter_keys_for_category(list(sample.tests_with_logo or []), cat)
        nwl = filter_keys_for_category(list(sample.tests_without_logo or []), cat)
        parameters_display = ctr_parameters_label_for_sample(
            parameters=sample.parameters,
        )
        keys = _apply_package_report_format_sets(sample, wl, nwl)
        names: list[str] = []
        for key in keys:
            try:
                names.append(get_test(key).name)
            except KeyError:
                if key in TEST_CATALOG:
                    names.append(TEST_CATALOG[key].name)
        tests_to_perform = ", ".join(names) if names else ""
        pkg_type = normalize_package_type(sample.package_type)
        pkg_id = sample.package_id
        pkg_ver = sample.package_version_no
        if getattr(sample, "package_cleared", False):
            pkg_id = None
            pkg_ver = None
            pkg_type = None
        elif not _report_name_keeps_applied_package(sample):
            product_name = (sample.sample_name or "").strip()
            if product_name:
                memory = resolve_package_for_product(product_name, category=cat)
                if memory is not None:
                    pkg_id = memory.package_id
                    pkg_ver = memory.package_version_no
        return (
            keys,
            parameters_display,
            tests_to_perform,
            pkg_id,
            pkg_ver,
            pkg_type,
        )

    keys = filter_keys_for_category(
        [k for k in (sample.test_keys or []) if k in TEST_CATALOG],
        cat,
    )
    if keys:
        if cat in (CATEGORY_WATER, CATEGORY_MICRO):
            keys = _apply_package_report_format_sets(sample, keys, keys)
        names = [TEST_CATALOG[k].name for k in keys]
        tests_to_perform = ", ".join(names)
        if cat == CATEGORY_WATER:
            from services.water_parameters import WATER_PARAMETER_POTABILITY

            parameters_display = (sample.parameters or "").strip() or WATER_PARAMETER_POTABILITY
            return keys, parameters_display, tests_to_perform, None, None, None
        if cat != CATEGORY_MICRO:
            typed = (sample.parameters or "").strip()
            if typed:
                return keys, typed, tests_to_perform, None, None, None
        return keys, tests_to_perform, tests_to_perform, None, None, None
    params = (sample.parameters or "").strip()
    return [], params, params, None, None, None
def _sync_reception_protocol_headers(
    samples: list[SampleRow],
    actor,
    request_date: Optional[date],
) -> None:
    """Push reception protocol no, appearance, and assignment names into sample_protocols."""
    from services.parameter_master import remember_custom_parameter

    for sample in samples:
        if normalize_category(sample.category) != CATEGORY_MICRO:
            sample.parameters = remember_custom_parameter(sample.parameters)
        if sample.id is None:
            continue
        provided_appearance = (getattr(sample, "appearance", "") or "").strip()
        sync_reception_protocol_header(
            sample.id,
            protocol_no=(sample.protocol_no or "").strip(),
            issued_to=(sample.assigned_analyst_name or "").strip(),
            issued_by=document_actor_display_name(actor),
            sample_received_on=request_date,
            appearance_text=provided_appearance or None,
            actor=actor,
        )
