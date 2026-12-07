_PACKAGE_ORDER_SQL = {
    "name": "lower(trim(p.sample_product_name)), p.package_type, p.id",
    "id_desc": "p.id DESC",
}


def _package_filters(
    *,
    sample_product_name: Optional[str] = None,
    package_type: Optional[str] = None,
    active_only: bool = True,
    search: Optional[str] = None,
) -> tuple[str, list[Any]]:
    """WHERE clause and params shared by list and count."""
    clauses: list[str] = []
    params: list[Any] = []

    if active_only:
        clauses.append("p.is_active = TRUE")
    if sample_product_name and sample_product_name.strip():
        clauses.append("lower(trim(p.sample_product_name)) = lower(trim(%s))")
        params.append(sample_product_name.strip())
    ptype = normalize_package_type(package_type)
    if ptype:
        clauses.append("p.package_type = %s")
        params.append(ptype)
    q = (search or "").strip()
    if q:
        clauses.append("p.sample_product_name ILIKE %s")
        params.append(f"%{q}%")

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return where, params


def search_packages(
    query: str = "",
    *,
    active_only: bool = True,
    limit: int = 50,
) -> list[TestPackage]:
    """Search packages by product name in SQL, newest matches first."""
    lim = max(1, min(int(limit), 200))
    return list_packages(
        active_only=active_only,
        search=query,
        limit=lim,
        order="id_desc",
    )


def count_packages(
    *,
    sample_product_name: Optional[str] = None,
    package_type: Optional[str] = None,
    active_only: bool = True,
    search: Optional[str] = None,
) -> int:
    """Count packages matching the same filters as list_packages."""
    where, params = _package_filters(
        sample_product_name=sample_product_name,
        package_type=package_type,
        active_only=active_only,
        search=search,
    )
    sql = f"SELECT COUNT(*) FROM sample_test_packages p {where}"
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, tuple(params))
                row = cur.fetchone()
    except Exception:  # noqa: BLE001
        return 0
    return int(row[0]) if row else 0


def list_packages(
    *,
    sample_product_name: Optional[str] = None,
    package_type: Optional[str] = None,
    active_only: bool = True,
    search: Optional[str] = None,
    limit: int = 200,
    offset: int = 0,
    order: str = "name",
) -> list[TestPackage]:
    """List packages with optional filters. Search is applied in SQL before LIMIT."""
    where, params = _package_filters(
        sample_product_name=sample_product_name,
        package_type=package_type,
        active_only=active_only,
        search=search,
    )
    lim = max(1, min(int(limit), 500))
    off = max(0, int(offset))
    order_sql = _PACKAGE_ORDER_SQL.get(order, _PACKAGE_ORDER_SQL["name"])
    sql = f"""
        SELECT p.id, p.sample_product_name, p.package_type, p.category,
               p.current_version_no, p.is_active
          FROM sample_test_packages p
         {where}
         ORDER BY {order_sql}
         LIMIT %s OFFSET %s
    """
    params.extend([lim, off])

    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, tuple(params))
                header_rows = cur.fetchall()
    except Exception:  # noqa: BLE001
        return []

    packages: list[TestPackage] = []
    for row in header_rows:
        pkg = _header_to_package(row)
        wl, nwl = _load_test_sets(pkg.id)
        pkg.test_keys_with_logo = wl
        pkg.test_keys_without_logo = nwl
        packages.append(pkg)
    return packages
def get_package(package_id: int) -> Optional[TestPackage]:
    """Load one package by id."""
    sql = """
        SELECT id, sample_product_name, package_type, category,
               current_version_no, is_active
          FROM sample_test_packages
         WHERE id = %s
    """
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (package_id,))
                row = cur.fetchone()
    except Exception:  # noqa: BLE001
        return None
    if not row:
        return None
    pkg = _header_to_package(row)
    wl, nwl = _load_test_sets(pkg.id)
    pkg.test_keys_with_logo = wl
    pkg.test_keys_without_logo = nwl
    return pkg
