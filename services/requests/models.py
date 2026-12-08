"""
services/requests.py
--------------------
Save a full Customer Test Request (header + sample rows) after the form is submitted.

Flow:
  1. Upsert permanent customer (see customers.py)
  2. Insert one test_requests row
  3. Insert request_samples rows with reception-entered sample_code (50-day expiry)
"""
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import date
from typing import Optional
import json
from db.connection import get_db
from services.audit import actor_display_name, document_actor_display_name, log_from_user
from services.customers import (
    Customer,
    customer_from_request_snapshot,
    get_customer_by_id,
    gst_ready_for_lookup,
    request_snapshot_sql_values,
    upsert_customer,
)
from services.samples import (
    REPORT_FORMAT_BOTH,
    REPORT_FORMAT_WITHOUT_LOGO,
    REPORT_FORMAT_WITH_LOGO,
    REPORT_FORMATS,
    allocate_sample_code,
    derive_sample_code,
    is_valid_sample_code_format,
    normalize_report_format,
    normalize_sample_code,
)
from services.users import (
    analyst_full_name,
    assert_valid_analyst_assignee,
    list_active_analysts,
)
from services.versions import request_snapshot, save_version, validate_edit_reason
from services.protocols.test_catalog import (
    CATEGORY_FOOD,
    CATEGORY_MICRO,
    CATEGORY_WATER,
    TEST_CATALOG,
    filter_keys_for_category,
    food_intake_catalog_keys,
    get_test,
    normalize_category,
    tests_for_category,
)
from services.test_packages import (
    ctr_parameters_label_for_sample,
    is_other_parameters_label,
    normalize_package_type,
    package_display_label,
    package_type_label,
    parameters_label_to_package_type,
    resolve_package_for_product,
    upsert_food_product_defaults,
)
from services.protocol_store import sync_reception_protocol_header
from services.test_packages import _merge_test_key_lists
@dataclass
class SampleRow:
    """One line in the 'Sample Description & tests to be performed' table."""

    sr_no: int
    sample_name: str = ""
    batch_code: str = ""
    quantity: str = ""
    parameters: str = ""  # joined display names for CTR PDF
    test_keys: list[str] = field(default_factory=list)  # shared catalog keys
    category: str = "food"  # food | water | cattle_feed_fertilizer

    # Populated after save / load
    sample_code: str = ""
    id: Optional[int] = None
    status: str = "pending"
    assigned_analyst_id: Optional[int] = None
    assigned_analyst_name: str = ""
    assigned_micro_analyst_id: Optional[int] = None
    assigned_micro_analyst_name: str = ""
    protocol_no: str = ""
    report_format: str = REPORT_FORMAT_WITH_LOGO
    tests_with_logo: list[str] = field(default_factory=list)
    tests_without_logo: list[str] = field(default_factory=list)
    tests_inactive: list[str] = field(default_factory=list)
    package_purge_keys: list[str] = field(default_factory=list)
    package_cleared: bool = False
    package_id: Optional[int] = None
    package_version_no: Optional[int] = None
    package_type: Optional[str] = None
    parameters_select: str = ""  # UI selectbox value (FSSAI / Other / …); not stored in DB
    appearance: str = ""  # Reception appearance; written to sample_protocols on save
    mfg_date: Optional[date] = None
    best_before: Optional[date] = None
    sampling_date: Optional[date] = None
    sampling_location: str = ""
    sampling_method: str = ""
    sample_drawn_by: str = ""

    # Per-sample test request details (override request-level when set)
    storage_temperature: str = ""
    sampling_by_lab: Optional[bool] = None
    decision_rule: Optional[bool] = None
    service_type: str = ""
    delivery_mode: str = ""
    test_method_spec: str = ""

    # Sample verification checklist (per sample, printed on last CTR page(s))
    verify_review_date: Optional[date] = None
    verify_lab_code: str = ""
    verify_sample_code: str = ""
    verify_sample_condition: str = ""
    verify_qty_checked: Optional[bool] = None
    verify_chemical_available: Optional[bool] = None
    verify_methods_available: Optional[bool] = None
    verify_methods_informed: Optional[bool] = None
    verify_tat_informed: Optional[bool] = None
    verify_ready_to_issue: Optional[bool] = None
    verify_conformity_statement: Optional[bool] = None

    # Method chosen for each catalog test on this sample (blank allowed).
    chosen_methods: dict[str, str] = field(default_factory=dict)
    # Parameter name printed in front of each test on this sample (blank allowed).
    chosen_parameters: dict[str, str] = field(default_factory=dict)
    # Optional remark for this sample and test only. Not a product default.
    chosen_remarks: dict[str, str] = field(default_factory=dict)
    # Named tests not in the built-in or customized catalog yet.
    named_pending_tests: list[dict] = field(default_factory=list)

    def is_empty(self) -> bool:
        """True when the user left this sample row blank."""
        if normalize_category(self.category) == CATEGORY_FOOD:
            return not any(
                [
                    (self.sample_name or "").strip(),
                    (self.quantity or "").strip(),
                ]
            )
        return not any(
            [
                (self.sample_name or "").strip(),
                (self.quantity or "").strip(),
                (self.parameters or "").strip(),
                list(self.test_keys or []),
            ]
        )
