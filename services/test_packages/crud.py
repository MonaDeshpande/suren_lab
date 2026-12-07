def create_package(
    sample_product_name: str,
    package_type: str,
    test_keys_with_logo: list[str],
    test_keys_without_logo: list[str] | None = None,
    *,
    category: str = CATEGORY_FOOD,
    actor=None,
) -> TestPackage:
    """Create a new test package at version 1."""
    name = (sample_product_name or "").strip()
    if not name:
        raise ValueError("Sample product name is required.")
    ptype = normalize_package_type(package_type)
    if not ptype:
        raise ValueError("Valid package type is required.")
    cat = normalize_category(category)
    wl, nwl = validate_package_test_sets(
        test_keys_with_logo,
        test_keys_without_logo or [],
        cat,
    )

    existing = _find_active_package_by_product_name(name, category=cat)
    if existing is not None:
        raise ValueError(
            f"An active package already exists for '{name}' "
            f"(#{existing.id}, {existing.package_type_label}). "
            "Edit it or deactivate it first."
        )

    insert_pkg = """
        INSERT INTO sample_test_packages (
            sample_product_name, package_type, category, current_version_no, is_active
        )
        VALUES (%s, %s, %s, 1, TRUE)
        RETURNING id, sample_product_name, package_type, category,
                  current_version_no, is_active
    """
    insert_test = """
        INSERT INTO sample_test_package_tests (
            package_id, test_key, sort_order, logo_scope
        )
        VALUES (%s, %s, %s, %s)
    """

    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(insert_pkg, (name, ptype, cat))
                row = cur.fetchone()
                package_id = int(row[0])
                _insert_package_tests(cur, insert_test, package_id, wl, nwl)
    except Exception as exc:  # noqa: BLE001
        msg = str(exc).lower()
        if "unique" in msg or "duplicate" in msg:
            raise ValueError(
                f"A package already exists for '{name}' "
                f"({PACKAGE_TYPES[ptype]})."
            ) from exc
        raise

    total = len(wl) + len(nwl)
    log_from_user(
        actor,
        "package.create",
        ENTITY_TABLE,
        package_id,
        details=(
            f"{name} / {PACKAGE_TYPES[ptype]} / "
            f"WL:{len(wl)} NWL:{len(nwl)} ({total} tests)"
        ),
    )
    pkg = _header_to_package(row)
    pkg.test_keys_with_logo = wl
    pkg.test_keys_without_logo = nwl
    return pkg
def update_package(
    package_id: int,
    test_keys_with_logo: list[str],
    test_keys_without_logo: list[str],
    edit_reason: str,
    *,
    sample_product_name: Optional[str] = None,
    actor=None,
) -> TestPackage:
    """Update this package in place. Prior state is kept in entity_versions."""
    validate_edit_reason(edit_reason)
    existing = get_package(package_id)
    if existing is None:
        raise ValueError(f"Package #{package_id} was not found.")
    if not existing.is_active:
        raise ValueError("Cannot update an inactive package.")

    wl, nwl = validate_package_test_sets(
        test_keys_with_logo,
        test_keys_without_logo,
        existing.category,
    )
    new_name = (sample_product_name or "").strip() or existing.sample_product_name
    if new_name.lower() != (existing.sample_product_name or "").strip().lower():
        conflict = _find_active_package_by_product_name(
            new_name, category=existing.category
        )
        if conflict is not None and conflict.id != package_id:
            raise ValueError(
                f"An active package already exists for '{new_name}' "
                f"(#{conflict.id}). Edit that package or deactivate it first."
            )

    save_version(
        ENTITY_TABLE,
        package_id,
        package_snapshot(package_id),
        edit_reason,
        actor=actor,
    )

    new_version = existing.current_version_no + 1
    update_sql = """
        UPDATE sample_test_packages
           SET sample_product_name = %s,
               current_version_no = %s,
               updated_at = NOW()
         WHERE id = %s
    """
    delete_tests = """
        DELETE FROM sample_test_package_tests
         WHERE package_id = %s
    """
    insert_test = """
        INSERT INTO sample_test_package_tests (
            package_id, test_key, sort_order, logo_scope
        )
        VALUES (%s, %s, %s, %s)
    """

    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(update_sql, (new_name, new_version, package_id))
                cur.execute(delete_tests, (package_id,))
                _insert_package_tests(cur, insert_test, package_id, wl, nwl)
    except Exception as exc:  # noqa: BLE001
        msg = str(exc).lower()
        if "unique" in msg or "duplicate" in msg:
            raise ValueError(
                f"A package already exists for '{new_name}'."
            ) from exc
        raise

    total = len(wl) + len(nwl)
    log_from_user(
        actor,
        "package.update",
        ENTITY_TABLE,
        package_id,
        details=(
            f"v{new_version} / "
            f"WL:{len(wl)} NWL:{len(nwl)} ({total} tests)"
        ),
        edit_reason=edit_reason,
    )
    updated = get_package(package_id)
    if updated is None:
        raise RuntimeError("Package update succeeded but reload failed.")
    return updated
