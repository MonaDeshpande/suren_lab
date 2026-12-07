"""Sanity checks for idempotent DB migration scripts (no live DB required)."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"


def test_migrate_py_includes_product_memory_migrations():
    from db.migrate import _MIGRATION_FILES

    assert "migrate_dedupe_packages.sql" in _MIGRATION_FILES
    assert "migrate_package_type_basic_nutrition.sql" in _MIGRATION_FILES
    assert "migrate_drop_protocol_family.sql" in _MIGRATION_FILES
    assert "migrate_unify_food_test_keys.sql" in _MIGRATION_FILES
    assert "migrate_custom_formulas_category_only.sql" in _MIGRATION_FILES
    assert "migrate_formula_versions_and_kinds.sql" in _MIGRATION_FILES
    assert "migrate_custom_formula_prior_inputs.sql" in _MIGRATION_FILES
    row_soft = _MIGRATION_FILES.index("migrate_row_soft_delete.sql")
    dedupe = _MIGRATION_FILES.index("migrate_dedupe_packages.sql")
    assert dedupe > row_soft
    unify = _MIGRATION_FILES.index("migrate_unify_food_test_keys.sql")
    category_only = _MIGRATION_FILES.index("migrate_custom_formulas_category_only.sql")
    drop_family = _MIGRATION_FILES.index("migrate_drop_protocol_family.sql")
    assert drop_family < unify < category_only


def test_all_migration_files_exist_on_disk():
    from db.migrate import _MIGRATION_FILES, migration_file_path

    missing = [name for name in _MIGRATION_FILES if not migration_file_path(name).is_file()]
    assert not missing, f"Missing migration SQL files: {missing}"


def test_row_soft_delete_uses_product_memory_unique_index():
    sql = (SCRIPTS / "migrate_row_soft_delete.sql").read_text(encoding="utf-8")
    assert "package_type" not in sql.split("idx_sample_test_packages_unique_active")[1].split(
        "WHERE"
    )[0]
    assert "lower(trim(sample_product_name))" in sql
    assert "category" in sql


def test_schema_sql_matches_product_memory_index():
    schema = (ROOT / "db" / "schema.sql").read_text(encoding="utf-8")
    assert "protocol_family" not in schema.split("custom_formulas")[1].split("CREATE TABLE")[0]
    assert "idx_sample_test_packages_unique_active" in schema
    assert "package_type,\n        category" not in schema
