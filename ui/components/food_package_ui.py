"""
ui/components.py
----------------
Reusable Streamlit UI building blocks for the Customer Test Request form.

Keeping widgets here keeps app.py focused on page flow / orchestration.
"""
from __future__ import annotations
from pathlib import Path
from typing import Optional
import pandas as pd
import streamlit as st
from services.branding import ORGANIZATION_NAME
from services.customers import (
    MAX_CONTACTS,
    ContactPerson,
    Customer,
    get_customer_by_gst,
    get_customer_by_id,
    gst_ready_for_lookup,
    search_customers,
)
from services.requests import (
    DELIVERY_MODE_OPTIONS,
    STORAGE_TEMPERATURE_OPTIONS,
    STORAGE_TEMPERATURE_OTHER,
    SampleRow,
    TestRequestData,
    assign_derived_sample_codes,
    format_delivery_modes,
    parse_delivery_modes,
    request_lab_code_for_verification,
    storage_temperature_for_save,
    storage_temperature_select_value,
    sync_verify_sample_code,
)
from services.versions import validate_edit_reason
STYLES_PATH = Path(__file__).resolve().parent / "styles.css"
def _bool_to_yn_choice(value: Optional[bool]) -> str:
    if value is True:
        return "Yes"
    if value is False:
        return "No"
    return "Not specified"
def _yn_choice_to_bool(choice: str) -> Optional[bool]:
    if choice == "Yes":
        return True
    if choice == "No":
        return False
    return None
@st.cache_data(ttl=60)
def _cached_resolve_package_for_product(
    sample_name: str,
    package_type_key: str,
    category: str,
):
    """Cache product-name test package resolution across fragment reruns."""
    from services.test_packages import (
        normalize_package_type,
        resolve_package_for_product,
        resolve_package_tests,
    )

    ptype = normalize_package_type(package_type_key) if package_type_key else None
    if ptype:
        return resolve_package_tests(sample_name, ptype, category=category)
    return resolve_package_for_product(sample_name, category=category)
def _food_package_type_key_for_row(sample_name: str, sr_no: int, category: str) -> str:
    """Unused for test resolution; product memory uses newest active package per name."""
    _ = (sample_name, sr_no, category)
    return ""
def _package_id_for_applied_row(sr_no: int) -> int | None:
    """Package already applied to this row, from the row pin or the Apply list."""
    row_pin = st.session_state.get(f"intake_row_package_id_{sr_no}")
    if row_pin:
        try:
            return int(row_pin)
        except (TypeError, ValueError):
            pass
    stack = list(st.session_state.get(INTAKE_PACKAGE_APPLY_STACK_KEY, []) or [])
    index = sr_no - 1
    if 0 <= index < len(stack):
        try:
            return int(stack[index])
        except (TypeError, ValueError):
            return None
    if sr_no == 1:
        pinned = st.session_state.get("intake_pinned_package_id")
        if pinned:
            try:
                return int(pinned)
            except (TypeError, ValueError):
                return None
    return None


def _food_resolved_for_row(row: dict, category: str):
    """Resolved test package for a Food sample table row."""
    from services.test_packages import get_package, package_to_resolved

    sample_name = _cell_text(row.get("Name of sample")).strip()
    if not sample_name:
        return None
    try:
        sr_no = int(row.get("Sr. No") or 0)
    except (TypeError, ValueError):
        sr_no = 0
    pkg_id = _package_id_for_applied_row(sr_no)
    if pkg_id:
        pkg = get_package(pkg_id)
        # The table name is the report name. Tests stay on the package that was applied.
        if pkg is not None and getattr(pkg, "is_active", True):
            st.session_state[f"intake_row_package_id_{sr_no}"] = int(pkg.id)
            return package_to_resolved(pkg)
    ptype_key = _food_package_type_key_for_row(sample_name, sr_no, category)
    return _cached_resolve_package_for_product(sample_name, ptype_key, category)
def _package_panel_select_label(
    pkg_id: int,
    product: str,
    type_label: str,
    version: int,
    wl_count: int,
    nwl_count: int,
) -> str:
    """Match label format used in ui/test_packages_panel.py selectboxes."""
    _ = type_label
    return (
        f"#{pkg_id} — {product} — test package "
        f"(v{version}, WL:{wl_count} / NWL:{nwl_count})"
    )
