"""Smoke tests for Reception save / CTR download helpers."""

from __future__ import annotations

from services.customers import Customer
from services.requests import SampleRow, TestRequestData
import ui.reception_save as reception_save
from ui.reception_save import form_fingerprint, save_preview_is_current


def test_reception_save_imports_category_food():
    assert reception_save.CATEGORY_FOOD == "food"
    assert reception_save.CATEGORY_WATER == "water"


def test_food_category_branch_uses_imported_constant():
    """render_ctr_downloads compares food samples with CATEGORY_FOOD (was NameError)."""
    from services.protocols.test_catalog import CATEGORY_FOOD

    assert reception_save.CATEGORY_FOOD is CATEGORY_FOOD


def _request(*, analyst_id: int = 2, protocol_no: str = "1254") -> TestRequestData:
    return TestRequestData(
        customer=Customer(
            customer_name="Om Enterprises",
            address="",
            contact_person="",
            contact_number="",
            email="",
            gst_number="",
        ),
        lab_code="SLS/26/1002",
        samples=[
            SampleRow(
                sr_no=1,
                sample_name="Jaggery",
                sample_code="SLS/26/1002/01",
                test_keys=["moisture"],
                assigned_analyst_id=analyst_id,
                protocol_no=protocol_no,
            )
        ],
    )


def test_matching_review_fingerprint_allows_save():
    current = form_fingerprint(_request())
    assert save_preview_is_current(current, current) is True


def test_stale_review_fingerprint_blocks_save():
    current = form_fingerprint(_request())
    assert save_preview_is_current(None, current) is False
    assert save_preview_is_current("stale-review", current) is False


def test_form_fingerprint_changes_when_analyst_or_protocol_changes():
    base = form_fingerprint(_request())
    assert form_fingerprint(_request(analyst_id=3)) != base
    assert form_fingerprint(_request(protocol_no="1255")) != base