def _find_active_package_by_product_name(
    sample_product_name: str,
    *,
    category: str = CATEGORY_FOOD,
) -> Optional[TestPackage]:
    """Return the newest active product-memory row for a product name, or None."""
    packages = _list_active_packages_by_product_name(
        sample_product_name, category=category
    )
    return packages[0] if packages else None
def _list_active_packages_by_product_name(
    sample_product_name: str,
    *,
    category: str = CATEGORY_FOOD,
) -> list[TestPackage]:
    """All active packages matching a product name (legacy duplicates)."""
    name = (sample_product_name or "").strip()
    if not name:
        return []
    cat = normalize_category(category)
    if cat != CATEGORY_FOOD:
        return []

    sql = """
        SELECT id, sample_product_name, package_type, category,
               current_version_no, is_active
          FROM sample_test_packages
         WHERE lower(trim(sample_product_name)) = lower(trim(%s))
           AND category = %s
           AND is_active = TRUE
         ORDER BY id DESC
    """
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (name, cat))
                rows = cur.fetchall()
    except Exception:  # noqa: BLE001
        return []

    packages: list[TestPackage] = []
    for row in rows:
        pkg = _header_to_package(row)
        wl, nwl = _load_test_sets(pkg.id)
        pkg.test_keys_with_logo = wl
        pkg.test_keys_without_logo = nwl
        packages.append(pkg)
    return packages
def _find_package_by_name_type(
    sample_product_name: str,
    package_type: str,
    *,
    category: str = CATEGORY_FOOD,
    active_only: bool = False,
) -> Optional[TestPackage]:
    """Lookup package by product name + type; optionally active rows only."""
    name = (sample_product_name or "").strip()
    ptype = normalize_package_type(package_type)
    if not name or not ptype:
        return None
    cat = normalize_category(category)
    if cat != CATEGORY_FOOD:
        return None

    active_clause = "AND is_active = TRUE" if active_only else ""
    sql = f"""
        SELECT id, sample_product_name, package_type, category,
               current_version_no, is_active
          FROM sample_test_packages
         WHERE lower(trim(sample_product_name)) = lower(trim(%s))
           AND package_type = %s
           AND category = %s
           {active_clause}
         LIMIT 1
    """
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (name, ptype, cat))
                row = cur.fetchone()
    except Exception:  # noqa: BLE001
        return None
    if not row:
        return None
    pkg = _header_to_package(row)
    wl, nwl = _load_test_sets(pkg.id)
    pkg.test_keys_with_logo = wl
    pkg.test_keys_without_logo = nwl
    return pkg
def describe_sample_package(
    sample_product_name: str,
    package_type: str = "",
    *,
    category: str = CATEGORY_FOOD,
    pinned_package_id: Optional[int] = None,
    pinned_version_no: Optional[int] = None,
) -> dict[str, Any]:
    """
    Summarize product test memory by sample product name (read-only; no auto-create).

    ``package_type`` is ignored (legacy); FSSAI / Basic Nutrition are CTR Parameters only.
    """
    _ = package_type
    name = (sample_product_name or "").strip()
    result: dict[str, Any] = {
        "status": "not_defined",
        "package_id": None,
        "version_no": None,
        "display_label": "",
        "is_active": False,
        "pinned_package_id": pinned_package_id,
        "pinned_version_no": pinned_version_no,
        "version_mismatch": False,
        "wl_count": 0,
        "nwl_count": 0,
        "test_keys_with_logo": [],
        "test_keys_without_logo": [],
    }
    if not name:
        return result

    active_pkg = _find_active_package_by_product_name(name, category=category)
    if active_pkg:
        resolved = _package_to_resolved(active_pkg)
        result.update(
            {
                "status": "defined",
                "package_id": resolved.package_id,
                "version_no": resolved.package_version_no,
                "display_label": resolved.display_label,
                "is_active": True,
                "wl_count": len(active_pkg.test_keys_with_logo),
                "nwl_count": len(active_pkg.test_keys_without_logo),
                "test_keys_with_logo": list(active_pkg.test_keys_with_logo),
                "test_keys_without_logo": list(active_pkg.test_keys_without_logo),
            }
        )
    else:
        cat = normalize_category(category)
        inactive = list_packages(sample_product_name=name, active_only=False, limit=20)
        inactive_match = next(
            (
                p
                for p in inactive
                if not p.is_active and normalize_category(p.category) == cat
            ),
            None,
        )
        if inactive_match:
            result.update(
                {
                    "status": "inactive",
                    "package_id": inactive_match.id,
                    "version_no": inactive_match.current_version_no,
                    "display_label": inactive_match.display_label,
                    "is_active": False,
                    "wl_count": len(inactive_match.test_keys_with_logo),
                    "nwl_count": len(inactive_match.test_keys_without_logo),
                    "test_keys_with_logo": list(inactive_match.test_keys_with_logo),
                    "test_keys_without_logo": list(
                        inactive_match.test_keys_without_logo
                    ),
                }
            )

    if pinned_package_id is not None and pinned_version_no is not None:
        current_ver = result.get("version_no")
        if current_ver is not None and int(current_ver) != int(pinned_version_no):
            result["version_mismatch"] = True
        elif result["status"] == "not_defined":
            pinned_pkg = get_package(pinned_package_id)
            if pinned_pkg:
                result["pinned_display_label"] = pinned_pkg.display_label

    return result
