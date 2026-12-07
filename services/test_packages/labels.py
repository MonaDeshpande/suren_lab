def is_other_parameters_label(label: Optional[str]) -> bool:
    """True when the Parameters column selectbox is set to Other."""
    return (label or "").strip() == CTR_PARAMETER_OTHER
def parameters_label_to_package_type(label: Optional[str]) -> Optional[str]:
    """Map a Parameters selectbox label to a package type key, or None for Other."""
    text = (label or "").strip()
    if not text or is_other_parameters_label(text):
        return None
    return normalize_package_type(text)
def ctr_parameters_label_for_sample(
    *,
    parameters: Optional[str] = None,
    package_type: Optional[str] = None,
) -> str:
    """Short text for the printed CTR Parameters column (Reception select / Other text)."""
    _ = package_type  # legacy DB column; CTR uses `parameters` only
    params = (parameters or "").strip()
    if params:
        return params
    ptype = normalize_package_type(package_type)
    if ptype:
        return package_type_label(ptype)
    return ""
def ctr_parameters_select_value(
    parameters: Optional[str],
    package_type: Optional[str],
    extra_options: Optional[list[str]] = None,
) -> str:
    """Value for the Food Parameters selectbox when editing an existing sample."""
    label = ctr_parameters_label_for_sample(
        parameters=parameters,
        package_type=package_type,
    )
    allowed = set(CTR_PARAMETER_OPTIONS)
    for item in extra_options or []:
        cleaned = (item or "").strip()
        if cleaned:
            allowed.add(cleaned)
    if label and label not in allowed:
        return CTR_PARAMETER_OTHER
    return label
def normalize_package_type(value: Optional[str]) -> Optional[str]:
    """Return a valid package type key or None."""
    if value is None:
        return None
    text = str(value).strip()
    if text in VALID_PACKAGE_TYPES:
        return PACKAGE_TYPE_ALIASES.get(text, text)
    mapped = LABEL_TO_PACKAGE_TYPE.get(text)
    if mapped:
        return PACKAGE_TYPE_ALIASES.get(mapped, mapped)
    return None
def package_type_label(package_type: Optional[str]) -> str:
    key = normalize_package_type(package_type)
    if not key:
        return ""
    if key == PACKAGE_TYPE_BASIC_NUTRITION:
        return PACKAGE_TYPES[PACKAGE_TYPE_BASIC_NUTRITION]
    return PACKAGE_TYPES.get(key, key)
def package_display_label(sample_product_name: str, package_type: str | None) -> str:
    """Admin list label for a product test package (product name only)."""
    _ = package_type
    name = (sample_product_name or "").strip()
    if name:
        return f"{name} — test package"
    return ""