def _render_food_sample_package_block(
    *,
    sr_no: int,
    sample_name: str,
    parameters_label: str,
    filter_category: str,
    custom_count: int = 0,
    actor=None,
) -> Optional[object]:
    """Show package status and available tests for a Food sample row."""
    from services.protocols.test_catalog import CATEGORY_FOOD, get_test, normalize_category
    from services.test_packages import (
        create_package_from_source,
        describe_sample_package_for_product,
        get_package,
    )

    if normalize_category(filter_category) != CATEGORY_FOOD:
        return None

    _ = parameters_label  # Parameters are chosen under the sample row.

    extra = f" + {custom_count} custom" if custom_count else ""
    pkg_id = _package_id_for_applied_row(sr_no)
    applied = get_package(int(pkg_id)) if pkg_id else None
    if applied is not None and not getattr(applied, "is_active", True):
        applied = None

    if applied is not None:
        pkg_name = (applied.sample_product_name or "").strip()
        st.success(
            f"**{sample_name}** — tests from package **{pkg_name}**{extra}"
        )
        if sample_name.strip().lower() != pkg_name.lower():
            st.caption(
                f"**{sample_name}** is the name printed on the report. "
                f"Tests stay from the **{pkg_name}** package."
            )
        wl_keys = list(applied.test_keys_with_logo or [])
        nwl_keys = list(applied.test_keys_without_logo or [])
        if wl_keys or nwl_keys:
            wl_names = ", ".join(get_test(k).name for k in wl_keys)
            nwl_names = ", ".join(get_test(k).name for k in nwl_keys)
            if wl_keys:
                st.caption(f"With logo: {wl_names or '—'}")
            if nwl_keys:
                st.caption(f"Without logo: {nwl_names or '—'}")
        resolved = _food_resolved_for_row(
            {"Sr. No": sr_no, "Name of sample": sample_name},
            filter_category,
        )
        _render_manage_package_button(sr_no, applied)
        return resolved

    desc = describe_sample_package_for_product(
        sample_name,
        category=filter_category,
    )
    status = desc["status"]

    dup_ids = desc.get("duplicate_package_ids") or []
    if dup_ids:
        id_list = ", ".join(f"#{pid}" for pid in dup_ids)
        st.warning(
            f"**Multiple active profiles** for **{sample_name}** ({id_list}). "
            "Using the newest; deactivate extras under **Test packages**."
        )
    resolved = _food_resolved_for_row(
        {"Sr. No": sr_no, "Name of sample": sample_name},
        filter_category,
    )

    if status == "defined":
        wl_keys = desc.get("test_keys_with_logo", [])
        nwl_keys = desc.get("test_keys_without_logo", [])
        wl_names = ", ".join(get_test(k).name for k in wl_keys)
        nwl_names = ", ".join(get_test(k).name for k in nwl_keys)
        st.success(f"**{sample_name}** — pick tests from the full food catalog{extra}")
        if wl_keys or nwl_keys:
            st.caption("Last saved for this product name:")
            if wl_keys:
                st.caption(f"With logo: {wl_names or '—'}")
            if nwl_keys:
                st.caption(f"Without logo: {nwl_names or '—'}")
        else:
            st.caption("No tests saved yet for this product name — selections start empty.")
    elif status == "inactive":
        st.warning(
            f"**Inactive** — a package for **{sample_name}** exists "
            "but is deactivated. Activate it under **Test packages** before saving."
        )
    else:
        similar = list(desc.get("similar_packages") or [])
        if similar:
            reason_labels = {
                "prefix": "name prefix",
                "contains": "name contains",
                "word": "shared word",
            }
            lines = []
            for item in similar:
                pname = item.get("sample_product_name", "")
                count = int(item.get("test_count") or 0)
                reason = reason_labels.get(
                    str(item.get("match_reason") or ""),
                    str(item.get("match_reason") or "similar"),
                )
                lines.append(f"**{pname}** ({count} tests, {reason})")
            st.info(
                f"No active package for **{sample_name}**. "
                f"Similar registered product{'s' if len(similar) != 1 else ''}: "
                + "; ".join(lines)
            )
            if len(similar) == 1:
                source_id = int(similar[0]["package_id"])
                source_name = str(similar[0].get("sample_product_name") or "")
            else:
                options = {
                    f"{item['sample_product_name']} ({item.get('test_count', 0)} tests)": int(
                        item["package_id"]
                    )
                    for item in similar
                }
                pick = st.selectbox(
                    "Copy tests from similar product",
                    options=list(options.keys()),
                    key=f"pkg_similar_pick_{sr_no}",
                )
                source_id = options[pick]
                source_name = pick.split(" (", 1)[0]
            if st.button(
                f"Copy tests from {source_name} and define package",
                key=f"pkg_copy_similar_{sr_no}",
            ):
                try:
                    create_package_from_source(
                        sample_name,
                        source_id,
                        category=filter_category,
                        actor=actor,
                    )
                    _cached_resolve_package_for_product.clear()
                    st.success(
                        f"Created test package for **{sample_name}** "
                        f"from **{source_name}**."
                    )
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
            st.caption("Or create manually under **Test packages**.")
        else:
            st.info(
                f"**{sample_name}** — select tests below; choices are saved after you submit the CTR."
            )

    manage_id = desc.get("package_id")
    if manage_id:
        pkg = get_package(int(manage_id))
        if pkg is not None:
            _render_manage_package_button(sr_no, pkg)

    return resolved