def package_status_label(desc: dict[str, Any]) -> str:
    """Human-readable package status for tables."""
    status = desc.get("status") or "not_defined"
    if status == "defined":
        return "Defined"
    if status == "inactive":
        return "Inactive"
    if status in ("ambiguous", "duplicate"):
        return "Duplicate"
    return "Not defined"
def resolve_package_tests(
    sample_product_name: str,
    package_type: str,
    *,
    category: str = CATEGORY_FOOD,
) -> Optional[ResolvedPackage]:
    """Resolve product test memory; CTR package type does not filter tests."""
    _ = package_type
    return resolve_package_for_product(sample_product_name, category=category)
def _package_to_resolved(pkg: TestPackage) -> ResolvedPackage:
    """Build intake lookup: catalog options + saved WL/NWL for this product."""
    catalog = food_intake_catalog_keys()
    saved_wl = list(pkg.test_keys_with_logo)
    saved_nwl = list(pkg.test_keys_without_logo)
    return ResolvedPackage(
        package_id=pkg.id,
        package_version_no=pkg.current_version_no,
        package_type=pkg.package_type,
        sample_product_name=pkg.sample_product_name,
        test_keys=list(catalog),
        test_keys_with_logo=list(catalog),
        test_keys_without_logo=list(catalog),
        display_label=pkg.display_label,
        catalog_test_keys_with_logo=list(catalog),
        catalog_test_keys_without_logo=list(catalog),
        saved_test_keys_with_logo=saved_wl,
        saved_test_keys_without_logo=saved_nwl,
    )
def _create_product_memory_package(
    sample_product_name: str,
    package_type: str,
    *,
    category: str = CATEGORY_FOOD,
    actor=None,
) -> TestPackage:
    """Create an empty product-memory profile (tests filled on CTR save)."""
    name = (sample_product_name or "").strip()
    ptype = normalize_package_type(package_type) or PACKAGE_TYPE_BASIC_NUTRITION
    cat = normalize_category(category)
    wl, nwl = validate_product_memory_test_sets([], [], cat)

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
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(insert_pkg, (name, ptype, cat))
            row = cur.fetchone()
            package_id = int(row[0])
            _insert_package_tests(cur, insert_test, package_id, wl, nwl)
    pkg = _header_to_package(row)
    pkg.test_keys_with_logo = wl
    pkg.test_keys_without_logo = nwl
    log_from_user(
        actor,
        "package.product_memory_create",
        ENTITY_TABLE,
        package_id,
        details=f"{name} (empty defaults)",
    )
    return pkg
