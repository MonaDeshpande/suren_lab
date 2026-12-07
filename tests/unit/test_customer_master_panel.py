"""Unit tests for customer master helpers (no Streamlit render)."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from services.customers import ContactPerson, Customer
from ui.components import (
    apply_customer_to_session,
    customer_picker_option_label,
    read_customer_from_session,
)
from ui.customer_master_panel import (
    NEW_CUSTOMER_CHOICE,
    _validate_customer_for_save,
    assign_save_customer_id,
    clear_loaded_customer_for_new_entry,
    resolve_customer_master_edit,
)


class TestReadCustomerFromSession:
    @pytest.fixture
    def session_state(self):
        state = {
            "ctr_contact_count": 2,
            "f_customer_name": "Acme Foods",
            "f_address": "123 Main St",
            "f_contact_number": "9876543210",
            "f_gst_number": "27AAAAA0000A1Z5",
            "ctr_c1_name": "Jane Doe",
            "ctr_c1_email": "jane@acme.com",
            "ctr_c2_name": "John Smith",
            "ctr_c2_email": "john@acme.com",
            "_prefill_customer_key": 42,
        }
        with patch("ui.components.st") as mock_st:
            mock_st.session_state = state
            yield state

    def test_builds_customer_from_widget_keys(self, session_state):
        customer = read_customer_from_session(contact_count=2)
        assert customer.id == 42
        assert customer.customer_name == "Acme Foods"
        assert customer.address == "123 Main St"
        assert customer.contact_number == "9876543210"
        assert customer.gst_number == "27AAAAA0000A1Z5"
        assert customer.contact_person == "Jane Doe"
        assert customer.email == "jane@acme.com"
        assert len(customer.contacts) == 2
        assert customer.contacts[0].contact_name == "Jane Doe"
        assert customer.contacts[1].contact_name == "John Smith"

    def test_apply_customer_round_trip(self, session_state):
        original = Customer(
            id=7,
            customer_name="NutriHealth",
            address="Plot 5",
            contact_person="Priya",
            contact_number="9000000001",
            email="priya@nutri.com",
            gst_number="29BBBBB1111B1Z6",
            contacts=[
                ContactPerson(position=1, contact_name="Priya", email="priya@nutri.com"),
            ],
        )
        apply_customer_to_session(original)
        restored = read_customer_from_session()
        assert restored.customer_name == "NutriHealth"
        assert restored.gst_number == "29BBBBB1111B1Z6"
        assert restored.contacts[0].contact_name == "Priya"


class TestValidateCustomerForSave:
    def _minimal_customer(self, **overrides) -> Customer:
        base = Customer(
            customer_name="Test Co",
            address="Addr",
            contact_number="9999999999",
            contact_person="Alice",
            email="alice@test.com",
            gst_number="",
            contacts=[ContactPerson(position=1, contact_name="Alice", email="alice@test.com")],
        )
        for key, value in overrides.items():
            setattr(base, key, value)
        return base

    def test_valid_customer_no_errors(self):
        assert _validate_customer_for_save(self._minimal_customer()) == []

    def test_missing_name(self):
        errors = _validate_customer_for_save(
            self._minimal_customer(customer_name="  ")
        )
        assert any("name" in e.lower() for e in errors)

    def test_missing_contact_name(self):
        errors = _validate_customer_for_save(
            self._minimal_customer(
                contact_person="",
                email="",
                contacts=[ContactPerson(position=1, contact_name="", email="")],
            )
        )
        assert any("contact 1" in e.lower() for e in errors)


def _customer(customer_id: int, name: str = "Acme Foods") -> Customer:
    return Customer(
        id=customer_id,
        customer_name=name,
        address="123 Main St",
        contact_number="9876543210",
        contact_person="Jitendra",
        email="",
        gst_number="",
    )


class TestCreateVsEdit:
    def test_loaded_customer_is_an_edit(self):
        loaded = _customer(7)
        record, editing = resolve_customer_master_edit(
            creating_new=False,
            gst_customer=None,
            loaded_customer=loaded,
        )
        assert editing is True
        assert record is loaded

    def test_gst_match_is_an_edit_even_on_new_customer(self):
        match = _customer(3, name="GST Co")
        record, editing = resolve_customer_master_edit(
            creating_new=True,
            gst_customer=match,
            loaded_customer=None,
        )
        assert editing is True
        assert record is match

    def test_new_customer_ignores_stale_prefill(self):
        record, editing = resolve_customer_master_edit(
            creating_new=True,
            gst_customer=None,
            loaded_customer=None,
        )
        assert editing is False
        assert record is None

    def test_new_choice_clears_loaded_id_once(self):
        state = {
            "cust_master_customer_id": 42,
            "_prefill_customer_key": 42,
            "f_customer_name": "Jitendra",
            "f_contact_number": "9876543214",
            "ctr_c1_name": "Jitendra",
        }
        assert clear_loaded_customer_for_new_entry(state, creating_new=True) is True
        assert "cust_master_customer_id" not in state
        assert state["f_customer_name"] == ""
        assert state["_prefill_customer_key"] == "new"

        state["f_customer_name"] = "Fresh Customer"
        assert clear_loaded_customer_for_new_entry(state, creating_new=True) is False
        assert state["f_customer_name"] == "Fresh Customer"

    def test_selecting_existing_customer_keeps_loaded_id(self):
        state = {"cust_master_customer_id": 42, "f_customer_name": "Acme"}
        assert (
            clear_loaded_customer_for_new_entry(state, creating_new=False) is False
        )
        assert state["cust_master_customer_id"] == 42
        assert state["f_customer_name"] == "Acme"

    def test_create_save_drops_stale_id(self):
        customer = _customer(42)
        assign_save_customer_id(customer, None)
        assert customer.id is None

    def test_update_save_uses_matched_row(self):
        customer = _customer(99)
        matched = _customer(7)
        assign_save_customer_id(customer, matched)
        assert customer.id == 7

    def test_picker_label_matches_new_customer_constant(self):
        assert NEW_CUSTOMER_CHOICE == "— New customer —"
        label = customer_picker_option_label(_customer(7, name="Acme"))
        assert label == "Acme  |  GST:   (#7)"