def _render_manage_package_button(sr_no: int, pkg) -> None:
    """Open Sample registration on this package."""
    select_label = _package_panel_select_label(
        pkg.id,
        pkg.sample_product_name,
        pkg.package_type_label,
        pkg.current_version_no,
        len(pkg.test_keys_with_logo),
        len(pkg.test_keys_without_logo),
    )
    if st.button(
        "Manage package in Sample registration",
        key=f"pkg_manage_{sr_no}",
    ):
        persist_sample_editor_state()
        st.session_state["reception_tab"] = RECEPTION_TAB_REGISTRATION
        st.session_state["_reception_tab_last"] = RECEPTION_TAB_REGISTRATION
        st.session_state["_reception_mode_last"] = RECEPTION_TAB_REGISTRATION
        st.session_state["pkg_edit_select"] = select_label
        st.rerun()
def _intake_resolved_fingerprint(resolved) -> str:
    return (
        f"{getattr(resolved, 'sample_product_name', '')}|"
        f"{getattr(resolved, 'package_id', 0)}|"
        f"{getattr(resolved, 'package_version_no', 0)}"
    )


def _catalog_keys_from_resolved(resolved) -> tuple[list[str], list[str]]:
    catalog_wl = list(
        getattr(resolved, "catalog_test_keys_with_logo", None)
        or getattr(resolved, "test_keys_with_logo", None)
        or []
    )
    catalog_nwl = list(
        getattr(resolved, "catalog_test_keys_without_logo", None)
        or getattr(resolved, "test_keys_without_logo", None)
        or []
    )
    return catalog_wl, catalog_nwl


def _saved_keys_from_resolved(resolved) -> tuple[list[str], list[str]]:
    saved_wl = list(getattr(resolved, "saved_test_keys_with_logo", None) or [])
    saved_nwl = list(getattr(resolved, "saved_test_keys_without_logo", None) or [])
    return saved_wl, saved_nwl


def _sync_intake_from_resolved(
    sr_no: int,
    resolved,
    *,
    locked: bool = False,
    overwrite: bool = False,
) -> None:
    """Reset WL/NWL selections when product memory (package) changes.

    A row marked customized (a test was removed or restored for this sample,
    or a saved sample already has its own lists) keeps those lists. Applying
    a package with ``overwrite`` refills from the package and clears that mark.
    """
    if locked or resolved is None:
        return
    fp_key = f"intake_resolved_fp_{sr_no}"
    custom_key = f"intake_tests_customized_{sr_no}"
    fp = _intake_resolved_fingerprint(resolved)
    if overwrite:
        st.session_state[custom_key] = False
        st.session_state[f"intake_removed_tests_{sr_no}"] = []
        st.session_state.pop(f"intake_pending_remove_{sr_no}", None)
        st.session_state.pop(f"intake_pending_restore_{sr_no}", None)
        st.session_state.pop(f"intake_pending_clear_package_{sr_no}", None)
    elif st.session_state.get(custom_key):
        st.session_state[fp_key] = fp
        return
    elif st.session_state.get(fp_key) == fp:
        return
    previous = str(st.session_state.get(fp_key) or "")
    parts = previous.split("|")
    previous_id = parts[1] if len(parts) >= 3 else ""
    new_id = str(getattr(resolved, "package_id", "") or "")
    if previous_id and new_id and previous_id == new_id:
        st.session_state[fp_key] = fp
        return
    st.session_state[fp_key] = fp

    catalog_wl, catalog_nwl = _catalog_keys_from_resolved(resolved)
    saved_wl, saved_nwl = _saved_keys_from_resolved(resolved)
    _, wl_map = _intake_test_label_options(catalog_wl)
    _, nwl_map = _intake_test_label_options(catalog_nwl)

    st.session_state[f"intake_wl_keys_{sr_no}"] = list(saved_wl)
    st.session_state[f"intake_nwl_keys_{sr_no}"] = list(saved_nwl)
    st.session_state[f"intake_wl_labels_{sr_no}"] = _test_keys_to_labels(saved_wl, wl_map)
    st.session_state[f"intake_nwl_labels_{sr_no}"] = _test_keys_to_labels(
        saved_nwl, nwl_map
    )


def mark_saved_intake_test_selection(
    sr_no: int,
    resolved,
    wl_keys: list[str],
    nwl_keys: list[str],
) -> None:
    """Keep a saved sample's lists from being replaced by the package on edit."""
    if resolved is not None:
        st.session_state[f"intake_resolved_fp_{sr_no}"] = _intake_resolved_fingerprint(
            resolved
        )
    if list(wl_keys or []) or list(nwl_keys or []):
        st.session_state[f"intake_tests_customized_{sr_no}"] = True


_SCOPE_WITH_LOGO = "with_logo"
_SCOPE_WITHOUT_LOGO = "without_logo"