def ctr_parameters_display(sample: SampleRow) -> str:
    """Short Parameters text for printed CTR (not the full stored parameters string)."""
    cat = normalize_category(sample.category)
    if cat == CATEGORY_FOOD:
        return ctr_parameters_label_for_sample(
            parameters=sample.parameters,
            package_type=None,
        )
    if cat == CATEGORY_WATER:
        return (sample.parameters or "").strip()
    if cat == CATEGORY_MICRO:
        return ""
    return (sample.parameters or "").strip()
def _verification_tuple(sample: SampleRow) -> tuple:
    """DB bind values for verification checklist columns."""
    return (
        sample.verify_review_date,
        (sample.verify_lab_code or "").strip() or None,
        (sample.verify_sample_code or "").strip() or None,
        (sample.verify_sample_condition or "").strip() or None,
        sample.verify_qty_checked,
        sample.verify_chemical_available,
        sample.verify_methods_available,
        sample.verify_methods_informed,
        sample.verify_tat_informed,
        sample.verify_ready_to_issue,
        sample.verify_conformity_statement,
    )
def _sample_intake_meta_tuple(sample: SampleRow) -> tuple:
    """DB bind values for reception sample-detail columns."""
    return (
        sample.mfg_date,
        sample.best_before,
        sample.sampling_date,
        (sample.sampling_location or "").strip() or None,
        (sample.sampling_method or "").strip() or None,
        (sample.sample_drawn_by or "").strip() or None,
    )
def _sample_request_details_tuple(sample: SampleRow) -> tuple:
    """DB bind values for per-sample request detail columns."""
    return (
        (sample.storage_temperature or "").strip() or None,
        sample.sampling_by_lab,
        sample.decision_rule,
        (sample.service_type or "").strip() or None,
        (sample.delivery_mode or "").strip() or None,
        (sample.test_method_spec or "").strip() or None,
    )
def effective_sample_request_details(
    sample: SampleRow,
    request: TestRequestData,
) -> dict[str, object]:
    """Resolve per-sample CTR fields with request-level fallback."""
    return {
        "storage_temperature": (sample.storage_temperature or request.storage_temperature or "").strip(),
        "sampling_by_lab": (
            sample.sampling_by_lab
            if sample.sampling_by_lab is not None
            else request.sampling_by_lab
        ),
        "decision_rule": (
            sample.decision_rule
            if sample.decision_rule is not None
            else request.decision_rule
        ),
        "service_type": (sample.service_type or request.service_type or "").strip(),
        "delivery_mode": (sample.delivery_mode or request.delivery_mode or "").strip(),
        "test_method_spec": (sample.test_method_spec or request.test_method_spec or "").strip(),
    }
def sync_verify_sample_code(
    derived_code: str,
    *,
    session: dict | None = None,
    sr_no: int,
    overwrite: bool = False,
) -> str:
    """Auto-fill verification sample code from derived registration code."""
    key = f"verify_sample_code_{sr_no}"
    code = (derived_code or "").strip()
    if session is not None:
        existing = str(session.get(key) or "").strip()
        if code and (overwrite or not existing):
            session[key] = code
        return str(session.get(key) or code)
    return code
def request_lab_code_for_verification(lab_code: str) -> str:
    """CTR checklist lab code — same base code for every sample on the request."""
    from services.samples import normalize_lab_code

    return normalize_lab_code(lab_code)
@dataclass
class TestRequestData:
    """
    Complete payload collected from the Streamlit form.

    Permanent customer fields live on `customer`.
    Everything else is request-specific.
    """

    customer: Customer

    request_date: Optional[date] = None
    lab_code: str = ""

    number_of_samples: Optional[int] = None
    sampling_by_lab: Optional[bool] = None  # Yes / No / unset
    storage_temperature: str = ""
    test_method_spec: str = ""
    decision_rule: Optional[bool] = None  # Yes / No / unset
    service_type: str = ""  # Urgent | Regular | ""
    delivery_mode: str = ""  # Collect | Courier | Email/Whatsapp
    payment_details: str = ""
    sample_description: str = ""

    samples: list[SampleRow] = field(default_factory=list)

    # Filled after save
    request_id: Optional[int] = None
STORAGE_TEMPERATURE_OTHER = "Other"
STORAGE_TEMPERATURE_OPTIONS = [
    "2°C to 8°C",
    "4°C",
    "Room Temp",
    STORAGE_TEMPERATURE_OTHER,
]
_CANONICAL_STORAGE_TEMPERATURES = frozenset(
    opt for opt in STORAGE_TEMPERATURE_OPTIONS if opt != STORAGE_TEMPERATURE_OTHER
)
