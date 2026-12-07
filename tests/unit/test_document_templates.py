"""Unit tests for client template path resolution."""

from __future__ import annotations

from services.document_templates import (
    CTR_FORM_BODY_PATH,
    CTR_LETTERHEAD_PATH,
    CTR_TEMPLATE_PATH,
    FOOD_FINAL_REPORT_TEMPLATE_PATH,
    FOOD_REPORT_WITHOUT_LOGO_PATH,
    FOOD_REPORT_WITH_LOGO_PATH,
    final_report_template_path,
)


def test_final_report_with_logo_uses_primary_template():
    path = final_report_template_path("food", with_logo=True)
    if FOOD_FINAL_REPORT_TEMPLATE_PATH.exists():
        assert path == FOOD_FINAL_REPORT_TEMPLATE_PATH
    else:
        assert path == FOOD_REPORT_WITH_LOGO_PATH


def test_final_report_without_logo_uses_no_logo_file_when_present():
    path = final_report_template_path("food", with_logo=False)
    if FOOD_FINAL_REPORT_TEMPLATE_PATH.exists():
        assert path == FOOD_FINAL_REPORT_TEMPLATE_PATH
    elif FOOD_REPORT_WITHOUT_LOGO_PATH.exists():
        assert path == FOOD_REPORT_WITHOUT_LOGO_PATH
    else:
        assert path == FOOD_REPORT_WITH_LOGO_PATH


def test_ctr_template_path_under_reference():
    assert CTR_FORM_BODY_PATH.name == "Customer Test Request form LLP.docx"
    assert CTR_LETTERHEAD_PATH.name == "CTR_template.docx"
    assert CTR_TEMPLATE_PATH == CTR_FORM_BODY_PATH
    assert CTR_FORM_BODY_PATH.parent.name == "reference"