def apply_pending_sample_test_change(
    wl_keys: list[str],
    nwl_keys: list[str],
    removed: list[dict],
    *,
    pending_remove: str | None = None,
    pending_restore: str | None = None,
) -> tuple[list[str], list[str], list[dict], bool]:
    """Drop or restore one test on this sample's logo lists.

    ``removed`` entries are ``{"key", "scope"}`` with scope ``with_logo`` or
    ``without_logo``. Returns the updated lists, the restore log, and whether
    the sample selection changed. Does not touch the package.
    """
    wl = [k for k in (wl_keys or []) if k]
    nwl = [k for k in (nwl_keys or []) if k]
    log: list[dict] = []
    for item in removed or []:
        key = str(item.get("key") or "").strip()
        scope = str(item.get("scope") or "").strip()
        if key and scope in (_SCOPE_WITH_LOGO, _SCOPE_WITHOUT_LOGO):
            log.append({"key": key, "scope": scope})
    changed = False

    def _logged(key: str, scope: str) -> bool:
        return any(item["key"] == key and item["scope"] == scope for item in log)

    if pending_remove:
        if pending_remove in wl:
            wl = [k for k in wl if k != pending_remove]
            if not _logged(pending_remove, _SCOPE_WITH_LOGO):
                log.append({"key": pending_remove, "scope": _SCOPE_WITH_LOGO})
            changed = True
        if pending_remove in nwl:
            nwl = [k for k in nwl if k != pending_remove]
            if not _logged(pending_remove, _SCOPE_WITHOUT_LOGO):
                log.append({"key": pending_remove, "scope": _SCOPE_WITHOUT_LOGO})
            changed = True

    if pending_restore:
        keep: list[dict] = []
        restored = False
        for item in log:
            if item["key"] != pending_restore:
                keep.append(item)
                continue
            if item["scope"] == _SCOPE_WITH_LOGO:
                if pending_restore not in wl:
                    wl.append(pending_restore)
                restored = True
            elif item["scope"] == _SCOPE_WITHOUT_LOGO:
                if pending_restore not in nwl:
                    nwl.append(pending_restore)
                restored = True
            else:
                keep.append(item)
        if restored:
            log = keep
            changed = True

    return wl, nwl, log, changed


def apply_pending_package_clear(
    wl_keys: list[str],
    nwl_keys: list[str],
    package_keys: list[str],
) -> tuple[list[str], list[str], list[str]]:
    """Drop package catalog keys from this sample's lists. Returns wl, nwl, purge."""
    drop = {k for k in (package_keys or []) if k}
    wl = [k for k in (wl_keys or []) if k and k not in drop]
    nwl = [k for k in (nwl_keys or []) if k and k not in drop]
    return wl, nwl, sorted(drop)


def _apply_queued_sample_test_edits(
    sr_no: int,
    resolved,
    wl_map: dict[str, str],
    nwl_map: dict[str, str],
    package_keys: list[str] | None = None,
) -> None:
    """Apply a queued remove, restore, or package clear before the multiselects."""
    pending_remove = st.session_state.pop(f"intake_pending_remove_{sr_no}", None) or None
    pending_restore = st.session_state.pop(f"intake_pending_restore_{sr_no}", None) or None
    pending_clear = bool(st.session_state.pop(f"intake_pending_clear_package_{sr_no}", None))
    if not pending_remove and not pending_restore and not pending_clear:
        return
    wl_label_key = f"intake_wl_labels_{sr_no}"
    nwl_label_key = f"intake_nwl_labels_{sr_no}"
    wl_state_key = f"intake_wl_keys_{sr_no}"
    nwl_state_key = f"intake_nwl_keys_{sr_no}"
    if wl_state_key in st.session_state:
        wl = list(st.session_state.get(wl_state_key) or [])
    else:
        wl = _labels_to_test_keys(st.session_state.get(wl_label_key, []), wl_map)
    if nwl_state_key in st.session_state:
        nwl = list(st.session_state.get(nwl_state_key) or [])
    else:
        nwl = _labels_to_test_keys(st.session_state.get(nwl_label_key, []), nwl_map)
    removed = list(st.session_state.get(f"intake_removed_tests_{sr_no}") or [])
    changed = False
    if pending_remove and not pending_clear and not _intake_logo_explicit(sr_no):
        # An empty dropdown means the package list. Removing one test starts
        # from that list so the other side is not dropped when the row is marked edited.
        saved_wl, saved_nwl = (
            _saved_keys_from_resolved(resolved) if resolved is not None else ([], [])
        )
        wl, nwl = selection_or_package_lists(
            wl, nwl, saved_wl, saved_nwl, explicit=False
        )
    if pending_remove or pending_restore:
        wl, nwl, removed, changed = apply_pending_sample_test_change(
            wl,
            nwl,
            removed,
            pending_remove=pending_remove or None,
            pending_restore=pending_restore or None,
        )
    purge: list[str] = []
    if pending_clear:
        wl, nwl, purge = apply_pending_package_clear(wl, nwl, list(package_keys or []))
        changed = True
    if not changed:
        return
    st.session_state[wl_state_key] = wl
    st.session_state[nwl_state_key] = nwl
    st.session_state[wl_label_key] = _test_keys_to_labels(wl, wl_map)
    st.session_state[nwl_label_key] = _test_keys_to_labels(nwl, nwl_map)
    st.session_state[f"intake_removed_tests_{sr_no}"] = removed
    st.session_state[f"intake_tests_customized_{sr_no}"] = True
    if resolved is not None:
        st.session_state[f"intake_resolved_fp_{sr_no}"] = _intake_resolved_fingerprint(
            resolved
        )
    if pending_clear:
        st.session_state[f"intake_package_purge_{sr_no}"] = purge
        st.session_state[f"intake_package_cleared_{sr_no}"] = True
        st.session_state.pop(f"intake_row_package_id_{sr_no}", None)
    touched = {k for k in (pending_remove, pending_restore) if k}
    touched.update(purge)
    inactive_key = f"intake_inactive_keys_{sr_no}"
    inactive = [
        k for k in st.session_state.get(inactive_key, []) if k not in touched
    ]
    st.session_state[inactive_key] = inactive


