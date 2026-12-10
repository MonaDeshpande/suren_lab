def get_test(key: str) -> LabTest:
    """Return a catalog test by key; built-in first, then active custom formulas."""
    key = (key or "").strip()
    if key in TEST_CATALOG:
        base = TEST_CATALOG[key]
        try:
            from services.catalog_specs import get_spec

            spec = get_spec(key)
        except Exception:  # noqa: BLE001
            spec = None
        if spec is not None:
            return replace(
                base,
                name=spec.test_name or base.name,
                method=spec.method_of_analysis or base.method,
                unit=spec.default_unit if spec.default_unit is not None else base.unit,
            )
        return base
    from services.custom_formulas import load_custom_lab_tests

    custom = load_custom_lab_tests()
    if key in custom:
        return custom[key]
    raise KeyError(key)
def _merged_custom_tests() -> dict[str, LabTest]:
    from services.custom_formulas import load_custom_lab_tests

    return load_custom_lab_tests()
def all_test_keys() -> list[str]:
    """Ordered list of all catalog keys (food, water, micro, plus custom)."""
    custom_keys = [k for k in _merged_custom_tests().keys() if k not in TEST_CATALOG]
    return (
        list(FOOD_TEST_KEYS)
        + list(WATER_TEST_KEYS)
        + list(WATER_MICRO_TEST_KEYS)
        + list(MICRO_TEST_KEYS)
        + custom_keys
    )
def food_intake_catalog_keys() -> list[str]:
    """All food tests available at reception (built-in + active custom)."""
    return catalog_keys_for_category(CATEGORY_FOOD)
def catalog_keys_for_category(category: Optional[str]) -> list[str]:
    """Stable display order for a sample category's catalog tests."""
    cat = normalize_category(category)
    if cat == CATEGORY_WATER:
        base = list(WATER_TEST_KEYS) + list(WATER_MICRO_TEST_KEYS)
    elif cat == CATEGORY_FOOD:
        base = list(FOOD_TEST_KEYS)
    elif cat == CATEGORY_MICRO:
        base = list(MICRO_TEST_KEYS)
    else:
        base = []
    custom_keys = [
        t.key
        for t in _merged_custom_tests().values()
        if cat in (t.categories or []) and t.key not in base
    ]
    return base + custom_keys
def default_test_keys_for_category(category: Optional[str]) -> list[str]:
    """Tests auto-assigned at Reception (water = 13, micro = 6)."""
    cat = normalize_category(category)
    if cat == CATEGORY_WATER:
        return list(WATER_TEST_KEYS) + list(WATER_MICRO_TEST_KEYS)
    if cat == CATEGORY_MICRO:
        return list(MICRO_TEST_KEYS)
    return []
def normalize_category(category: Optional[str]) -> str:
    """Return a valid category key; default food."""
    from services.sample_categories import normalize_sample_category

    return normalize_sample_category(category)
def category_label(category: Optional[str]) -> str:
    """Human-readable label for a category key or a typed Other name."""
    from services.sample_categories import all_sample_categories

    raw = (category or "").strip()
    key = normalize_category(raw)
    cats = all_sample_categories(include_inactive=True)
    if key in cats:
        return cats[key]
    if key in SAMPLE_CATEGORIES:
        return SAMPLE_CATEGORIES[key]
    return raw or SAMPLE_CATEGORIES[CATEGORY_FOOD]
def tests_for_category(category: Optional[str]) -> list[LabTest]:
    """Catalog tests allowed for the given sample category (built-in + custom)."""
    cat = normalize_category(category)
    builtin = [t for t in TEST_CATALOG.values() if cat in (t.categories or [])]
    custom = [
        t for t in _merged_custom_tests().values() if cat in (t.categories or [])
    ]
    return builtin + custom
def list_tests_for_select(category: Optional[str] = None) -> list[tuple[str, str]]:
    """(key, display_label) pairs for Streamlit multiselect, optionally filtered."""
    if category is None:
        tests = list(TEST_CATALOG.values())
    else:
        tests = tests_for_category(category)
    ordered = _ordered_tests(tests, category)
    return _labels_for_named_keys([(t.key, test_select_label(t)) for t in ordered])