def ensure_food_product_memory(
    sample_product_name: str,
    *,
    category: str = CATEGORY_FOOD,
    ctr_package_type: Optional[str] = None,
    actor=None,
) -> TestPackage:
    """Load or auto-create the product-memory row for a food product name."""
    name = (sample_product_name or "").strip()
    cat = normalize_category(category)
    if not name or cat != CATEGORY_FOOD:
        raise ValueError("Food product name is required.")
    existing = _find_active_package_by_product_name(name, category=cat)
    if existing is not None:
        return existing
    # package_type column is legacy metadata only; one memory row per product name.
    _ = ctr_package_type
    return _create_product_memory_package(
        name, PACKAGE_TYPE_FSSAI, category=cat, actor=actor
    )
INTAKE_PRODUCT_MEMORY_EDIT_REASON = "Reception intake test selection"
def upsert_food_product_defaults(
    sample_product_name: str,
    test_keys_with_logo: list[str],
    test_keys_without_logo: list[str],
    *,
    ctr_package_type: Optional[str] = None,
    actor=None,
) -> TestPackage:
    """Persist last WL/NWL selection for a product name (case-insensitive match)."""
    name = (sample_product_name or "").strip()
    if not name:
        raise ValueError("Sample product name is required.")
    wl, nwl = validate_product_memory_test_sets(
        test_keys_with_logo, test_keys_without_logo, CATEGORY_FOOD
    )
    pkg = ensure_food_product_memory(
        name, ctr_package_type=ctr_package_type, actor=actor
    )
    if wl == pkg.test_keys_with_logo and nwl == pkg.test_keys_without_logo:
        return pkg
    return update_package(
        pkg.id,
        wl,
        nwl,
        INTAKE_PRODUCT_MEMORY_EDIT_REASON,
        sample_product_name=name,
        actor=actor,
    )
def resolve_package_for_product(
    sample_product_name: str,
    *,
    category: str = CATEGORY_FOOD,
) -> Optional[ResolvedPackage]:
    """
    Resolve food intake: full catalog + saved defaults for this product name.

    Auto-creates an empty product-memory profile when none exists.
    """
    name = (sample_product_name or "").strip()
    if not name:
        return None
    cat = normalize_category(category)
    if cat != CATEGORY_FOOD:
        return None
    try:
        pkg = ensure_food_product_memory(name, category=cat)
    except ValueError:
        return None
    return _package_to_resolved(pkg)
def _normalize_product_name(name: str) -> str:
    """Lowercase and collapse whitespace for product-name comparison."""
    return " ".join((name or "").strip().lower().split())
def _similarity_score(query: str, candidate: str) -> tuple[int, str] | None:
    """
    Score similarity between entered name and a registered product name.

    Returns (score, reason) with higher scores preferred, or None if no match.
    Reasons: prefix | contains | word
    """
    q = _normalize_product_name(query)
    c = _normalize_product_name(candidate)
    if not q or not c or q == c:
        return None

    shorter, longer = (q, c) if len(q) <= len(c) else (c, q)
    if len(shorter) < 3:
        return None

    if longer.startswith(shorter) or shorter.startswith(longer):
        return (3, "prefix")

    if shorter in longer or longer in shorter:
        return (2, "contains")

    shorter_words = shorter.split()
    longer_words = set(longer.split())
    for word in shorter_words:
        if len(word) >= 3 and word in longer_words:
            return (1, "word")

    return None
def find_similar_packages(
    sample_name: str,
    *,
    category: str = CATEGORY_FOOD,
    limit: int = 3,
) -> list[dict[str, Any]]:
    """Rank active packages similar to the entered product name (not exact)."""
    name = (sample_name or "").strip()
    cat = normalize_category(category)
    if not name or cat != CATEGORY_FOOD:
        return []

    norm_query = _normalize_product_name(name)
    scored: list[tuple[int, str, TestPackage]] = []

    for pkg in list_packages(active_only=True):
        if normalize_category(pkg.category) != cat:
            continue
        if _normalize_product_name(pkg.sample_product_name) == norm_query:
            continue
        match = _similarity_score(name, pkg.sample_product_name)
        if match is None:
            continue
        score, reason = match
        scored.append((score, reason, pkg))

    scored.sort(
        key=lambda item: (
            -item[0],
            item[2].sample_product_name.lower(),
            item[2].id,
        )
    )

    results: list[dict[str, Any]] = []
    for score, reason, pkg in scored[: max(1, limit)]:
        wl_count = len(pkg.test_keys_with_logo)
        nwl_count = len(pkg.test_keys_without_logo)
        results.append(
            {
                "package_id": pkg.id,
                "sample_product_name": pkg.sample_product_name,
                "display_label": pkg.display_label,
                "wl_count": wl_count,
                "nwl_count": nwl_count,
                "test_count": wl_count + nwl_count,
                "match_reason": reason,
                "match_score": score,
            }
        )
    return results