def intake_test_row_label(test_name: str, method: str = "") -> str:
    """Test name first, then the method. A blank method leaves the test name."""
    name = (test_name or "").strip()
    method_text = (method or "").strip()
    if method_text:
        return f"{name} — {method_text}"
    return name


def _current_method_text(sr_no: int, test_key: str) -> str:
    """Chosen method for this sample, or the catalog method when none is chosen."""
    from services.protocols.test_catalog import get_test
    from ui.test_method_rows import _choice_key

    state_key = _choice_key(sr_no, test_key)
    if state_key in st.session_state:
        chosen = str(st.session_state.get(state_key) or "").strip()
        if chosen:
            return chosen
    try:
        return (get_test(test_key).method or "").strip()
    except KeyError:
        return ""


def _intake_test_label_options(test_keys: list[str]) -> tuple[list[str], dict[str, str]]:
    """Map catalog keys to multiselect labels for intake.

    The chip is the test name. Method and key stay off the chip so the
    selected tags fit on the page. A repeated name keeps the key so the
    label still identifies one test.
    """
    from services.protocols.test_catalog import get_test

    named: list[tuple[str, str]] = []
    for key in test_keys:
        try:
            name = get_test(key).name
        except KeyError:
            name = key
        named.append((key, name))
    counts: dict[str, int] = {}
    for _, name in named:
        counts[name] = counts.get(name, 0) + 1
    labels: list[str] = []
    label_to_key: dict[str, str] = {}
    for key, name in named:
        label = name if counts[name] == 1 else f"{name} ({key})"
        labels.append(label)
        label_to_key[label] = key
    return labels, label_to_key


def render_custom_formula_previews(
    sr_no: int,
    options: dict[str, str],
) -> None:
    """Show formula text for custom tests selected on the intake row."""
    from services.custom_formulas import get_formula_by_test_key

    for label in st.session_state.get(f"custom_tests_sr_{sr_no}", []):
        test_key = options.get(label)
        if not test_key:
            continue
        rec = get_formula_by_test_key(test_key)
        if rec is None:
            continue
        with st.expander(f"Formula: {label}", expanded=False):
            st.info(f"**Formula:** {rec.formula_display or '—'}")
            if rec.method:
                st.caption(f"**Method:** {rec.method}")


def _render_intake_formula_preview(test_keys: list[str], *, caption: str) -> None:
    """Read-only formula/method preview for reception test selection."""
    from services.protocols.test_catalog import get_test

    if not test_keys:
        return
    st.caption(caption)
    for key in test_keys:
        try:
            test = get_test(key)
        except KeyError:
            continue
        with st.expander(f"{test.name} ({key})", expanded=False):
            if (test.method or "").strip():
                st.markdown(f"**Method:** {test.method}")
            st.info(f"**Formula:** {test.formula_display or '—'}")
            if test.inputs:
                fields = "; ".join(
                    f"{f.label}" + (f" ({f.unit})" if f.unit else "")
                    for f in test.inputs
                )
                st.caption(f"**Inputs:** {fields}")
def _intake_test_display_name(test_key: str) -> str:
    from services.protocols.test_catalog import get_test

    try:
        return get_test(test_key).name
    except KeyError:
        return test_key


