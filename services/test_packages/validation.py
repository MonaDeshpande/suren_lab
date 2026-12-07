def validate_test_keys(test_keys: list[str], category: str = CATEGORY_FOOD) -> list[str]:
    """Validate and return ordered unique keys for a Food package (non-empty)."""
    keys = _validate_key_list(test_keys, category, allow_empty=False)
    if not keys:
        raise ValueError("Select at least one catalog test for the package.")
    return keys
def validate_product_memory_test_sets(
    test_keys_with_logo: list[str],
    test_keys_without_logo: list[str],
    category: str = CATEGORY_FOOD,
) -> tuple[list[str], list[str]]:
    """Validate WL/NWL for product memory (empty allowed)."""
    wl = _validate_key_list(test_keys_with_logo, category, allow_empty=True)
    nwl = _validate_key_list(test_keys_without_logo, category, allow_empty=True)
    overlap = set(wl) & set(nwl)
    if overlap:
        names = [
            TEST_CATALOG[k].name if k in TEST_CATALOG else k for k in sorted(overlap)
        ]
        raise ValueError(
            "Tests cannot appear in both with-logo and without-logo sets: "
            + ", ".join(names)
        )
    return wl, nwl
def validate_package_test_sets(
    test_keys_with_logo: list[str],
    test_keys_without_logo: list[str],
    category: str = CATEGORY_FOOD,
) -> tuple[list[str], list[str]]:
    """Validate disjoint with-logo / without-logo sets; at least one key total."""
    wl, nwl = validate_product_memory_test_sets(
        test_keys_with_logo, test_keys_without_logo, category
    )
    if not wl and not nwl:
        raise ValueError("Select at least one catalog test for the package.")
    return wl, nwl
def _validate_key_list(
    test_keys: list[str],
    category: str,
    *,
    allow_empty: bool,
) -> list[str]:
    """Validate and return ordered unique keys for one logo scope."""
    cat = normalize_category(category)
    if cat != CATEGORY_FOOD:
        raise ValueError("Test packages are only supported for Food category.")
    allowed = {t.key for t in tests_for_category(cat)}
    keys: list[str] = []
    seen: set[str] = set()
    for raw in test_keys or []:
        key = str(raw).strip()
        if not key or key in seen:
            continue
        if key not in TEST_CATALOG:
            from services.custom_formulas import load_custom_lab_tests

            if key not in load_custom_lab_tests():
                raise ValueError(f"Unknown catalog test key: {key}")
        if key not in allowed:
            raise ValueError(f"Test '{key}' is not allowed for category '{cat}'.")
        seen.add(key)
        keys.append(key)
    if not keys and not allow_empty:
        raise ValueError("Select at least one catalog test for the package.")
    return keys
def _merge_test_key_lists(*lists: list[str]) -> list[str]:
    """Stable union of catalog key lists."""
    merged: list[str] = []
    seen: set[str] = set()
    for keys in lists:
        for key in keys or []:
            if key and key not in seen:
                seen.add(key)
                merged.append(key)
    return merged
def package_snapshot(package_id: int) -> dict[str, Any]:
    """Build JSON snapshot of a package for entity_versions."""
    pkg = get_package(package_id)
    if pkg is None:
        return {}
    return {
        "package_id": pkg.id,
        "sample_product_name": pkg.sample_product_name,
        "package_type": pkg.package_type,
        "package_type_label": pkg.package_type_label,
        "category": pkg.category,
        "version_no": pkg.current_version_no,
        "is_active": pkg.is_active,
        "test_keys": list(pkg.test_keys),
        "test_keys_with_logo": list(pkg.test_keys_with_logo),
        "test_keys_without_logo": list(pkg.test_keys_without_logo),
    }
def diff_package_versions(
    snapshot_a: dict[str, Any],
    snapshot_b: dict[str, Any],
) -> list[PackageVersionDiffRow]:
    """Compare two package snapshots; highlight added/removed tests."""
    keys_a = list(snapshot_a.get("test_keys") or [])
    keys_b = list(snapshot_b.get("test_keys") or [])
    set_a = set(keys_a)
    set_b = set(keys_b)
    all_keys: list[str] = []
    seen: set[str] = set()
    for key in keys_a + keys_b:
        if key not in seen:
            seen.add(key)
            all_keys.append(key)

    rows: list[PackageVersionDiffRow] = []
    for key in all_keys:
        in_a = key in set_a
        in_b = key in set_b
        if in_a and in_b:
            change = "unchanged"
        elif in_b:
            change = "added"
        else:
            change = "removed"
        test_name = TEST_CATALOG[key].name if key in TEST_CATALOG else get_test(key).name
        rows.append(
            PackageVersionDiffRow(
                test_key=key,
                test_name=test_name,
                in_version_a=in_a,
                in_version_b=in_b,
                change=change,
            )
        )
    return rows
def package_to_resolved(pkg: TestPackage) -> ResolvedPackage:
    """Build a ResolvedPackage from a loaded TestPackage row."""
    return _package_to_resolved(pkg)
