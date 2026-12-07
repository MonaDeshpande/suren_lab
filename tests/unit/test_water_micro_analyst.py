"""Unit tests for water dual-analyst assignment and test scoping."""

from __future__ import annotations

from services.protocols.test_catalog import (
    WATER_MICRO_TEST_KEYS,
    WATER_TEST_KEYS,
    test_unsaved_display_name as unsaved_display_name,
)
from services.protocol_store import TestResultRow
from services.samples import (
    SampleRecord,
    results_for_analyst_role,
    water_analyst_test_keys,
    water_protocol_includes_micro,
)


def _water_sample(**overrides) -> SampleRecord:
    import json

    base = dict(
        id=1,
        request_id=1,
        sample_code="SLS-260801-0001",
        sr_no=1,
        sample_name="Potable Water",
        batch_code="",
        quantity="1 L",
        parameters="",
        tests_to_perform="",
        status="pending",
        analyst_remarks="",
        created_at=None,
        expires_at=None,
        category="water",
        tests_json=json.dumps(WATER_TEST_KEYS + WATER_MICRO_TEST_KEYS),
        assigned_analyst_id=10,
        assigned_micro_analyst_id=20,
    )
    base.update(overrides)
    return SampleRecord(**base)


class TestWaterAnalystTestKeys:
    def test_chemical_analyst_gets_chemical_only(self):
        sample = _water_sample()
        keys = water_analyst_test_keys(sample, 10)
        assert keys == WATER_TEST_KEYS

    def test_micro_analyst_gets_micro_only(self):
        sample = _water_sample()
        keys = water_analyst_test_keys(sample, 20)
        assert keys == WATER_MICRO_TEST_KEYS

    def test_admin_like_sees_all(self):
        sample = _water_sample()
        keys = water_analyst_test_keys(sample, 99, is_admin_like=True)
        assert set(keys) == set(WATER_TEST_KEYS + WATER_MICRO_TEST_KEYS)

    def test_unassigned_analyst_gets_empty(self):
        sample = _water_sample()
        assert water_analyst_test_keys(sample, 99) == []

    def test_chemical_assignee_with_reception_excludes_micro(self):
        sample = _water_sample()
        keys = water_analyst_test_keys(sample, 10, is_admin_like=True)
        assert keys == WATER_TEST_KEYS
        assert "water_total_coliform" not in keys
        assert "water_e_coli" not in keys

    def test_micro_assignee_with_reception_gets_only_micro(self):
        keys = water_analyst_test_keys(_water_sample(), 20, is_admin_like=True)
        assert keys == WATER_MICRO_TEST_KEYS

    def test_chemical_pending_check_omits_coliform_and_e_coli(self):
        sample = _water_sample()
        role_keys = water_analyst_test_keys(sample, 10, is_admin_like=True)
        pending = [unsaved_display_name(k) for k in role_keys]
        blob = " ".join(pending).lower()
        assert "coliform" not in blob
        assert "e. coli" not in blob
        assert water_protocol_includes_micro(role_keys) is False
        micro_keys = water_analyst_test_keys(sample, 20, is_admin_like=True)
        assert water_protocol_includes_micro(micro_keys) is True
        assert water_protocol_includes_micro(None) is True


def _saved(key: str, name: str) -> TestResultRow:
    return TestResultRow(
        test_key=key,
        test_name=name,
        method="",
        unit="",
        inputs={},
        result_value="1",
        result_numeric=1.0,
    )


class TestResultsForAnalystRole:
    def test_micro_role_keeps_only_coliform_and_e_coli(self):
        rows = [
            _saved("ph", "pH"),
            _saved("tds", "TDS"),
            _saved("water_total_coliform", "Total Coliform"),
            _saved("water_e_coli", "E. coli"),
        ]
        sample = _water_sample()
        visible = results_for_analyst_role(
            rows,
            water_analyst_test_keys(sample, 20),
        )
        assert [row.test_key for row in visible] == [
            "water_total_coliform",
            "water_e_coli",
        ]

    def test_chemical_role_drops_micro_rows(self):
        rows = [
            _saved("ph", "pH"),
            _saved("water_total_coliform", "Total Coliform"),
            _saved("water_e_coli", "E. coli"),
        ]
        visible = results_for_analyst_role(
            rows,
            water_analyst_test_keys(_water_sample(), 10),
        )
        assert [row.test_key for row in visible] == ["ph"]

    def test_unsplit_login_keeps_every_row(self):
        rows = [
            _saved("ph", "pH"),
            _saved("water_e_coli", "E. coli"),
        ]
        assert results_for_analyst_role(rows, None) == rows