def _render_sample_test_remove_controls(
    *,
    sr_no: int,
    wl_keys: list[str],
    nwl_keys: list[str],
    fmt_key: str,
    locked: bool,
    report_both: str,
    report_with_logo: str,
    report_without_logo: str,
) -> None:
    """Queue a per-sample remove or restore. The lists update on the next run."""
    if locked:
        return
    rows: list[tuple[str, str]] = []
    if fmt_key in (report_with_logo, report_both):
        rows.extend((key, _SCOPE_WITH_LOGO) for key in wl_keys)
    if fmt_key in (report_without_logo, report_both):
        rows.extend((key, _SCOPE_WITHOUT_LOGO) for key in nwl_keys)
    if rows:
        st.caption(
            "Remove a test from this sample only. The selected package keeps its full list."
        )
        for key, scope in rows:
            label = intake_test_row_label(
                _intake_test_display_name(key),
                _current_method_text(sr_no, key),
            )
            if fmt_key == report_both:
                prefix = "With logo: " if scope == _SCOPE_WITH_LOGO else "Without logo: "
                label = f"{prefix}{label}"
            name_col, action_col = st.columns([4, 1])
            with name_col:
                st.write(label)
            with action_col:
                if st.button(
                    "Remove",
                    key=f"intake_remove_test_{sr_no}_{scope}_{key}",
                    help="Drop this test from this sample only.",
                ):
                    st.session_state[f"intake_pending_remove_{sr_no}"] = key
                    st.rerun()

    removed = list(st.session_state.get(f"intake_removed_tests_{sr_no}") or [])
    if not removed:
        return
    st.caption("Removed from this sample")
    scopes_by_key: dict[str, list[str]] = {}
    for item in removed:
        key = str(item.get("key") or "").strip()
        scope = str(item.get("scope") or "")
        if not key:
            continue
        scopes_by_key.setdefault(key, [])
        if scope and scope not in scopes_by_key[key]:
            scopes_by_key[key].append(scope)
    for key, scopes in scopes_by_key.items():
        scope_label = ", ".join(
            "with logo" if scope == _SCOPE_WITH_LOGO else "without logo"
            for scope in scopes
        )
        name_col, action_col = st.columns([4, 1])
        with name_col:
            shown = intake_test_row_label(
                _intake_test_display_name(key),
                _current_method_text(sr_no, key),
            )
            st.write(f"{shown} ({scope_label})")
        with action_col:
            if st.button(
                "Restore",
                key=f"intake_restore_test_{sr_no}_{key}",
                help="Put this test back on this sample.",
            ):
                st.session_state[f"intake_pending_restore_{sr_no}"] = key
                st.rerun()


def _unique_test_keys(keys: list[str] | None) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for key in keys or []:
        if key and key not in seen:
            seen.add(key)
            out.append(key)
    return out


def effective_logo_test_keys(
    selected: list[str],
    package_keys: list[str],
    *,
    explicit: bool,
) -> list[str]:
    """Dropdown selection, or the package list when Reception did not pick.

    A non-empty selection replaces the package list for that side. An empty
    selection uses the package list unless this sample was explicitly edited
    (a test was removed, or the package was cleared).
    """
    chosen = _unique_test_keys(selected)
    if chosen or explicit:
        return chosen
    return _unique_test_keys(package_keys)


def selection_or_package_lists(
    selected_wl: list[str],
    selected_nwl: list[str],
    package_wl: list[str],
    package_nwl: list[str],
    *,
    explicit: bool,
) -> tuple[list[str], list[str]]:
    """Lists a per-sample edit starts from. Empty sides use the package list."""
    if explicit:
        return _unique_test_keys(selected_wl), _unique_test_keys(selected_nwl)
    wl = _unique_test_keys(selected_wl) or _unique_test_keys(package_wl)
    nwl = _unique_test_keys(selected_nwl) or _unique_test_keys(package_nwl)
    return wl, nwl


def logo_lists_for_report(
    selected_wl: list[str],
    selected_nwl: list[str],
    package_wl: list[str],
    package_nwl: list[str],
    *,
    explicit: bool,
    report_format: str,
) -> tuple[list[str], list[str]]:
    """With-logo and without-logo keys to store for this report format."""
    from services.samples import (
        REPORT_FORMAT_BOTH,
        REPORT_FORMAT_WITHOUT_LOGO,
        REPORT_FORMAT_WITH_LOGO,
        normalize_report_format,
    )

    fmt = normalize_report_format(report_format)
    use_wl = fmt in (REPORT_FORMAT_WITH_LOGO, REPORT_FORMAT_BOTH)
    use_nwl = fmt in (REPORT_FORMAT_WITHOUT_LOGO, REPORT_FORMAT_BOTH)
    return (
        effective_logo_test_keys(
            selected_wl,
            package_wl if use_wl else [],
            explicit=explicit,
        ),
        effective_logo_test_keys(
            selected_nwl,
            package_nwl if use_nwl else [],
            explicit=explicit,
        ),
    )


