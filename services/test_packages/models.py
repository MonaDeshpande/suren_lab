"""
services/test_packages.py
-------------------------
Versioned test packages keyed by food product name (one active profile per name).
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Optional
from db.connection import get_db
from services.audit import log_from_user
from services.protocols.test_catalog import (
    CATEGORY_FOOD,
    TEST_CATALOG,
    filter_keys_for_category,
    food_intake_catalog_keys,
    get_test,
    normalize_category,
    tests_for_category,
)
from services.versions import list_versions, save_version, validate_edit_reason
ENTITY_TABLE = "sample_test_packages"
PACKAGE_TYPE_FSSAI = "fssai"
PACKAGE_TYPE_BASIC_NUTRITION = "basic_nutrition"
PACKAGE_TYPE_DETAILED_NUTRITION = "detailed_nutrition"
PACKAGE_TYPE_NUTRITION_ONLY = "nutrition_only"
PACKAGE_TYPES: dict[str, str] = {
    PACKAGE_TYPE_FSSAI: "FSSAI",
    PACKAGE_TYPE_BASIC_NUTRITION: "Basic Nutrition",
    PACKAGE_TYPE_NUTRITION_ONLY: "Basic Nutrition",
    PACKAGE_TYPE_DETAILED_NUTRITION: "Detailed Nutrition",
}
VALID_PACKAGE_TYPES = frozenset(
    {
        PACKAGE_TYPE_FSSAI,
        PACKAGE_TYPE_BASIC_NUTRITION,
        PACKAGE_TYPE_NUTRITION_ONLY,
        PACKAGE_TYPE_DETAILED_NUTRITION,
    }
)
PACKAGE_TYPE_LABELS = [
    PACKAGE_TYPES[PACKAGE_TYPE_FSSAI],
    PACKAGE_TYPES[PACKAGE_TYPE_BASIC_NUTRITION],
    PACKAGE_TYPES[PACKAGE_TYPE_DETAILED_NUTRITION],
]
LABEL_TO_PACKAGE_TYPE = {v: k for k, v in PACKAGE_TYPES.items()}
LABEL_TO_PACKAGE_TYPE["Nutrition Only"] = PACKAGE_TYPE_NUTRITION_ONLY
CTR_PARAMETER_OTHER = "Other"
CTR_PARAMETER_OPTIONS = [
    PACKAGE_TYPES[PACKAGE_TYPE_FSSAI],
    PACKAGE_TYPES[PACKAGE_TYPE_BASIC_NUTRITION],
    PACKAGE_TYPES[PACKAGE_TYPE_DETAILED_NUTRITION],
    CTR_PARAMETER_OTHER,
]
PACKAGE_TYPE_ALIASES: dict[str, str] = {
    PACKAGE_TYPE_NUTRITION_ONLY: PACKAGE_TYPE_BASIC_NUTRITION,
}
LOGO_SCOPE_WITH = "with_logo"
LOGO_SCOPE_WITHOUT = "without_logo"
VALID_LOGO_SCOPES = frozenset({LOGO_SCOPE_WITH, LOGO_SCOPE_WITHOUT})
@dataclass
class TestPackage:
    """Live test package row with ordered catalog keys per report scope."""

    id: int
    sample_product_name: str
    package_type: str
    category: str
    current_version_no: int
    is_active: bool
    test_keys_with_logo: list[str] = field(default_factory=list)
    test_keys_without_logo: list[str] = field(default_factory=list)

    @property
    def test_keys(self) -> list[str]:
        """Union of with-logo and without-logo sets (stable order)."""
        return _merge_test_key_lists(
            self.test_keys_with_logo,
            self.test_keys_without_logo,
        )

    @property
    def package_type_label(self) -> str:
        return PACKAGE_TYPES.get(self.package_type, self.package_type)

    @property
    def display_label(self) -> str:
        return package_display_label(
            self.sample_product_name, self.package_type_label
        )
@dataclass
class ResolvedPackage:
    """Intake resolve: full food catalog options + per-product saved WL/NWL defaults."""

    package_id: int
    package_version_no: int
    package_type: str
    sample_product_name: str
    test_keys: list[str]
    test_keys_with_logo: list[str]
    test_keys_without_logo: list[str]
    display_label: str
    catalog_test_keys_with_logo: list[str] = field(default_factory=list)
    catalog_test_keys_without_logo: list[str] = field(default_factory=list)
    saved_test_keys_with_logo: list[str] = field(default_factory=list)
    saved_test_keys_without_logo: list[str] = field(default_factory=list)
@dataclass
class PackageVersionDiffRow:
    """One row in a version comparison table."""

    test_key: str
    test_name: str
    in_version_a: bool
    in_version_b: bool
    change: str  # unchanged | added | removed
