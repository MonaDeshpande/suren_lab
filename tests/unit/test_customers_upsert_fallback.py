"""Unit tests for customer GST upsert fallback (no database)."""

from __future__ import annotations

from unittest.mock import MagicMock

import psycopg2

from services.customers import _upsert_customer_by_gst


class TestUpsertCustomerByGstFallback:
    def test_on_conflict_index_mismatch_falls_back_to_update(self):
        cur = MagicMock()
        row = (42, "Acme", "Addr", "CP", "999", "a@b.com", "27AAAAA0000A1Z5")
        cur.execute.side_effect = [
            psycopg2.Error(
                "there is no unique or exclusion constraint matching the ON CONFLICT specification"
            ),
            None,
            None,
        ]
        cur.fetchone.side_effect = [(42,), row]

        values = ("Acme", "Addr", "CP", "999", "a@b.com", "27AAAAA0000A1Z5")
        out = _upsert_customer_by_gst(cur, values, "27AAAAA0000A1Z5")

        assert out == row
        assert cur.execute.call_count == 3