def _intake_logo_explicit(sr_no: int) -> bool:
    """True when Reception edited this sample's tests or cleared its package."""
    return bool(st.session_state.get(f"intake_tests_customized_{sr_no}")) or bool(
        st.session_state.get(f"intake_package_cleared_{sr_no}")
    )


def intake_effective_logo_lists(
    sr_no: int,
    resolved,
    *,
    report_format: str,
) -> tuple[list[str], list[str]]:
    """Saved sample lists: dropdown picks, otherwise the package lists above."""
    explicit = _intake_logo_explicit(sr_no)
    selected_wl = list(st.session_state.get(f"intake_wl_keys_{sr_no}") or [])
    selected_nwl = list(st.session_state.get(f"intake_nwl_keys_{sr_no}") or [])
    if resolved is None or st.session_state.get(f"intake_package_cleared_{sr_no}"):
        package_wl: list[str] = []
        package_nwl: list[str] = []
    else:
        package_wl, package_nwl = _saved_keys_from_resolved(resolved)
    return logo_lists_for_report(
        selected_wl,
        selected_nwl,
        package_wl,
        package_nwl,
        explicit=explicit,
        report_format=report_format,
    )


def _labels_to_test_keys(labels: list[str], label_to_key: dict[str, str]) -> list[str]:
    return [label_to_key[label] for label in labels if label in label_to_key]


def merge_unlisted_selection(
    previous_keys: list[str],
    widget_keys: list[str],
    option_keys: list[str],
) -> list[str]:
    """Keep selected tests the multiselect cannot show, and honor chip edits.

    Tests that are not in the option list stay selected. Tests that are in the
    option list follow the widget, so unchecking one still removes it.
    """
    options = {k for k in option_keys if k}
    merged: list[str] = []
    seen: set[str] = set()
    for key in list(widget_keys or []) + list(previous_keys or []):
        if not key or key in seen:
            continue
        if key in options and key not in (widget_keys or []):
            continue
        seen.add(key)
        merged.append(key)
    return merged
def _test_keys_to_labels(keys: list[str], label_to_key: dict[str, str]) -> list[str]:
    key_to_label = {v: k for k, v in label_to_key.items()}
    return [key_to_label[k] for k in keys if k in key_to_label]
