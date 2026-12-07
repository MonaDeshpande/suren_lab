"""
Full app-service document bundle per category (CTR + protocol + final report).

Runs with run_tests.bat (`@pytest.mark.app_preview`). Requires PostgreSQL + Word/LibreOffice.

Artifacts: tests/output_preview/app_flow/{food,water,micro}/...
"""

from __future__ import annotations

import json

import pytest

from tests.conftest import cleanup_stale_app_flow_requests, cleanup_test_data
from tests.integration.app_flow_helpers import (
    expected_test_key_count,
    run_app_flow_for_category,
)
from tests.integration.dummy_document_helpers import assert_db_clean_for_gst

pytestmark = pytest.mark.integration

_DOC_KINDS = ("ctr", "protocol", "final_report")


def _assert_category_bundle(category: str, result: dict) -> list[str]:
    written: list[str] = []
    for kind in _DOC_KINDS:
        docx_path, pdf_path = result[kind]
        assert docx_path.exists() and docx_path.stat().st_size > 1000
        assert pdf_path.exists() and pdf_path.read_bytes()[:4] == b"%PDF"
        written.append(str(docx_path))
        written.append(str(pdf_path))
        print(f"\n[{category}] {kind}:\n  {docx_path}\n  {pdf_path}")

    manifest_path = result["manifest"]
    assert manifest_path.exists()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["category"] == category
    assert len(manifest.get("files") or {}) == 3
    for kind in _DOC_KINDS:
        assert kind in manifest["files"]
        assert manifest["files"][kind]["docx"]
        assert manifest["files"][kind]["pdf"]
    assert manifest["test_key_count"] == expected_test_key_count(category)
    assert len(manifest.get("test_keys") or []) == expected_test_key_count(category)

    base = manifest_path.parent
    for kind in _DOC_KINDS:
        latest_pdf = base / f"{category}_{kind}_latest.pdf"
        latest_docx = base / f"{category}_{kind}_latest.docx"
        assert latest_pdf.exists() and latest_pdf.stat().st_size > 1000
        assert latest_docx.exists() and latest_docx.stat().st_size > 1000
        written.append(str(latest_pdf))
        written.append(str(latest_docx))

    print(f"\n[{category}] manifest: {manifest_path}")
    return written


@pytest.mark.app_preview
def test_complete_document_preview_bundle_all_categories(
    require_db,
    qa_analyst_pair,
    db_test_gst,
):
    """
    One integration pass: CTR + protocol + final report for food, water, and micro.

    Writes under tests/output_preview/app_flow/{category}/...
    """
    chem, micro = qa_analyst_pair
    cleanup_test_data(gst=db_test_gst)
    cleanup_stale_app_flow_requests()
    written: list[str] = []
    try:
        for category in ("food", "water", "micro"):
            result = run_app_flow_for_category(
                db_test_gst,
                category,
                chem.id,
                micro.id,
            )
            written.extend(_assert_category_bundle(category, result))
    finally:
        cleanup_test_data(gst=db_test_gst)
    assert len(written) >= 30
    assert_db_clean_for_gst(db_test_gst)


@pytest.mark.app_preview
@pytest.mark.parametrize("category", ["food", "water", "micro"])
def test_app_flow_generates_ctr_protocol_final_report_and_wipes(
    require_db,
    qa_analyst_pair,
    db_test_gst,
    category: str,
):
    chem, micro = qa_analyst_pair
    try:
        result = run_app_flow_for_category(
            db_test_gst,
            category,
            chem.id,
            micro.id,
        )
        _assert_category_bundle(category, result)
    finally:
        cleanup_test_data(gst=db_test_gst)
    assert_db_clean_for_gst(db_test_gst)