def describe_sample_package_for_product(
    sample_product_name: str,
    *,
    category: str = CATEGORY_FOOD,
) -> dict[str, Any]:
    """
    Summarize package assignment for intake by product name only.

    Status: defined | not_defined | inactive | ambiguous | duplicate
    """
    name = (sample_product_name or "").strip()
    cat = normalize_category(category)
    result: dict[str, Any] = {
        "status": "not_defined",
        "package_id": None,
        "version_no": None,
        "display_label": "",
        "is_active": False,
        "active_count": 0,
        "wl_count": 0,
        "nwl_count": 0,
        "test_keys": [],
        "test_keys_with_logo": [],
        "test_keys_without_logo": [],
        "ambiguous_types": [],
        "duplicate_package_ids": [],
        "similar_packages": [],
    }
    if not name or cat != CATEGORY_FOOD:
        return result

    legacy_dupes = _list_active_packages_by_product_name(name, category=cat)
    if len(legacy_dupes) > 1:
        result["active_count"] = len(legacy_dupes)
        result["duplicate_package_ids"] = [p.id for p in legacy_dupes]
        result["ambiguous_types"] = [
            p.package_type_label for p in legacy_dupes
        ]

    active = resolve_package_for_product(name, category=cat)
    if active is None:
        result["similar_packages"] = find_similar_packages(name, category=cat)
        return result

    saved_wl = list(active.saved_test_keys_with_logo)
    saved_nwl = list(active.saved_test_keys_without_logo)
    result.update(
        {
            "status": "defined",
            "package_id": active.package_id,
            "version_no": active.package_version_no,
            "display_label": active.display_label,
            "is_active": True,
            "active_count": max(1, len(legacy_dupes)),
            "wl_count": len(saved_wl),
            "nwl_count": len(saved_nwl),
            "test_keys": _merge_test_key_lists(saved_wl, saved_nwl),
            "test_keys_with_logo": saved_wl,
            "test_keys_without_logo": saved_nwl,
            "catalog_test_keys_with_logo": list(active.catalog_test_keys_with_logo),
            "catalog_test_keys_without_logo": list(
                active.catalog_test_keys_without_logo
            ),
        }
    )
    result["similar_packages"] = find_similar_packages(name, category=cat)
    return result
def create_package_from_source(
    new_product_name: str,
    source_package_id: int,
    *,
    category: str = CATEGORY_FOOD,
    actor=None,
) -> TestPackage:
    """Create a new package by copying tests from a similar registered product."""
    name = (new_product_name or "").strip()
    if not name:
        raise ValueError("Sample product name is required.")

    source = get_package(int(source_package_id))
    if source is None:
        raise ValueError(f"Source package #{source_package_id} was not found.")
    if not source.is_active:
        raise ValueError("Source package must be active.")

    cat = normalize_category(category)
    if resolve_package_for_product(name, category=cat) is not None:
        raise ValueError(
            f"An active package already exists for '{name}'. "
            "Edit it or deactivate it first."
        )

    pkg = create_package(
        name,
        source.package_type,
        list(source.test_keys_with_logo),
        list(source.test_keys_without_logo),
        category=cat,
        actor=actor,
    )
    log_from_user(
        actor,
        "package.create_from_similar",
        ENTITY_TABLE,
        pkg.id,
        details=(
            f"{name} copied from #{source.id} "
            f"({source.sample_product_name}) / "
            f"WL:{len(pkg.test_keys_with_logo)} "
            f"NWL:{len(pkg.test_keys_without_logo)}"
        ),
    )
    return pkg