def _render_food_intake_test_selection(
    *,
    sr_no: int,
    resolved: object,
    locked: bool,
    report_format_options: list[str],
) -> None:
    """Report format + with-logo / without-logo multiselects (full catalog options)."""
    from services.protocols.test_catalog import get_test
    from services.samples import (
        LABEL_TO_REPORT_FORMAT,
        REPORT_FORMAT_BOTH,
        REPORT_FORMAT_LABELS,
        REPORT_FORMAT_WITHOUT_LOGO,
        REPORT_FORMAT_WITH_LOGO,
    )

    st.session_state.setdefault(
        f"workflow_report_format_{sr_no}",
        REPORT_FORMAT_LABELS[REPORT_FORMAT_WITH_LOGO],
    )
    fmt_label = st.selectbox(
        "Report format *",
        options=report_format_options,
        key=f"workflow_report_format_{sr_no}",
        disabled=locked,
        help=(
            "A uses the with-logo test selection; B uses the without-logo selection; "
            "Both stores both lists separately for the final report."
        ),
    )
    fmt_key = LABEL_TO_REPORT_FORMAT.get(fmt_label, REPORT_FORMAT_WITH_LOGO)

    catalog_wl, catalog_nwl = _catalog_keys_from_resolved(resolved)
    wl_labels, wl_map = _intake_test_label_options(catalog_wl)
    nwl_labels, nwl_map = _intake_test_label_options(catalog_nwl)
    wl_key = f"intake_wl_labels_{sr_no}"
    nwl_key = f"intake_nwl_labels_{sr_no}"

    _sync_intake_from_resolved(sr_no, resolved, locked=locked)
    package_keys = sorted(set(catalog_wl) | set(catalog_nwl))
    if not locked:
        _apply_queued_sample_test_edits(
            sr_no, resolved, wl_map, nwl_map, package_keys=package_keys
        )

    st.session_state.setdefault(wl_key, [])
    st.session_state.setdefault(nwl_key, [])

    def _selected_keys(state_key: str, label_key: str, label_map: dict[str, str]) -> list[str]:
        if state_key in st.session_state:
            return list(st.session_state.get(state_key) or [])
        return _labels_to_test_keys(st.session_state.get(label_key, []), label_map)

    selected_wl = _selected_keys(f"intake_wl_keys_{sr_no}", wl_key, wl_map)
    selected_nwl = _selected_keys(f"intake_nwl_keys_{sr_no}", nwl_key, nwl_map)

    def _replace_stale_chip_labels(
        label_key: str, selected: list[str], label_map: dict[str, str]
    ) -> None:
        stored = [label for label in (st.session_state.get(label_key) or []) if label]
        if stored and any(label not in label_map for label in stored):
            st.session_state[label_key] = _test_keys_to_labels(selected, label_map)

    _replace_stale_chip_labels(wl_key, selected_wl, wl_map)
    _replace_stale_chip_labels(nwl_key, selected_nwl, nwl_map)
    explicit = _intake_logo_explicit(sr_no)
    if resolved is None or st.session_state.get(f"intake_package_cleared_{sr_no}"):
        package_wl, package_nwl = [], []
    else:
        package_wl, package_nwl = _saved_keys_from_resolved(resolved)
    shown_wl = effective_logo_test_keys(
        selected_wl, package_wl, explicit=explicit
    )
    shown_nwl = effective_logo_test_keys(
        selected_nwl, package_nwl, explicit=explicit
    )
    _render_sample_test_remove_controls(
        sr_no=sr_no,
        wl_keys=shown_wl,
        nwl_keys=shown_nwl,
        fmt_key=fmt_key,
        locked=locked,
        report_both=REPORT_FORMAT_BOTH,
        report_with_logo=REPORT_FORMAT_WITH_LOGO,
        report_without_logo=REPORT_FORMAT_WITHOUT_LOGO,
    )

    logo_help = (
        "Leave this empty to use the package list above. "
        "Choose tests here only when this sample should differ from that list."
    )
    if fmt_key in (REPORT_FORMAT_WITH_LOGO, REPORT_FORMAT_BOTH):
        st.multiselect(
            "Tests with logo",
            options=wl_labels,
            key=wl_key,
            disabled=locked,
            help=logo_help,
        )
    if fmt_key in (REPORT_FORMAT_WITHOUT_LOGO, REPORT_FORMAT_BOTH):
        st.multiselect(
            "Tests without logo",
            options=nwl_labels,
            key=nwl_key,
            disabled=locked,
            help=logo_help,
        )

    wl_keys = merge_unlisted_selection(
        selected_wl,
        _labels_to_test_keys(st.session_state.get(wl_key, []), wl_map),
        list(wl_map.values()),
    )
    nwl_keys = merge_unlisted_selection(
        selected_nwl,
        _labels_to_test_keys(st.session_state.get(nwl_key, []), nwl_map),
        list(nwl_map.values()),
    )
    st.session_state[f"intake_wl_keys_{sr_no}"] = wl_keys
    st.session_state[f"intake_nwl_keys_{sr_no}"] = nwl_keys
    effective_wl = effective_logo_test_keys(wl_keys, package_wl, explicit=explicit)
    effective_nwl = effective_logo_test_keys(nwl_keys, package_nwl, explicit=explicit)

    def _using_package_list(side: str, selected: list[str], effective: list[str]) -> None:
        if selected or not effective:
            return
        st.caption(f"{side}: using the package list above.")

    if fmt_key in (REPORT_FORMAT_WITH_LOGO, REPORT_FORMAT_BOTH):
        _using_package_list("Tests with logo", wl_keys, effective_wl)
    if fmt_key in (REPORT_FORMAT_WITHOUT_LOGO, REPORT_FORMAT_BOTH):
        _using_package_list("Tests without logo", nwl_keys, effective_nwl)

    if not locked and package_keys and st.session_state.get(f"intake_row_package_id_{sr_no}"):
        if st.button(
            "Remove package from this sample",
            key=f"remove_pkg_from_sample_{sr_no}",
            help="Permanently drops this package and its tests from this sample only.",
        ):
            st.session_state[f"intake_pending_clear_package_{sr_no}"] = True
            st.rerun()

    preview_key = f"intake_formula_preview_{sr_no}"
    preview_catalog = sorted(set(catalog_wl) | set(catalog_nwl))
    with st.expander(
        "View formula (does not select the test)",
        expanded=bool(str(st.session_state.get(preview_key) or "").strip()),
    ):
        preview_pick = st.selectbox(
            "View formula (does not select the test)",
            options=[""] + preview_catalog,
            format_func=lambda k: "— choose a test —" if not k else get_test(k).name,
            key=preview_key,
            disabled=locked,
        )
        if preview_pick:
            from services.protocols.test_catalog import get_test

            _render_intake_formula_preview(
                [preview_pick], caption="Selected test definition"
            )
        selected_for_preview = sorted(set(effective_wl) | set(effective_nwl))
        if selected_for_preview:
            _render_intake_formula_preview(
                selected_for_preview,
                caption="Formulas for tests currently selected above",
            )

    overlap = set(effective_wl) & set(effective_nwl)
    if overlap:
        from services.protocols.test_catalog import get_test

        names = ", ".join(get_test(k).name for k in overlap)
        st.error(f"The same test cannot be in both lists: {names}")
@st.cache_data(ttl=60)
def _cached_custom_formulas_for_scope(category: str):
    """Cache custom formula lists across fragment reruns."""
    from services.custom_formulas import custom_formulas_for_scope

    return tuple(custom_formulas_for_scope(category))