def test_select_label(test: LabTest) -> str:
    """Multiselect label: the test name. The method is chosen separately."""
    return (test.name or "").strip() or test.key
def _labels_for_named_keys(pairs: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Keep the name. A repeated name keeps the key so each label maps to one test."""
    counts: dict[str, int] = {}
    for _key, name in pairs:
        counts[name] = counts.get(name, 0) + 1
    labeled: list[tuple[str, str]] = []
    for key, name in pairs:
        label = name if counts[name] == 1 else f"{name} ({key})"
        labeled.append((key, label))
    return labeled
def _ordered_tests(tests: list[LabTest], category: Optional[str]) -> list[LabTest]:
    """Preserve catalog order when filtering by category; append custom tests."""
    cat = normalize_category(category)
    if cat == CATEGORY_FOOD:
        by_key = {t.key: t for t in tests}
        ordered = [by_key[k] for k in FOOD_TEST_KEYS if k in by_key]
        for t in tests:
            if t.key not in FOOD_TEST_KEYS:
                ordered.append(t)
        return ordered
    if cat == CATEGORY_WATER:
        by_key = {t.key: t for t in tests}
        ordered = [by_key[k] for k in WATER_TEST_KEYS if k in by_key]
        for t in tests:
            if t.key not in WATER_TEST_KEYS:
                ordered.append(t)
        return ordered
    if cat == CATEGORY_MICRO:
        by_key = {t.key: t for t in tests}
        ordered = [by_key[k] for k in MICRO_TEST_KEYS if k in by_key]
        for t in tests:
            if t.key not in MICRO_TEST_KEYS:
                ordered.append(t)
        return ordered
    return tests
def test_unsaved_display_name(test_key: str) -> str:
    """Test name for generate-time warnings. The catalog method stays off the name."""
    test = TEST_CATALOG.get(test_key)
    if not test:
        return test_key
    name = (test.name or "").strip() or test_key
    shared = sum(
        1
        for other in TEST_CATALOG.values()
        if ((other.name or "").strip() or other.key) == name
    )
    if shared > 1:
        return f"{name} ({test_key})"
    return name
def filter_keys_for_category(keys: list[str], category: Optional[str]) -> list[str]:
    """Keep only catalog keys that belong to the sample category."""
    allowed = {t.key for t in tests_for_category(category)}
    return [k for k in keys if k in allowed]
def missing_required_inputs(
    test: LabTest,
    inputs: dict[str, Any],
    ctx: Optional[dict[str, float]] = None,
) -> list[str]:
    """Return labels of required fields that are empty.

    A prior-result field is satisfied when that test is already saved on the sample.
    """
    saved = ctx or {}
    missing = []
    answer_mode = str(inputs.get("answer_mode") or "value").strip().lower()
    for f in test.inputs:
        if not f.required:
            continue
        if f.key == "result_value" and answer_mode in ("quantitative", "qualitative"):
            continue
        val = inputs.get(f.key)
        if val is None or str(val).strip() == "":
            source = (getattr(f, "source_test_key", "") or "").strip()
            if source and saved.get(source) is not None:
                continue
            missing.append(f.label)
    if test.key == "protein":
        titrant = protein_titrant_from(inputs)
        norm_key = protein_normality_key(titrant)
        norm_label = protein_normality_label(titrant)
        if not str(inputs.get(norm_key) or "").strip():
            missing.append(f"Normality of {norm_label}")
    return missing
def excess_decimal_inputs(test: LabTest, inputs: dict[str, Any]) -> list[str]:
    """Return labels of number fields with more than 4 decimal places."""
    from services.number_format import numeric_text_for_decimals, validate_max_decimals

    labels: list[str] = []
    for f in test.inputs:
        if f.field_type != "number":
            continue
        val = inputs.get(f.key)
        if val is None or str(val).strip() == "":
            continue
        try:
            validate_max_decimals(numeric_text_for_decimals(str(val)), 4)
        except ValueError:
            labels.append(f.label)
    return labels
