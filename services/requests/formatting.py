def storage_temperature_select_value(stored: str | None) -> str:
    """Map a stored value to the Reception selectbox option."""
    text = (stored or "").strip()
    if not text:
        return ""
    if text in _CANONICAL_STORAGE_TEMPERATURES:
        return text
    return STORAGE_TEMPERATURE_OTHER
def format_storage_temperature_celsius(value: str) -> str:
    """Normalize storage temperature text to include a degree-C symbol when missing."""
    text = (value or "").strip()
    if not text:
        return ""
    lower = text.lower()
    if "°c" in lower or lower.endswith(" c"):
        return text
    if text.isdigit():
        return f"{text}\u00B0C"
    if lower.endswith("c") and len(text) >= 2 and text[-2].isdigit():
        return f"{text[:-1]}\u00B0C"
    return f"{text}\u00B0C"
def storage_temperature_for_save(
    select_value: str,
    other_text: str | None,
) -> str:
    """Merge selectbox + Other text into the value stored on the sample/request."""
    choice = (select_value or "").strip()
    if not choice:
        return ""
    if choice == STORAGE_TEMPERATURE_OTHER:
        raw = (other_text or "").strip()
        return format_storage_temperature_celsius(raw) if raw else ""
    if choice in _CANONICAL_STORAGE_TEMPERATURES:
        return choice
    return format_storage_temperature_celsius(choice)
DELIVERY_MODE_OPTIONS = ["Collect", "Courier", "Email/Whatsapp"]
_DELIVERY_MODE_ALIASES = {
    "collect": "Collect",
    "courier": "Courier",
    "email/whatsapp": "Email/Whatsapp",
    "email": "Email/Whatsapp",
    "whatsapp": "Email/Whatsapp",
}
def _canonical_delivery_mode(value: str) -> str | None:
    text = (value or "").strip()
    if not text:
        return None
    if text in DELIVERY_MODE_OPTIONS:
        return text
    return _DELIVERY_MODE_ALIASES.get(text.lower())
def parse_delivery_modes(stored: str | None) -> list[str]:
    """Parse a stored delivery_mode string into canonical multiselect values."""
    text = (stored or "").strip()
    if not text:
        return []
    selected: list[str] = []
    seen: set[str] = set()
    for part in text.split(","):
        canonical = _canonical_delivery_mode(part)
        if canonical and canonical not in seen:
            seen.add(canonical)
            selected.append(canonical)
    return [opt for opt in DELIVERY_MODE_OPTIONS if opt in seen]
def format_delivery_modes(modes: list[str] | None) -> str:
    """Serialize multiselect values for storage on test_requests."""
    if not modes:
        return ""
    selected: list[str] = []
    seen: set[str] = set()
    for mode in modes:
        canonical = _canonical_delivery_mode(str(mode))
        if canonical and canonical not in seen:
            seen.add(canonical)
            selected.append(canonical)
    ordered = [opt for opt in DELIVERY_MODE_OPTIONS if opt in seen]
    return ", ".join(ordered)
def delivery_mode_is_selected(stored: str | None, option: str) -> bool:
    """True when a delivery option is included in the stored value."""
    canonical = _canonical_delivery_mode(option)
    if not canonical:
        return False
    return canonical in parse_delivery_modes(stored)
