"""
db/migrate.py
-------------
Apply idempotent SQL migrations so an existing Docker volume stays in sync
with the current code (avoids missing-table login failures).
"""

from __future__ import annotations

import logging
from pathlib import Path

from db.connection import get_db

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"

# Order matters: auth before roles; users before versions FK; samples/customers first.
_MIGRATION_FILES = (
    "migrate_samples.sql",
    "migrate_auth.sql",
    "migrate_user_roles.sql",
    "migrate_protocol.sql",
    "migrate_category.sql",
    "migrate_audit.sql",
    "migrate_contacts.sql",
    "migrate_versions.sql",
    "migrate_sample_assignment.sql",
    "migrate_protocol_number.sql",
    "migrate_report_format.sql",
    "migrate_test_packages.sql",
    "migrate_package_type_basic_nutrition.sql",
    "migrate_custom_formulas.sql",
    "migrate_custom_formula_validation.sql",
    "migrate_package_logo_scope.sql",
    "migrate_micro_category.sql",
    "migrate_water_micro_analyst.sql",
    "migrate_row_soft_delete.sql",
    "migrate_dedupe_packages.sql",
    "migrate_sample_verification.sql",
    "migrate_catalog_test_specs.sql",
    "migrate_sample_categories.sql",
    "migrate_retention_50_days.sql",
    "migrate_gst_optional.sql",
    "migrate_appearance_master.sql",
    "migrate_sample_condition_master.sql",
    "migrate_sample_request_details.sql",
    "migrate_analysis_date_range.sql",
    "migrate_protocol_disclaimer.sql",
    "migrate_drop_protocol_family.sql",
    "migrate_unify_food_test_keys.sql",
    "migrate_custom_formulas_category_only.sql",
    "migrate_formula_versions_and_kinds.sql",
    "migrate_reviewer_report_drafts.sql",
    "migrate_request_customer_snapshot.sql",
    "migrate_tests_inactive_json.sql",
    "migrate_allow_repeated_sample_codes.sql",
    "migrate_water_sample_parameters.sql",
    "migrate_reception_intake_drafts.sql",
    "migrate_protocol_reference.sql",
    "migrate_report_reference.sql",
    "migrate_custom_formula_prior_inputs.sql",
    "migrate_parameter_master.sql",
    "migrate_parameter_master_builtins.sql",
    "migrate_test_methods.sql",
    "migrate_formula_layouts.sql",
    "migrate_reception_sample_fields.sql",
    "migrate_test_parameters.sql",
    "migrate_test_specifications.sql",
    "migrate_test_remarks.sql",
)

_applied = False


def migration_file_path(name: str) -> Path:
    return SCRIPTS / name


def validate_migration_files() -> list[str]:
    """Return migration names listed in code but missing under scripts/."""
    missing: list[str] = []
    for name in _MIGRATION_FILES:
        if not migration_file_path(name).is_file():
            missing.append(name)
    return missing


def apply_sql_file(path: Path) -> None:
    """Execute one SQL file against the configured database."""
    sql = path.read_text(encoding="utf-8")
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql)


def ensure_schema(*, force: bool = False, strict: bool = False) -> list[str]:
    """
    Apply all known migrate_*.sql scripts (IF NOT EXISTS / safe re-runs).

    Runs once per process unless ``force=True``. Returns names applied this call.
    When ``strict=True``, raises if any registered migration file is missing.
    """
    global _applied
    if _applied and not force:
        return []

    missing = validate_migration_files()
    if missing:
        details = "\n".join(f"  - {migration_file_path(n)}" for n in missing)
        if strict:
            raise FileNotFoundError(
                "Database migration files missing from scripts/:\n" + details
            )
        for name in missing:
            logger.warning("Migration file missing (skipped): %s", migration_file_path(name))

    applied: list[str] = []
    for name in _MIGRATION_FILES:
        path = migration_file_path(name)
        if not path.is_file():
            continue
        apply_sql_file(path)
        applied.append(name)

    from db.seed_catalog_specs import seed_builtin_specs

    seed_builtin_specs()

    _applied = True
    return applied
