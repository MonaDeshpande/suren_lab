"""Unit tests for Reception intake helpers (tab change, package gate)."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from services.protocols.test_catalog import CATEGORY_FOOD, CATEGORY_WATER
from ui.components import (
    INTAKE_PACKAGE_APPLY_STACK_KEY,
    RECEPTION_MODE_EDIT,
    RECEPTION_MODE_NEW,
    RECEPTION_MODE_PACKAGES,
    RECEPTION_TAB_CUSTOMERS,
    RECEPTION_TAB_EDIT,
    RECEPTION_TAB_NEW,
    RECEPTION_TAB_PARAMETERS,
    RECEPTION_TAB_REGISTRATION,
    RECEPTION_TABS,
    apply_reception_workspace_selection,
    food_intake_packages_ready,
    handle_reception_mode_change,
    mark_reception_tab,
    should_clear_ctr_form_on_mode_change,
)


class TestShouldClearCtrFormOnModeChange:
    def test_new_to_packages_does_not_clear(self):
        assert (
            should_clear_ctr_form_on_mode_change(
                RECEPTION_MODE_NEW, RECEPTION_MODE_PACKAGES
            )
            is False
        )

    def test_packages_to_new_does_not_clear(self):
        assert (
            should_clear_ctr_form_on_mode_change(
                RECEPTION_MODE_PACKAGES, RECEPTION_MODE_NEW
            )
            is False
        )

    def test_new_to_edit_clears(self):
        assert (
            should_clear_ctr_form_on_mode_change(
                RECEPTION_MODE_NEW, RECEPTION_MODE_EDIT
            )
            is True
        )

    def test_edit_to_new_clears(self):
        assert (
            should_clear_ctr_form_on_mode_change(
                RECEPTION_MODE_EDIT, RECEPTION_MODE_NEW
            )
            is True
        )

    def test_packages_to_edit_does_not_clear(self):
        assert (
            should_clear_ctr_form_on_mode_change(
                RECEPTION_MODE_PACKAGES, RECEPTION_MODE_EDIT
            )
            is False
        )

    def test_customers_tab_does_not_clear_intake(self):
        assert (
            should_clear_ctr_form_on_mode_change(
                RECEPTION_TAB_NEW, RECEPTION_TAB_CUSTOMERS
            )
            is False
        )
        assert (
            should_clear_ctr_form_on_mode_change(
                RECEPTION_TAB_CUSTOMERS, RECEPTION_TAB_NEW
            )
            is False
        )


class TestReceptionTabs:
    def test_five_tab_labels(self):
        assert len(RECEPTION_TABS) == 5
        assert RECEPTION_TAB_REGISTRATION in RECEPTION_TABS
        assert RECEPTION_TAB_PARAMETERS == "Method of analysis"
        assert RECEPTION_TAB_PARAMETERS in RECEPTION_TABS
        assert RECEPTION_TAB_CUSTOMERS in RECEPTION_TABS
        assert RECEPTION_TAB_NEW in RECEPTION_TABS
        assert RECEPTION_TAB_EDIT in RECEPTION_TABS

    def test_legacy_mode_aliases_match_tabs(self):
        assert RECEPTION_MODE_PACKAGES == RECEPTION_TAB_REGISTRATION
        assert RECEPTION_MODE_NEW == RECEPTION_TAB_NEW
        assert RECEPTION_MODE_EDIT == RECEPTION_TAB_EDIT


class TestHandleReceptionModeChange:
    @pytest.fixture
    def session_state(self):
        state = {
            "reception_mode": RECEPTION_MODE_NEW,
            "_reception_mode_last": RECEPTION_MODE_NEW,
        }
        with patch("ui.components.st") as mock_st:
            mock_st.session_state = state
            yield state, mock_st

    def test_switching_to_packages_preserves_form(self, session_state):
        state, _mock_st = session_state
        state["reception_mode"] = RECEPTION_MODE_PACKAGES
        state["_reception_mode_last"] = RECEPTION_MODE_NEW

        with patch("ui.components.clear_ctr_form_state") as clear_mock:
            handle_reception_mode_change()

        clear_mock.assert_not_called()
        assert state["_reception_mode_last"] == RECEPTION_MODE_PACKAGES

    def test_switching_new_to_edit_clears_form(self, session_state):
        state, _mock_st = session_state
        state["reception_mode"] = RECEPTION_MODE_EDIT
        state["_reception_mode_last"] = RECEPTION_MODE_NEW

        with patch("ui.components.clear_ctr_form_state") as clear_mock:
            handle_reception_mode_change()

        clear_mock.assert_called_once()
        assert state["_reception_mode_last"] == RECEPTION_MODE_EDIT


class TestMarkReceptionTab:
    @pytest.fixture
    def session_state(self):
        state = {
            "_reception_tab_last": RECEPTION_TAB_NEW,
            "_reception_mode_last": RECEPTION_TAB_NEW,
        }
        with patch("ui.components.st") as mock_st:
            mock_st.session_state = state
            yield state

    def test_switching_to_customers_preserves_form(self, session_state):
        with patch("ui.components.clear_ctr_form_state") as clear_mock:
            mark_reception_tab(RECEPTION_TAB_CUSTOMERS)
        clear_mock.assert_not_called()
        assert session_state["reception_tab"] == RECEPTION_TAB_CUSTOMERS

    def test_switching_new_to_edit_clears_form(self, session_state):
        with patch("ui.components.clear_ctr_form_state") as clear_mock:
            mark_reception_tab(RECEPTION_TAB_EDIT)
        clear_mock.assert_called_once()
        assert session_state["_reception_tab_last"] == RECEPTION_TAB_EDIT


class TestApplyReceptionWorkspaceSelection:
    @pytest.fixture
    def session_state(self):
        state = {
            "_reception_tab_last": RECEPTION_TAB_NEW,
            "_reception_mode_last": RECEPTION_TAB_NEW,
            INTAKE_PACKAGE_APPLY_STACK_KEY: [1, 2],
        }
        with patch("ui.components.st") as mock_st:
            mock_st.session_state = state
            yield state

    def test_staying_on_new_does_not_clear_stack(self, session_state):
        with patch("ui.components.clear_ctr_form_state") as clear_mock:
            apply_reception_workspace_selection(RECEPTION_TAB_NEW)
        clear_mock.assert_not_called()
        assert session_state[INTAKE_PACKAGE_APPLY_STACK_KEY] == [1, 2]

    def test_new_to_edit_clears_once_not_sequential_tab_marks(self, session_state):
        """Production calls apply_reception_workspace once per rerun (not st.tabs)."""
        with patch("ui.components.clear_ctr_form_state") as clear_mock:
            apply_reception_workspace_selection(RECEPTION_TAB_EDIT)
        clear_mock.assert_called_once()
        assert session_state["_reception_tab_last"] == RECEPTION_TAB_EDIT

    def test_apply_stack_survives_customers_then_new(self, session_state):
        with patch("ui.components.clear_ctr_form_state") as clear_mock:
            mark_reception_tab(RECEPTION_TAB_CUSTOMERS)
            mark_reception_tab(RECEPTION_TAB_NEW)
        clear_mock.assert_not_called()
        assert session_state[INTAKE_PACKAGE_APPLY_STACK_KEY] == [1, 2]


class TestFoodIntakePackagesReady:
    def test_non_food_always_ready(self):
        ready, blocked = food_intake_packages_ready(
            [{"Sr. No": 1, "Name of sample": "Tap water"}],
            CATEGORY_WATER,
        )
        assert ready is True
        assert blocked == []

    def test_no_named_rows_not_ready(self):
        ready, blocked = food_intake_packages_ready(
            [{"Sr. No": 1, "Name of sample": ""}],
            CATEGORY_FOOD,
        )
        assert ready is False
        assert blocked == ["Enter at least one sample product name in the table below"]

    def test_named_food_row_ready_without_admin_package(self):
        ready, blocked = food_intake_packages_ready(
            [{"Sr. No": 1, "Name of sample": "Jaggery"}],
            CATEGORY_FOOD,
        )
        assert ready is True
        assert blocked == []

    def test_named_food_row_ready_even_if_describe_not_defined(self, monkeypatch):
        monkeypatch.setattr(
            "services.test_packages.describe_sample_package_for_product",
            lambda name, **kw: {"status": "not_defined"},
        )
        ready, blocked = food_intake_packages_ready(
            [{"Sr. No": 1, "Name of sample": "Jaggery"}],
            CATEGORY_FOOD,
        )
        assert ready is True
        assert blocked == []


class TestIntakeTestLabelScopes:
    def test_separate_wl_and_nwl_option_lists(self):
        from types import SimpleNamespace

        from ui.components import _intake_test_label_options

        resolved = SimpleNamespace(
            test_keys_with_logo=["moisture", "total_ash"],
            test_keys_without_logo=["appearance"],
            test_keys=["moisture", "total_ash", "appearance"],
        )
        wl_labels, wl_map = _intake_test_label_options(list(resolved.test_keys_with_logo))
        nwl_labels, nwl_map = _intake_test_label_options(
            list(resolved.test_keys_without_logo)
        )
        assert len(wl_labels) == 2
        assert len(nwl_labels) == 1
        assert wl_map[wl_labels[0]] in resolved.test_keys_with_logo
        assert nwl_map[nwl_labels[0]] in resolved.test_keys_without_logo

    def test_intake_labels_are_the_test_name(self):
        from ui.components.food_package_ui import (
            _intake_test_label_options,
            intake_test_row_label,
        )

        labels, label_map = _intake_test_label_options(["moisture"])
        assert labels == ["Moisture"]
        assert label_map["Moisture"] == "moisture"
        assert intake_test_row_label("Appearance", "Visual observation") == (
            "Appearance — Visual observation"
        )
        assert intake_test_row_label("Carbohydrate", "  ") == "Carbohydrate"


class TestResolvedPackageSavedKeys:
    def test_resolved_saved_keys_are_not_full_catalog(self):
        from services.protocols.test_catalog import food_intake_catalog_keys
        from services.test_packages.models import ResolvedPackage
        from ui.components import _saved_keys_from_resolved

        catalog = food_intake_catalog_keys()
        resolved = ResolvedPackage(
            package_id=1,
            package_version_no=1,
            package_type="fssai",
            sample_product_name="Jaggery",
            test_keys=list(catalog),
            test_keys_with_logo=list(catalog),
            test_keys_without_logo=list(catalog),
            display_label="Jaggery — test package",
            catalog_test_keys_with_logo=list(catalog),
            catalog_test_keys_without_logo=list(catalog),
            saved_test_keys_with_logo=["moisture", "protein"],
            saved_test_keys_without_logo=["total_fat"],
        )
        wl, nwl = _saved_keys_from_resolved(resolved)
        assert wl == ["moisture", "protein"]
        assert nwl == ["total_fat"]
        assert len(wl) < len(catalog)


class _SessionState(dict):
    def get(self, key, default=None):
        return super().get(key, default)

    def pop(self, key, default=None):
        return super().pop(key, default)


def _jaggery_resolved():
    from types import SimpleNamespace

    return SimpleNamespace(
        sample_product_name="Jaggery",
        package_id=4,
        package_version_no=2,
        catalog_test_keys_with_logo=["moisture", "protein"],
        catalog_test_keys_without_logo=["total_fat"],
        saved_test_keys_with_logo=["moisture", "protein"],
        saved_test_keys_without_logo=["total_fat"],
    )


class TestPerSampleTestRemoval:
    def test_remove_drops_key_from_that_sample_only(self):
        from ui.components import apply_pending_sample_test_change

        wl, nwl, removed, changed = apply_pending_sample_test_change(
            ["moisture", "protein"],
            ["total_fat"],
            [],
            pending_remove="protein",
        )
        assert changed is True
        assert wl == ["moisture"]
        assert nwl == ["total_fat"]
        assert removed == [{"key": "protein", "scope": "with_logo"}]

    def test_restore_puts_the_test_back_on_the_same_list(self):
        from ui.components import apply_pending_sample_test_change

        wl, nwl, removed, changed = apply_pending_sample_test_change(
            ["moisture"],
            ["total_fat"],
            [{"key": "protein", "scope": "with_logo"}],
            pending_restore="protein",
        )
        assert changed is True
        assert wl == ["moisture", "protein"]
        assert nwl == ["total_fat"]
        assert removed == []

    def test_remove_unknown_key_is_a_noop(self):
        from ui.components import apply_pending_sample_test_change

        wl, nwl, removed, changed = apply_pending_sample_test_change(
            ["moisture"],
            [],
            [],
            pending_remove="protein",
        )
        assert changed is False
        assert wl == ["moisture"]
        assert removed == []

    def test_queued_remove_updates_labels_before_widgets(self):
        from ui import components as ui_components

        resolved = _jaggery_resolved()
        state = _SessionState(
            {
                "intake_pending_remove_3": "protein",
                "intake_wl_keys_3": ["moisture", "protein"],
                "intake_nwl_keys_3": ["total_fat"],
                "intake_wl_labels_3": ["stale"],
                "intake_nwl_labels_3": ["stale"],
                "intake_inactive_keys_3": ["protein"],
            }
        )
        _, wl_map = ui_components._intake_test_label_options(
            ["moisture", "protein"]
        )
        _, nwl_map = ui_components._intake_test_label_options(["total_fat"])
        with patch.object(ui_components.st, "session_state", state):
            ui_components._apply_queued_sample_test_edits(3, resolved, wl_map, nwl_map)
        assert state["intake_wl_keys_3"] == ["moisture"]
        assert state["intake_nwl_keys_3"] == ["total_fat"]
        assert state["intake_tests_customized_3"] is True
        assert state["intake_resolved_fp_3"] == "Jaggery|4|2"
        assert "intake_pending_remove_3" not in state
        assert state["intake_inactive_keys_3"] == []
        assert all("protein" not in label for label in state["intake_wl_labels_3"])
        assert state["intake_wl_labels_3"] == ["Moisture"]

    def test_queued_package_clear_updates_labels_before_widgets(self):
        from ui import components as ui_components

        resolved = _jaggery_resolved()
        state = _SessionState(
            {
                "intake_pending_clear_package_1": True,
                "intake_row_package_id_1": 4,
                "intake_wl_keys_1": ["moisture", "protein"],
                "intake_nwl_keys_1": ["total_fat"],
                "intake_wl_labels_1": ["stale"],
                "intake_nwl_labels_1": ["stale"],
            }
        )
        _, wl_map = ui_components._intake_test_label_options(
            ["moisture", "protein"]
        )
        _, nwl_map = ui_components._intake_test_label_options(["total_fat"])
        with patch.object(ui_components.st, "session_state", state):
            ui_components._apply_queued_sample_test_edits(
                1,
                resolved,
                wl_map,
                nwl_map,
                package_keys=["moisture", "protein", "total_fat"],
            )
        assert state["intake_wl_keys_1"] == []
        assert state["intake_nwl_keys_1"] == []
        assert state["intake_wl_labels_1"] == []
        assert state["intake_nwl_labels_1"] == []
        assert state["intake_package_cleared_1"] is True
        assert state["intake_tests_customized_1"] is True
        assert "intake_pending_clear_package_1" not in state
        assert "intake_row_package_id_1" not in state
        assert state["intake_package_purge_1"] == [
            "moisture",
            "protein",
            "total_fat",
        ]

    def test_package_clear_keeps_tests_that_are_not_in_the_package(self):
        from ui.components import apply_pending_package_clear

        wl, nwl, purge = apply_pending_package_clear(
            ["moisture", "protein", "added_later"],
            ["total_fat"],
            ["moisture", "total_fat"],
        )
        assert wl == ["protein", "added_later"]
        assert nwl == []
        assert purge == ["moisture", "total_fat"]

    def test_saved_trim_is_not_replaced_by_the_package(self):
        from ui import components as ui_components

        resolved = _jaggery_resolved()
        state = _SessionState()
        with patch.object(ui_components.st, "session_state", state):
            ui_components.mark_saved_intake_test_selection(
                1, resolved, ["moisture"], ["total_fat"]
            )
            state["intake_wl_keys_1"] = ["moisture"]
            state["intake_nwl_keys_1"] = ["total_fat"]
            state["intake_wl_labels_1"] = ["kept-wl"]
            state["intake_nwl_labels_1"] = ["kept-nwl"]
            ui_components._sync_intake_from_resolved(1, resolved)
        assert state["intake_resolved_fp_1"] == "Jaggery|4|2"
        assert state["intake_tests_customized_1"] is True
        assert state["intake_wl_keys_1"] == ["moisture"]
        assert state["intake_wl_labels_1"] == ["kept-wl"]

    def test_overwrite_refills_from_package_and_clears_customized(self):
        from ui import components as ui_components

        resolved = _jaggery_resolved()
        state = _SessionState(
            {
                "intake_tests_customized_1": True,
                "intake_removed_tests_1": [{"key": "protein", "scope": "with_logo"}],
                "intake_wl_keys_1": ["moisture"],
                "intake_pending_remove_1": "moisture",
            }
        )
        with patch.object(ui_components.st, "session_state", state):
            ui_components._sync_intake_from_resolved(1, resolved, overwrite=True)
        assert state["intake_tests_customized_1"] is False
        assert state["intake_removed_tests_1"] == []
        assert "intake_pending_remove_1" not in state
        assert state["intake_wl_keys_1"] == ["moisture", "protein"]
        assert state["intake_nwl_keys_1"] == ["total_fat"]


class TestMergeUnlistedSelection:
    def test_keeps_tests_the_multiselect_cannot_show(self):
        from ui.components import merge_unlisted_selection

        merged = merge_unlisted_selection(
            ["moisture", "volatile_oil_dwb"],
            ["moisture"],
            ["moisture", "protein"],
        )
        assert merged == ["moisture", "volatile_oil_dwb"]

    def test_unchecking_a_listed_test_removes_it(self):
        from ui.components import merge_unlisted_selection

        merged = merge_unlisted_selection(
            ["moisture", "protein"],
            ["moisture"],
            ["moisture", "protein"],
        )
        assert merged == ["moisture"]


class TestUnionPackageTestLists:
    def test_subset_does_not_shrink_package_defaults(self):
        from services.requests import union_package_test_lists

        wl, nwl = union_package_test_lists(
            ["moisture", "protein"],
            ["total_fat"],
            ["moisture"],
            ["total_fat"],
        )
        assert wl == ["moisture", "protein"]
        assert nwl == ["total_fat"]

    def test_new_sample_tests_are_added(self):
        from services.requests import union_package_test_lists

        wl, nwl = union_package_test_lists(
            ["moisture"],
            [],
            ["moisture", "protein"],
            ["total_fat"],
        )
        assert wl == ["moisture", "protein"]
        assert nwl == ["total_fat"]

    def test_moving_a_test_across_lists_does_not_duplicate_it(self):
        from services.requests import union_package_test_lists

        wl, nwl = union_package_test_lists(
            ["protein"],
            [],
            [],
            ["protein"],
        )
        assert wl == ["protein"]
        assert nwl == []


def test_renamed_row_uses_apply_stack_when_pin_is_missing(monkeypatch):
    from types import SimpleNamespace

    from ui import components as ui_components
    from ui.components import INTAKE_PACKAGE_APPLY_STACK_KEY

    pkg = SimpleNamespace(
        id=60,
        is_active=True,
        sample_product_name="Jaggery",
    )

    def _lookup(*_args, **_kwargs):
        raise AssertionError("renamed row must not create a package by the report name")

    monkeypatch.setattr("services.test_packages.get_package", lambda package_id: pkg)
    monkeypatch.setattr(ui_components, "_cached_resolve_package_for_product", _lookup)
    monkeypatch.setattr(
        "services.test_packages.package_to_resolved",
        lambda loaded: SimpleNamespace(
            package_id=loaded.id,
            sample_product_name=loaded.sample_product_name,
        ),
    )
    state = _SessionState({INTAKE_PACKAGE_APPLY_STACK_KEY: [60]})
    with patch.object(ui_components.st, "session_state", state):
        resolved = ui_components._food_resolved_for_row(
            {"Sr. No": 1, "Name of sample": "Jaggery Black"},
            "food",
        )
    assert resolved.package_id == 60
    assert state["intake_row_package_id_1"] == 60


def test_same_package_does_not_replace_selected_tests():
    from types import SimpleNamespace

    from ui import components as ui_components

    resolved = SimpleNamespace(
        sample_product_name="Jaggery",
        package_id=60,
        package_version_no=2,
        catalog_test_keys_with_logo=["moisture"],
        saved_test_keys_with_logo=[],
        catalog_test_keys_without_logo=[],
        saved_test_keys_without_logo=[],
    )
    state = _SessionState(
        {
            "intake_resolved_fp_1": "Jaggery|60|1",
            "intake_wl_keys_1": ["moisture", "total_ash"],
            "intake_nwl_keys_1": [],
            "intake_wl_labels_1": ["keep"],
            "intake_nwl_labels_1": [],
        }
    )
    with patch.object(ui_components.st, "session_state", state):
        ui_components._sync_intake_from_resolved(1, resolved)
    assert state["intake_wl_keys_1"] == ["moisture", "total_ash"]
    assert state["intake_wl_labels_1"] == ["keep"]


def test_renamed_row_keeps_applied_package(monkeypatch):
    from types import SimpleNamespace

    from ui import components as ui_components

    pkg = SimpleNamespace(
        id=60,
        is_active=True,
        sample_product_name="Jaggery",
        test_keys_with_logo=["moisture"],
        test_keys_without_logo=[],
    )

    def _lookup(*_args, **_kwargs):
        raise AssertionError("renamed row must not create a package by the report name")

    monkeypatch.setattr("services.test_packages.get_package", lambda package_id: pkg)
    monkeypatch.setattr(ui_components, "_cached_resolve_package_for_product", _lookup)
    monkeypatch.setattr(
        "services.test_packages.package_to_resolved",
        lambda loaded: SimpleNamespace(
            package_id=loaded.id,
            sample_product_name=loaded.sample_product_name,
        ),
    )
    state = _SessionState({"intake_row_package_id_1": 60})
    with patch.object(ui_components.st, "session_state", state):
        resolved = ui_components._food_resolved_for_row(
            {"Sr. No": 1, "Name of sample": "Jaggery Black"},
            "food",
        )
    assert resolved.package_id == 60
    assert resolved.sample_product_name == "Jaggery"


def test_renamed_sample_save_keeps_package_and_report_name(monkeypatch):
    from types import SimpleNamespace

    from services.requests import (
        SampleRow,
        _resolve_sample_tests,
        _sync_food_product_memory_defaults,
    )

    pkg = SimpleNamespace(
        id=60,
        is_active=True,
        sample_product_name="Jaggery",
        current_version_no=1,
    )
    monkeypatch.setattr("services.test_packages.get_package", lambda package_id: pkg)

    def _forbid(*_args, **_kwargs):
        raise AssertionError("renamed report name must not open a new product package")

    monkeypatch.setattr("services.requests.resolve_package_for_product", _forbid)
    monkeypatch.setattr("services.requests.upsert_food_product_defaults", _forbid)

    sample = SampleRow(
        sr_no=1,
        sample_name="Jaggery Black",
        category="food",
        parameters="FSSAI",
        parameters_select="FSSAI",
        package_id=60,
        package_version_no=1,
        package_type="fssai",
        tests_with_logo=["moisture"],
        test_keys=["moisture"],
    )
    _keys, _label, _tests, pkg_id, pkg_ver, _ptype = _resolve_sample_tests(
        sample, "food"
    )
    assert pkg_id == 60
    assert pkg_ver == 1
    assert sample.sample_name == "Jaggery Black"

    _sync_food_product_memory_defaults([sample], None)
    assert sample.package_id == 60
    assert sample.sample_name == "Jaggery Black"


class TestPackageListWhenDropdownEmpty:
    """Empty with-logo / without-logo dropdowns follow the package lists."""

    def test_both_empty_uses_package_lists(self):
        from services.samples import REPORT_FORMAT_BOTH
        from ui.components import logo_lists_for_report

        wl, nwl = logo_lists_for_report(
            [],
            [],
            ["moisture", "protein"],
            ["total_fat"],
            explicit=False,
            report_format=REPORT_FORMAT_BOTH,
        )
        assert wl == ["moisture", "protein"]
        assert nwl == ["total_fat"]

    def test_with_logo_picks_keep_package_without_logo(self):
        from services.samples import REPORT_FORMAT_BOTH
        from ui.components import logo_lists_for_report

        wl, nwl = logo_lists_for_report(
            ["ash"],
            [],
            ["moisture", "protein"],
            ["total_fat"],
            explicit=False,
            report_format=REPORT_FORMAT_BOTH,
        )
        assert wl == ["ash"]
        assert nwl == ["total_fat"]

    def test_both_picks_replace_package_lists(self):
        from services.samples import REPORT_FORMAT_BOTH
        from ui.components import logo_lists_for_report

        wl, nwl = logo_lists_for_report(
            ["ash"],
            ["sulphur_dioxide"],
            ["moisture", "protein"],
            ["total_fat"],
            explicit=False,
            report_format=REPORT_FORMAT_BOTH,
        )
        assert wl == ["ash"]
        assert nwl == ["sulphur_dioxide"]

    def test_explicit_empty_does_not_use_package(self):
        from services.samples import REPORT_FORMAT_BOTH
        from ui.components import logo_lists_for_report

        wl, nwl = logo_lists_for_report(
            [],
            [],
            ["moisture", "protein"],
            ["total_fat"],
            explicit=True,
            report_format=REPORT_FORMAT_BOTH,
        )
        assert wl == []
        assert nwl == []

    def test_cleared_or_customized_session_skips_package(self):
        from ui import components as ui_components

        resolved = _jaggery_resolved()
        cleared = _SessionState(
            {
                "intake_package_cleared_1": True,
                "intake_wl_keys_1": [],
                "intake_nwl_keys_1": [],
            }
        )
        with patch.object(ui_components.st, "session_state", cleared):
            wl, nwl = ui_components.intake_effective_logo_lists(
                1, resolved, report_format="both"
            )
        assert wl == []
        assert nwl == []

        customized = _SessionState(
            {
                "intake_tests_customized_1": True,
                "intake_wl_keys_1": [],
                "intake_nwl_keys_1": [],
            }
        )
        with patch.object(ui_components.st, "session_state", customized):
            wl, nwl = ui_components.intake_effective_logo_lists(
                1, resolved, report_format="both"
            )
        assert wl == []
        assert nwl == []

    def test_remove_from_empty_dropdown_keeps_the_rest_of_the_package(self):
        from ui import components as ui_components

        resolved = _jaggery_resolved()
        state = _SessionState(
            {
                "intake_pending_remove_1": "protein",
                "intake_wl_keys_1": [],
                "intake_nwl_keys_1": [],
                "intake_wl_labels_1": [],
                "intake_nwl_labels_1": [],
            }
        )
        _, wl_map = ui_components._intake_test_label_options(
            ["moisture", "protein"]
        )
        _, nwl_map = ui_components._intake_test_label_options(["total_fat"])
        with patch.object(ui_components.st, "session_state", state):
            ui_components._apply_queued_sample_test_edits(1, resolved, wl_map, nwl_map)
        assert state["intake_wl_keys_1"] == ["moisture"]
        assert state["intake_nwl_keys_1"] == ["total_fat"]
        assert state["intake_tests_customized_1"] is True
