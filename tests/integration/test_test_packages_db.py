"""

Integration tests for test packages (requires PostgreSQL).

"""



from __future__ import annotations



import uuid



import pytest



from services.test_packages import (

    PACKAGE_TYPE_BASIC_NUTRITION,

    PACKAGE_TYPE_FSSAI,

    PACKAGE_TYPE_NUTRITION_ONLY,

    activate_package,

    create_package,

    delete_package,

    describe_sample_package,

    describe_sample_package_for_product,

    get_package,

    list_package_versions,

    package_status_label,

    resolve_package_for_product,

    resolve_package_tests,

    update_package,

    upsert_food_product_defaults,

)

from services.protocols.test_catalog import food_intake_catalog_keys

from db.connection import get_db



pytestmark = pytest.mark.integration





def _purge_qa_packages(extra_ids: list[int] | None = None) -> None:
    """Delete QA-prefixed packages and any explicitly tracked ids."""
    tracked = [int(i) for i in (extra_ids or [])]
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id FROM sample_test_packages
                 WHERE sample_product_name ILIKE %s
                    OR id = ANY(%s)
                """,
                ("QA %", tracked),
            )
            ids = [int(row[0]) for row in cur.fetchall()]
            if not ids:
                return
            cur.execute(
                """
                DELETE FROM entity_versions
                 WHERE entity_table = %s AND entity_id = ANY(%s)
                """,
                ("sample_test_packages", [str(i) for i in ids]),
            )
            cur.execute(
                "DELETE FROM sample_test_packages WHERE id = ANY(%s)",
                (ids,),
            )


@pytest.fixture
def clean_packages():
    """Remove QA packages before and after the test, including untracked ids."""
    _purge_qa_packages()
    created_ids: list[int] = []
    yield created_ids
    _purge_qa_packages(created_ids)





def test_package_crud_and_versioning(require_db, clean_packages):

    suffix = uuid.uuid4().hex[:8]

    name = f"QA Jaggery {suffix}"

    keys_wl = ["moisture", "total_ash", "added_color"]

    keys_nwl = ["protein"]

    pkg = create_package(name, PACKAGE_TYPE_FSSAI, keys_wl, keys_nwl)

    clean_packages.append(pkg.id)



    assert pkg.current_version_no == 1

    assert pkg.test_keys_with_logo == keys_wl

    assert pkg.test_keys_without_logo == keys_nwl

    assert pkg.test_keys == keys_wl + keys_nwl



    resolved = resolve_package_tests(name, PACKAGE_TYPE_FSSAI)

    assert resolved is not None

    assert resolved.package_id == pkg.id

    assert resolved.saved_test_keys_with_logo == keys_wl

    assert resolved.saved_test_keys_without_logo == keys_nwl

    catalog = food_intake_catalog_keys()

    assert resolved.test_keys_with_logo == catalog



    updated = update_package(

        pkg.id,

        ["moisture"],

        ["protein", "total_fat"],

        "Removed ash per SOP update for QA",

    )

    assert updated.id == pkg.id
    assert updated.is_active is True
    assert get_package(pkg.id).is_active is True

    assert updated.current_version_no == 2

    assert updated.test_keys_with_logo == ["moisture"]

    assert updated.test_keys_without_logo == ["protein", "total_fat"]



    versions = list_package_versions(pkg.id)

    assert len(versions) >= 1

    assert versions[0].edit_reason



    resolved2 = resolve_package_tests(name, PACKAGE_TYPE_FSSAI)

    assert resolved2 is not None

    assert resolved2.package_id == updated.id

    assert resolved2.package_version_no == 2

    assert resolved2.saved_test_keys_with_logo == ["moisture"]



    delete_package(updated.id, "QA cleanup deactivate package")

    assert get_package(updated.id).is_active is False

    auto = resolve_package_tests(name, PACKAGE_TYPE_FSSAI)

    assert auto is not None

    assert auto.saved_test_keys_with_logo == []

    clean_packages.append(auto.package_id)





def test_package_unique_per_name(require_db, clean_packages):

    suffix = uuid.uuid4().hex[:8]

    name = f"QA Sugar {suffix}"

    pkg = create_package(name, PACKAGE_TYPE_NUTRITION_ONLY, ["moisture"], [])

    clean_packages.append(pkg.id)

    with pytest.raises(ValueError, match="already exists"):
        create_package(name, PACKAGE_TYPE_NUTRITION_ONLY, ["protein"], [])

    with pytest.raises(ValueError, match="already exists"):
        create_package(name, PACKAGE_TYPE_FSSAI, ["moisture"], ["total_ash"])


def test_activate_package_after_deactivate(require_db, clean_packages):
    suffix = uuid.uuid4().hex[:8]
    name = f"QA Activate {suffix}"
    pkg = create_package(name, PACKAGE_TYPE_FSSAI, ["moisture"], ["total_ash"])
    clean_packages.append(pkg.id)

    delete_package(pkg.id, "QA deactivate before activate test")
    auto = resolve_package_tests(name, PACKAGE_TYPE_FSSAI)
    assert auto is not None
    clean_packages.append(auto.package_id)
    delete_package(auto.package_id, "QA remove auto profile before reactivate")
    desc = describe_sample_package(name, PACKAGE_TYPE_FSSAI)
    assert desc["status"] == "inactive"

    activated = activate_package(pkg.id, "QA reactivate package for intake")
    assert activated.is_active is True
    assert resolve_package_tests(name, PACKAGE_TYPE_FSSAI) is not None
    desc2 = describe_sample_package(name, PACKAGE_TYPE_FSSAI)
    assert desc2["status"] == "defined"
    assert package_status_label(desc2) == "Defined"


def test_activate_package_rejects_already_active(require_db, clean_packages):
    suffix = uuid.uuid4().hex[:8]
    name = f"QA AlreadyActive {suffix}"
    pkg = create_package(name, PACKAGE_TYPE_FSSAI, ["moisture"], [])
    clean_packages.append(pkg.id)

    with pytest.raises(ValueError, match="already active"):
        activate_package(pkg.id, "QA try activate active package")


def test_describe_sample_package_not_defined(require_db):
    name = f"NoSuchProduct_{uuid.uuid4().hex[:10]}"
    desc = describe_sample_package(name, PACKAGE_TYPE_FSSAI)
    assert desc["status"] == "not_defined"
    assert package_status_label(desc) == "Not defined"


def test_resolve_package_for_product_single_active(require_db, clean_packages):
    suffix = uuid.uuid4().hex[:8]
    name = f"QA ProductOnly {suffix}"
    pkg = create_package(name, PACKAGE_TYPE_FSSAI, ["moisture"], ["total_ash"])
    clean_packages.append(pkg.id)

    resolved = resolve_package_for_product(name)
    assert resolved is not None
    assert resolved.package_id == pkg.id
    saved = set(resolved.saved_test_keys_with_logo + resolved.saved_test_keys_without_logo)
    assert saved == {"moisture", "total_ash"}

    desc = describe_sample_package_for_product(name)
    assert desc["status"] == "defined"
    assert len(desc["test_keys"]) == 2


def test_resolve_package_for_product_duplicate(require_db, clean_packages):
    from db.connection import get_db

    suffix = uuid.uuid4().hex[:8]
    name = f"QA Dup {suffix}"
    pkg1 = create_package(name, PACKAGE_TYPE_FSSAI, ["moisture"], [])
    clean_packages.append(pkg1.id)
    delete_package(pkg1.id, "QA setup duplicate test")
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE sample_test_packages
                   SET is_active = FALSE, updated_at = NOW()
                 WHERE lower(trim(sample_product_name)) = lower(trim(%s))
                   AND category = 'food'
                """,
                (name,),
            )
        conn.commit()
    pkg2 = create_package(name, PACKAGE_TYPE_BASIC_NUTRITION, ["protein"], [])
    clean_packages.append(pkg2.id)

    resolved = resolve_package_for_product(name)
    assert resolved is not None
    assert resolved.package_id == pkg2.id
    desc = describe_sample_package_for_product(name)
    assert desc["status"] == "defined"
    assert desc.get("active_count", 1) == 1


def test_food_product_memory_upsert_and_recall(require_db, clean_packages):
    suffix = uuid.uuid4().hex[:8]
    name = f"QA Masala {suffix}"
    first = resolve_package_for_product(name)
    assert first is not None
    clean_packages.append(first.package_id)
    assert first.saved_test_keys_with_logo == []

    upsert_food_product_defaults(name, ["moisture"], ["total_ash"])
    second = resolve_package_for_product(name)
    assert second is not None
    assert second.package_id == first.package_id
    assert second.saved_test_keys_with_logo == ["moisture"]
    assert second.saved_test_keys_without_logo == ["total_ash"]
    assert "protein" in second.catalog_test_keys_with_logo