def delete_package(package_id: int, edit_reason: str, *, actor=None) -> None:
    """Soft-delete a package after archiving a version snapshot."""
    validate_edit_reason(edit_reason)
    existing = get_package(package_id)
    if existing is None:
        raise ValueError(f"Package #{package_id} was not found.")
    if not existing.is_active:
        return

    pending = _count_pending_sample_references(package_id)
    if pending:
        raise ValueError(
            f"Cannot delete: package is assigned to {pending} pending sample(s)."
        )

    save_version(
        ENTITY_TABLE,
        package_id,
        package_snapshot(package_id),
        edit_reason,
        actor=actor,
    )

    sql = """
        UPDATE sample_test_packages
           SET is_active = FALSE, updated_at = NOW()
         WHERE id = %s
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (package_id,))

    log_from_user(
        actor,
        "package.delete",
        ENTITY_TABLE,
        package_id,
        edit_reason=edit_reason,
    )
def activate_package(package_id: int, edit_reason: str, *, actor=None) -> TestPackage:
    """Re-activate a deactivated package after archiving a version snapshot."""
    validate_edit_reason(edit_reason)
    existing = get_package(package_id)
    if existing is None:
        raise ValueError(f"Package #{package_id} was not found.")
    if existing.is_active:
        raise ValueError("Package is already active.")

    conflict = _find_active_package_by_product_name(
        existing.sample_product_name,
        category=existing.category,
    )
    if conflict is not None and conflict.id != package_id:
        raise ValueError(
            f"Cannot activate: an active package already exists for "
            f"'{existing.sample_product_name}' (#{conflict.id}, "
            f"{conflict.package_type_label}). Deactivate it first."
        )

    save_version(
        ENTITY_TABLE,
        package_id,
        package_snapshot(package_id),
        edit_reason,
        actor=actor,
    )

    sql = """
        UPDATE sample_test_packages
           SET is_active = TRUE, updated_at = NOW()
         WHERE id = %s
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (package_id,))

    log_from_user(
        actor,
        "package.activate",
        ENTITY_TABLE,
        package_id,
        edit_reason=edit_reason,
    )
    activated = get_package(package_id)
    if activated is None:
        raise RuntimeError("Package activation succeeded but reload failed.")
    return activated
def list_package_versions(package_id: int, limit: int = 50) -> list:
    """Return version rows for a package, newest first."""
    return list_versions(
        entity_table=ENTITY_TABLE,
        entity_id=str(package_id),
        limit=limit,
    )
def get_package_version_snapshot(package_id: int, version_no: int) -> Optional[dict]:
    """Load a specific historical snapshot by version number."""
    for ver in list_package_versions(package_id, limit=500):
        snap = ver.snapshot()
        if int(snap.get("version_no") or ver.version_no) == int(version_no):
            return snap
    return None
def build_current_version_snapshot(package_id: int) -> dict[str, Any]:
    """Snapshot of the live package (for comparing with historical versions)."""
    return package_snapshot(package_id)
def _count_pending_sample_references(package_id: int) -> int:
    sql = """
        SELECT COUNT(*)
          FROM request_samples
         WHERE package_id = %s AND status = 'pending'
    """
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (package_id,))
                row = cur.fetchone()
        return int(row[0]) if row else 0
    except Exception:  # noqa: BLE001
        return 0
def _load_test_sets(package_id: int) -> tuple[list[str], list[str]]:
    sql = """
        SELECT test_key, COALESCE(logo_scope, 'with_logo')
          FROM sample_test_package_tests
         WHERE package_id = %s
         ORDER BY sort_order, test_key
    """
    with_logo: list[str] = []
    without_logo: list[str] = []
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (package_id,))
                for test_key, scope in cur.fetchall():
                    key = str(test_key)
                    if scope == LOGO_SCOPE_WITHOUT:
                        without_logo.append(key)
                    else:
                        with_logo.append(key)
    except Exception:  # noqa: BLE001
        return [], []
    return with_logo, without_logo
def _insert_package_tests(
    cur,
    insert_sql: str,
    package_id: int,
    with_logo: list[str],
    without_logo: list[str],
) -> None:
    order = 0
    for key in with_logo:
        cur.execute(insert_sql, (package_id, key, order, LOGO_SCOPE_WITH))
        order += 1
    for key in without_logo:
        cur.execute(insert_sql, (package_id, key, order, LOGO_SCOPE_WITHOUT))
        order += 1
def _header_to_package(row: tuple) -> TestPackage:
    return TestPackage(
        id=int(row[0]),
        sample_product_name=row[1] or "",
        package_type=row[2] or "",
        category=row[3] or CATEGORY_FOOD,
        current_version_no=int(row[4] or 1),
        is_active=bool(row[5]),
    )
def filter_resolved_keys(keys: list[str], category: str) -> list[str]:
    """Filter resolved package keys for a sample category."""
    return filter_keys_for_category(keys, category)
