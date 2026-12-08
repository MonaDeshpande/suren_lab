"""
ui/custom_formulas_panel.py
---------------------------
Admin UI for creating and managing custom formulas with 6-trial validation.
"""

from __future__ import annotations

from typing import Any

import streamlit as st

from services.custom_formulas import (
    FORMULA_KIND_EXPRESSION,
    FORMULA_KIND_SINGLE_VALUE,
    FORMULA_KIND_STATUS,
    MODE_APP_FIRST,
    MODE_CALCULATOR_FIRST,
    CustomFormula,
    CustomFormulaInput,
    activate_formula,
    activate_validated_formula,
    build_lab_test,
    compute_app_answer,
    create_formula,
    deactivate_formula,
    get_formula,
    is_catalog_custom_primary,
    list_formulas,
    record_validation_trial,
    trial_mode_for_index,
    update_formula,
    validation_state,
    VALIDATION_TRIAL_COUNT,
)
from services.protocols.test_catalog import (
    CATEGORY_FOOD,
    CATEGORY_MICRO,
    CATEGORY_WATER,
    TEST_CATALOG,
    catalog_keys_for_category,
    get_test,
    list_tests_for_select,
)
from services.sample_categories import all_sample_categories, create_category
from services.versions import list_versions
from services.formula_eval import expression_uses_input
from ui.components import edit_reason_field, render_section_title, require_edit_reason
from ui.formula_display_helpers import formula_display_preview_html


def _default_input_rows() -> list[dict[str, Any]]:
    return [
        {"field_key": "W", "label": "Weight of sample taken (W)", "unit": "g"},
        {"field_key": "W2", "label": "Weight of Filter Paper (W2)", "unit": "g"},
        {"field_key": "W1", "label": "Weight of Filter Paper + Dry matter (W1)", "unit": "g"},
    ]


def _read_input_rows(
    prefix: str,
    count: int,
    *,
    default_field_type: str = "number",
    expression: str = "",
    formula_kind: str = FORMULA_KIND_EXPRESSION,
) -> list[CustomFormulaInput]:
    rows: list[CustomFormulaInput] = []
    for i in range(count):
        label = st.session_state.get(f"{prefix}_label_{i}", "")
        unit = st.session_state.get(f"{prefix}_unit_{i}", "")
        field_type = st.session_state.get(f"{prefix}_ftype_{i}", default_field_type)
        choices_raw = st.session_state.get(f"{prefix}_choices_{i}", "")
        choices = [c.strip() for c in str(choices_raw).split(",") if c.strip()]
        source_mode = st.session_state.get(f"{prefix}_source_{i}", "abbreviation")
        if source_mode == "prior":
            key_text = str(st.session_state.get(f"{prefix}_prior_{i}", "") or "").strip()
            source_test_key = key_text
        else:
            key_text = str(st.session_state.get(f"{prefix}_key_{i}", "") or "").strip()
            source_test_key = ""
        if not key_text and not str(label).strip():
            continue
        if formula_kind == FORMULA_KIND_EXPRESSION:
            required = expression_uses_input(key_text, str(label), expression)
        else:
            required = True
        rows.append(
            CustomFormulaInput(
                field_key=key_text,
                label=str(label).strip(),
                unit=str(unit or "").strip(),
                required=required,
                field_type=str(field_type or default_field_type),
                choices=choices,
                sort_order=i,
                source_test_key=source_test_key,
            )
        )
    return rows


_LAYOUT_HELP = (
    "Upload only this test's observation block, not the laboratory header or signature footer. "
    "Put placeholders in the cells that should change: {{W}}, {{RESULT}}, {{UNIT}}, {{NITROGEN}}, "
    "{{WORKED}}, or any input key such as {{BR_BLANK}}. "
    "The block is inserted after the previous test and those placeholders are replaced with the calculated values. "
    "Yellow highlighted example text is replaced with the saved readings and the calculation. "
    "Tables keep the column widths from the Word file. Pictures in the file are not copied."
)


def _layout_bytes_from_upload(uploaded) -> bytes | None:
    if uploaded is None:
        return None
    data = uploaded.getvalue()
    if not data:
        return None
    return data


def _store_formula_layout(formula_id: int, uploaded, *, remove: bool) -> None:
    from services.formula_layouts import delete_formula_layout, save_formula_layout

    if remove and uploaded is None:
        delete_formula_layout(formula_id)
        return
    data = _layout_bytes_from_upload(uploaded)
    if data is None:
        return
    save_formula_layout(formula_id, getattr(uploaded, "name", "") or "layout.docx", data)


def _render_layout_uploader(key: str, current_filename: str = "") -> tuple[Any, bool]:
    st.markdown("**Word layout for this formula**")
    st.caption(_LAYOUT_HELP)
    if current_filename:
        st.caption(f"Current file: {current_filename}")
    uploaded = st.file_uploader(
        "Word layout (.docx)",
        type=["docx"],
        key=key,
        label_visibility="collapsed",
    )
    remove = False
    if current_filename:
        remove = st.checkbox("Remove the uploaded Word layout", key=f"{key}_remove")
    return uploaded, remove


def _render_inbuilt_layout_uploader() -> None:
    from services.formula_layouts import (
        delete_inbuilt_layout,
        inbuilt_layout_filename,
        save_inbuilt_layout,
    )

    st.markdown("**Word layout for an inbuilt formula**")
    st.caption(
        "Use this when the analyst keeps the original formula. "
        "A file uploaded on a custom version is used instead of this one."
    )
    st.caption(_LAYOUT_HELP)
    labels = {k: get_test(k).name for k in catalog_keys_for_category(CATEGORY_FOOD) if k in TEST_CATALOG}
    for category in (CATEGORY_WATER, CATEGORY_MICRO):
        for key in catalog_keys_for_category(category):
            if key in TEST_CATALOG and key not in labels:
                labels[key] = get_test(key).name
    if not labels:
        return
    picked = st.selectbox(
        "Inbuilt test",
        options=list(labels.keys()),
        format_func=lambda k: labels[k],
        key="cf_inbuilt_layout_test",
    )
    current = inbuilt_layout_filename(picked)
    if current:
        st.caption(f"Current file: {current}")
    uploaded = st.file_uploader(
        "Inbuilt Word layout (.docx)",
        type=["docx"],
        key="cf_inbuilt_layout_file",
        label_visibility="collapsed",
    )
    remove = st.checkbox(
        "Remove the inbuilt Word layout",
        key="cf_inbuilt_layout_remove",
        disabled=not bool(current),
    )
    if st.button("Save inbuilt Word layout", key="cf_inbuilt_layout_save"):
        try:
            if remove and uploaded is None:
                delete_inbuilt_layout(picked)
                st.success(f"Removed the Word layout for {labels[picked]}.")
            else:
                data = _layout_bytes_from_upload(uploaded)
                if data is None:
                    raise ValueError("Choose a .docx file to upload.")
                save_inbuilt_layout(picked, uploaded.name or "layout.docx", data)
                st.success(f"Saved the Word layout for {labels[picked]}.")
            st.rerun()
        except Exception as exc:  # noqa: BLE001
            st.error(str(exc))


def _render_formula_display_field(*, key: str, value: str = "", label: str = "Formula display (shown to analyst) *") -> str:
    st.markdown(label)
    st.caption("Paste the formula from Word, including any subscript characters.")
    display = st.text_area(
        label,
        value=value,
        key=key,
        height=80,
        label_visibility="collapsed",
        placeholder="Extraneous Matter (%) = ((W₁ - W₂) × 100) / W",
    )
    preview = st.session_state.get(key, display)
    if preview:
        st.markdown(formula_display_preview_html(str(preview)), unsafe_allow_html=True)
    return str(st.session_state.get(key, display) or "")


def _link_activated_pending_test(test_key: str) -> None:
    """If admin opened Customize on a registered test, attach this formula to that sample."""
    pending_id = st.session_state.get("cf_pending_link_id")
    if not pending_id:
        return
    from services.test_methods import link_pending_test

    name = link_pending_test(int(pending_id), test_key)
    st.session_state.pop("cf_pending_link_id", None)
    linked_name = st.session_state.pop("cf_pending_link_name", None) or name
    st.success(
        f"**{linked_name}** is customized. The analyst can enter it, and the "
        "report stays blocked until that result is saved."
    )


def _render_draft_activation(rec: CustomFormula, actor, key_prefix: str) -> None:
    """Activate single-value or status drafts without validation trials."""
    st.markdown("### Ready to activate")
    st.caption("Preview the worksheet, then activate for Analyst selection.")
    lab = build_lab_test(rec, assignment_key=rec.base_test_key or rec.test_key)
    st.info(f"**Formula:** {lab.formula_display}")
    if st.button("Activate formula", type="primary", key=f"{key_prefix}_activate_simple"):
        try:
            activated = activate_formula(rec.id, actor=actor)
            st.success(f"**{activated.version_label}** is now available to analysts.")
            _link_activated_pending_test(activated.test_key)
            if key_prefix == "cf_create":
                st.session_state.pop("cf_draft_formula_id", None)
            st.rerun()
        except Exception as exc:  # noqa: BLE001
            st.error(str(exc))


def _prior_test_options(category: str, exclude_test_key: str) -> list[tuple[str, str]]:
    """Tests in this category whose saved result can feed a formula."""
    if not (category or "").strip():
        return []
    exclude = (exclude_test_key or "").strip()
    return [
        (key, label)
        for key, label in list_tests_for_select(category)
        if key != exclude
    ]


def _render_input_editor(
    prefix: str,
    rows: list[dict[str, Any]],
    count_key: str,
    *,
    show_field_types: bool = False,
    category: str = "",
    exclude_test_key: str = "",
) -> int:
    count = st.session_state.get(count_key, len(rows))
    st.caption(
        "Each field is an abbreviation (W, W1) or a previously calculated test. "
        "The label is what the analyst reads. The math expression uses the abbreviation "
        "or the test key."
    )
    prior_options = _prior_test_options(category, exclude_test_key)
    prior_labels = {key: label for key, label in prior_options}
    for i in range(count):
        row = rows[i] if i < len(rows) else {}
        source_state = f"{prefix}_source_{i}"
        if source_state not in st.session_state:
            st.session_state[source_state] = (
                "prior" if str(row.get("source_test_key") or "").strip() else "abbreviation"
            )
        st.selectbox(
            f"Source {i + 1}",
            options=["abbreviation", "prior"],
            format_func=lambda mode: (
                "Abbreviation (W, W1, …)" if mode == "abbreviation" else "Previously calculated"
            ),
            key=source_state,
        )
        if st.session_state.get(source_state) == "prior":
            current = str(row.get("source_test_key") or row.get("field_key") or "").strip()
            option_keys = [key for key, _label in prior_options]
            if current and current not in option_keys and current != (exclude_test_key or "").strip():
                option_keys.append(current)
                prior_labels[current] = current
            if not option_keys:
                st.info("No other tests in this category yet. Use an abbreviation, or add those tests first.")
            else:
                prior_state = f"{prefix}_prior_{i}"
                if prior_state not in st.session_state and current in option_keys:
                    st.session_state[prior_state] = current
                selected = st.selectbox(
                    f"Previously calculated test {i + 1}",
                    options=option_keys,
                    format_func=lambda key: f"{prior_labels.get(key, key)} — {key}",
                    key=prior_state,
                )
                st.caption(f"In the math expression use `{selected}`.")
        else:
            st.text_input(
                f"Abbreviation {i + 1}",
                value=row.get("field_key", ""),
                key=f"{prefix}_key_{i}",
                help="Typed on the worksheet, for example W or W1.",
            )
        c2, c3 = st.columns([4, 2])
        with c2:
            st.text_input(
                f"Label {i + 1}",
                value=row.get("label", ""),
                key=f"{prefix}_label_{i}",
                help="Shown to the analyst, for example Protein %.",
            )
        with c3:
            st.text_input(
                f"Unit {i + 1}",
                value=row.get("unit", ""),
                key=f"{prefix}_unit_{i}",
            )
        if show_field_types:
            ft = row.get("field_type", "number")
            st.selectbox(
                f"Field type {i + 1}",
                options=["number", "text", "choice"],
                index=["number", "text", "choice"].index(ft if ft in ("number", "text", "choice") else "number"),
                key=f"{prefix}_ftype_{i}",
            )
            if st.session_state.get(f"{prefix}_ftype_{i}", ft) == "choice":
                st.text_input(
                    f"Choices {i + 1} (comma-separated)",
                    value=", ".join(row.get("choices") or []),
                    key=f"{prefix}_choices_{i}",
                )
    bc1, bc2 = st.columns(2)
    with bc1:
        if st.button("Add input field", key=f"{prefix}_add_field"):
            st.session_state[count_key] = count + 1
            st.rerun()
    with bc2:
        if count > 1 and st.button("Remove last field", key=f"{prefix}_remove_field"):
            st.session_state[count_key] = max(1, count - 1)
            st.rerun()
    return count


_CF_PRIMARY_CATEGORIES: list[tuple[str, str]] = [
    (CATEGORY_FOOD, "Food"),
    (CATEGORY_WATER, "Water"),
    (CATEGORY_MICRO, "Micro"),
]
_CF_OTHER_CATEGORY_LABEL = "Other (new category…)"


def _render_trial_checklist(state: dict[str, Any]) -> None:
    trials = state.get("trials") or []
    completed = state["completed_matches"]
    current = state["current_trial"]
    can_activate = state["can_activate"]
    cols = st.columns(6)
    for n in range(1, VALIDATION_TRIAL_COUNT + 1):
        matched = any(t.get("trial_no") == n and t.get("matched") for t in trials)
        in_progress = not can_activate and n == current and not matched
        mode = trial_mode_for_index(n)
        short = "Calc" if mode == MODE_CALCULATOR_FIRST else "App"
        if matched:
            mark = "Done"
        elif in_progress:
            mark = "Now"
        else:
            mark = "—"
        with cols[n - 1]:
            st.caption(f"**{n}** {short}\n{mark}")


def _mode_label(mode: str) -> str:
    if mode == MODE_CALCULATOR_FIRST:
        return "Calculator first — enter your calculator answer, then compare with the app"
    return "App first — app shows the answer; enter your calculator result to verify"


def _render_validation_wizard(rec: CustomFormula, actor, key_prefix: str) -> None:
    """Six-trial validation wizard before a formula can go live."""
    render_section_title(
        "Validation — enter the 6 trials here",
        "Trials 1–3: fill inputs and enter your calculator answer first. "
        "Trials 4–6: the app shows the answer first; enter your calculator result. "
        "Any mismatch resets all trials.",
    )

    state = validation_state(rec.id)
    completed = state["completed_matches"]
    total = state["total_trials"]
    _render_trial_checklist(state)
    st.progress(completed / total, text=f"{completed}/{total} trials matched")

    if state["can_activate"]:
        st.success("All 6 trials matched. You can activate this formula.")
        if st.button("Activate formula", type="primary", key=f"{key_prefix}_activate"):
            try:
                activated = activate_validated_formula(rec.id, actor=actor)
                st.success(f"**{activated.name}** is now live at Reception and Analyst.")
                _link_activated_pending_test(activated.test_key)
                if key_prefix == "cf_create":
                    st.session_state.pop("cf_draft_formula_id", None)
                st.rerun()
            except Exception as exc:  # noqa: BLE001
                st.error(str(exc))
        return

    current = state["current_trial"]
    mode = state["next_mode"]
    st.markdown(f"**Trial {current}/{total}** — {_mode_label(mode)}")

    trial_inputs: dict[str, str] = {}
    for inp in rec.inputs:
        trial_inputs[inp.field_key] = st.text_input(
            f"{inp.label} ({inp.field_key})",
            key=f"{key_prefix}_trial_{rec.id}_{current}_{inp.field_key}",
        )

    moisture_pct = ""
    if rec.use_dry_basis:
        moisture_pct = st.text_input(
            "Moisture % (for dry-basis)",
            key=f"{key_prefix}_trial_{rec.id}_{current}_moisture",
        )

    app_display = ""
    app_numeric: float | None = None
    inputs_ready = all(str(v).strip() for v in trial_inputs.values())
    if rec.use_dry_basis:
        inputs_ready = inputs_ready and str(moisture_pct).strip()

    if mode == MODE_APP_FIRST and inputs_ready:
        try:
            app_display, app_numeric = compute_app_answer(rec, trial_inputs)
            st.info(f"**App answer:** {app_display} {rec.unit or ''}".strip())
        except Exception as exc:  # noqa: BLE001
            st.caption(f"App preview error: {exc}")

    admin_answer = st.text_input(
        "Your calculator answer *",
        key=f"{key_prefix}_trial_{rec.id}_{current}_admin",
    )

    if mode == MODE_CALCULATOR_FIRST:
        if st.button("Check match", key=f"{key_prefix}_check_{rec.id}_{current}"):
            try:
                record_validation_trial(
                    rec.id,
                    trial_inputs,
                    admin_answer,
                    moisture_pct=moisture_pct or None,
                    actor=actor,
                )
                st.success(f"Trial {current} matched.")
                st.checkbox("Match", value=True, disabled=True, key=f"{key_prefix}_match_ok_{rec.id}_{current}")
                st.rerun()
            except Exception as exc:  # noqa: BLE001
                st.error(str(exc))
        if inputs_ready and admin_answer.strip():
            try:
                app_display, app_numeric = compute_app_answer(rec, trial_inputs)
                st.caption(f"App answer: **{app_display}** {rec.unit or ''}".strip())
            except Exception as exc:  # noqa: BLE001
                st.caption(f"App preview error: {exc}")
    else:
        if st.button("Check match", key=f"{key_prefix}_check_{rec.id}_{current}"):
            try:
                record_validation_trial(
                    rec.id,
                    trial_inputs,
                    admin_answer,
                    moisture_pct=moisture_pct or None,
                    actor=actor,
                )
                st.success(f"Trial {current} matched.")
                st.checkbox("Match", value=True, disabled=True, key=f"{key_prefix}_match_ok_{rec.id}_{current}")
                st.rerun()
            except Exception as exc:  # noqa: BLE001
                st.error(str(exc))

    trials = state["trials"]
    if trials:
        with st.expander("Completed trials", expanded=False):
            for t in trials:
                match_icon = "✓" if t.get("matched") else "✗"
                st.markdown(
                    f"**Trial {t.get('trial_no')}** ({t.get('mode')}) {match_icon} — "
                    f"calc: {t.get('admin_answer')} · app: {t.get('app_display')}"
                )


def render_custom_formulas_panel(actor) -> None:
    """Admin panel for custom formula CRUD + validation."""
    st.caption(
        "Define tests, pass 6 validation trials, then activate for Reception and Analyst."
    )

    tab_create, tab_manage = st.tabs(["Create formula", "Manage formulas"])

    with tab_create:
        _render_create_tab(actor)

    with tab_manage:
        _render_manage_tab(actor)


def _render_create_tab(actor) -> None:
    draft_id = st.session_state.get("cf_draft_formula_id")
    if draft_id:
        rec = get_formula(int(draft_id))
        if rec is None or rec.is_validated:
            st.session_state.pop("cf_draft_formula_id", None)
            st.rerun()
        else:
            st.info(
                f"Draft: **{rec.name}** (`{rec.base_test_key}` · {rec.version_label}) — "
                "complete validation or activate when ready."
            )
            if rec.formula_kind == FORMULA_KIND_EXPRESSION:
                _render_validation_wizard(rec, actor, "cf_create")
            else:
                _render_draft_activation(rec, actor, "cf_create")
            if st.button("Discard draft and start over", key="cf_discard_draft"):
                st.session_state.pop("cf_draft_formula_id", None)
                st.rerun()
            return

    primary_labels = [label for _, label in _CF_PRIMARY_CATEGORIES]
    cat_choices = primary_labels + [_CF_OTHER_CATEGORY_LABEL]
    label_to_key = {label: key for key, label in _CF_PRIMARY_CATEGORIES}

    applies_to = st.radio(
        "Applies to",
        options=["New test", "Built-in test (extra version)", "Custom test (extra version)"],
        horizontal=True,
        key="cf_applies_to",
    )

    cat_label = st.selectbox("Sample category *", options=cat_choices, key="cf_new_cat")
    category = label_to_key.get(cat_label, "")
    if cat_label == _CF_OTHER_CATEGORY_LABEL:
        oc1, oc2 = st.columns(2)
        with oc1:
            st.text_input(
                "New category key *",
                key="cf_new_cat_key",
                placeholder="pharma",
                help="Lowercase letters, digits, underscores (2–32 chars).",
            )
        with oc2:
            st.text_input(
                "New category label *",
                key="cf_new_cat_label",
                placeholder="Pharma",
            )

    base_test_key: str | None = None
    if applies_to == "Built-in test (extra version)":
        if not category and cat_label != _CF_OTHER_CATEGORY_LABEL:
            st.warning("Choose a sample category first.")
        else:
            if cat_label == _CF_OTHER_CATEGORY_LABEL:
                cat_keys: list[str] = list(TEST_CATALOG.keys())
            else:
                cat_keys = catalog_keys_for_category(category)
            labels = {k: get_test(k).name for k in cat_keys if k in TEST_CATALOG}
            picked = st.selectbox(
                "Built-in test *",
                options=list(labels.keys()),
                format_func=lambda k: labels[k],
                key="cf_builtin_base",
            )
            base_test_key = picked
            inbuilt = get_test(picked)
            st.info(f"**Inbuilt formula:** {inbuilt.formula_display or '—'}")
            category = get_test(picked).categories[0] if get_test(picked).categories else category
    elif applies_to == "Custom test (extra version)":
        primaries = [
            f
            for f in list_formulas(active_only=True)
            if is_catalog_custom_primary(f)
        ]
        if not primaries:
            st.warning("No active custom tests yet. Create a new test first.")
        else:
            custom_labels = {
                f.base_test_key: f"{f.name} ({f.base_test_key})" for f in primaries
            }
            picked_custom = st.selectbox(
                "Custom test *",
                options=list(custom_labels.keys()),
                format_func=lambda k: custom_labels[k],
                key="cf_custom_base",
            )
            base_test_key = picked_custom
            parent = next(f for f in primaries if f.base_test_key == picked_custom)
            category = parent.category

    version_label = st.text_input(
        "Version label (shown to analyst) *",
        key="cf_new_version_label",
        placeholder="Oven method",
        value="Default" if applies_to == "New test" else "",
    )

    _KIND_LABELS = {
        "Math expression": FORMULA_KIND_EXPRESSION,
        "Single value": FORMULA_KIND_SINGLE_VALUE,
        "Status (Present/Absent, etc.)": FORMULA_KIND_STATUS,
    }
    kind_pick = st.selectbox(
        "Result type *",
        options=list(_KIND_LABELS.keys()),
        key="cf_new_kind",
    )
    formula_kind = _KIND_LABELS[kind_pick]

    if st.session_state.get("cf_pending_link_id"):
        waiting_name = st.session_state.get("cf_pending_link_name") or "the registered test"
        st.info(
            f"Customizing **{waiting_name}**. Activate this formula to put it on "
            "that sample. The analyst can then enter the result."
        )

    c3, c4, c5 = st.columns(3)
    with c3:
        name = st.text_input(
            "Test name *",
            key="cf_new_name",
            placeholder="Extraneous Matter (on dry basis)",
        )
    with c4:
        method = st.text_input("Method / reference", key="cf_new_method")
    with c5:
        unit = st.text_input("Result unit", key="cf_new_unit", placeholder="%")

    formula_display = _render_formula_display_field(key="cf_new_display")
    expression = ""
    use_dry = False
    moisture_key = ""
    inputs: list[CustomFormulaInput] = []

    if formula_kind == FORMULA_KIND_EXPRESSION:
        expression = st.text_input(
            "Math expression *",
            key="cf_new_expr",
            placeholder="(protein + carbohydrate) * 4 + total_fat * 9",
            help="Use the abbreviation (W, W1) or the previously calculated test key (protein, total_fat). Operators: +, -, *, /, parentheses.",
        )
        use_dry = st.checkbox(
            "Apply dry-basis conversion (result × 100 / (100 − moisture))",
            key="cf_new_dry",
        )
        if use_dry:
            moisture_key = st.text_input(
                "Moisture input field key (optional)",
                key="cf_new_moisture_key",
                help="Leave blank to use saved moisture or moisture_pct during validation.",
            )
        if "cf_new_field_count" not in st.session_state:
            st.session_state["cf_new_field_count"] = 3
        _render_input_editor(
            "cf_new",
            _default_input_rows(),
            "cf_new_field_count",
            category="" if cat_label == _CF_OTHER_CATEGORY_LABEL else category,
            exclude_test_key=(base_test_key or ""),
        )
        count = st.session_state.get("cf_new_field_count", 3)
    elif formula_kind == FORMULA_KIND_SINGLE_VALUE:
        st.caption("Single measured or observed value (numeric or text).")
        sv_key = st.text_input("Field key *", value="result_value", key="cf_sv_key")
        sv_label = st.text_input("Field label *", value="Result", key="cf_sv_label")
        sv_unit = st.text_input("Field unit", key="cf_sv_unit")
        sv_type = st.selectbox(
            "Value type",
            options=["number", "text"],
            key="cf_sv_type",
        )
        inputs = [
            CustomFormulaInput(
                field_key=sv_key.strip() or "result_value",
                label=sv_label.strip() or "Result",
                unit=(sv_unit or "").strip(),
                field_type=sv_type,
            )
        ]
        count = 0
    else:
        st.caption("Analyst picks one status label; no calculation.")
        status_preset = st.selectbox(
            "Status preset",
            options=["Present / Absent", "Positive / Negative", "Custom list"],
            key="cf_status_preset",
        )
        st_key = st.text_input("Field key *", value="status_result", key="cf_st_key")
        st_label = st.text_input("Field label *", value="Result", key="cf_st_label")
        if status_preset == "Present / Absent":
            choices = ["Present", "Absent"]
        elif status_preset == "Positive / Negative":
            choices = ["Positive", "Negative"]
        else:
            custom = st.text_input(
                "Choices (comma-separated) *",
                value="Present, Absent",
                key="cf_st_choices",
            )
            choices = [c.strip() for c in custom.split(",") if c.strip()]
        inputs = [
            CustomFormulaInput(
                field_key=st_key.strip() or "status_result",
                label=st_label.strip() or "Result",
                field_type="choice",
                choices=choices,
            )
        ]
        count = 0

    layout_upload, _layout_remove = _render_layout_uploader("cf_new_layout")

    save_label = (
        "Save draft & start validation"
        if formula_kind == FORMULA_KIND_EXPRESSION
        else "Save draft"
    )
    if st.button(save_label, type="primary", key="cf_save_draft_btn"):
        try:
            if cat_label == _CF_OTHER_CATEGORY_LABEL:
                new_key = (st.session_state.get("cf_new_cat_key") or "").strip()
                new_label = (st.session_state.get("cf_new_cat_label") or "").strip()
                created_cat = create_category(new_key, new_label, actor=actor)
                category = created_cat.category_key
            elif not category:
                raise ValueError("Sample category is required.")
            if applies_to != "New test" and not base_test_key:
                raise ValueError("Select the test this version applies to.")
            if formula_kind == FORMULA_KIND_EXPRESSION:
                expr = st.session_state.get("cf_new_expr", "")
                inputs = _read_input_rows(
                    "cf_new",
                    count,
                    expression=expr,
                    formula_kind=formula_kind,
                )
            rec = create_formula(
                name,
                method,
                unit,
                category,
                None,
                formula_display,
                expression,
                inputs,
                use_dry_basis=use_dry,
                moisture_input_key=moisture_key or None,
                formula_kind=formula_kind,
                version_label=version_label,
                base_test_key=base_test_key,
                actor=actor,
            )
            _store_formula_layout(rec.id, layout_upload, remove=False)
            st.session_state["cf_draft_formula_id"] = rec.id
            st.rerun()
        except Exception as exc:  # noqa: BLE001
            st.error(str(exc))


def _render_manage_tab(actor) -> None:
    with st.expander("Inbuilt formula Word layout", expanded=False):
        _render_inbuilt_layout_uploader()

    formulas = list_formulas(active_only=False)
    if not formulas:
        st.info("No custom formulas yet.")
        return

    render_section_title(
        "Select the formula",
        "A draft shows as Draft (validating). It is not on the Analyst page yet.",
    )
    options = {f"{f.name} ({f.test_key}) — {f.status_label}": f.id for f in formulas}
    selected_label = st.selectbox(
        "Select formula",
        options=list(options.keys()),
        key="cf_manage_select",
    )
    formula_id = options[selected_label]
    rec = get_formula(formula_id)
    if rec is None:
        st.error("Formula not found.")
        return

    if rec.is_draft:
        st.markdown("**Status:** **Draft (validating) — not on the Analyst page yet**")
    else:
        st.markdown(f"**Status:** {rec.status_label}")
    st.markdown(
        f"**Key:** `{rec.test_key}` · **Category:** "
        f"{all_sample_categories(include_inactive=True).get(rec.category, rec.category)}"
    )
    from services.formula_layouts import formula_layout_filename

    layout_name = formula_layout_filename(rec.id)
    st.markdown(
        f"**Version:** v{rec.current_version_no} · **Label:** {rec.version_label} · "
        f"**Kind:** {rec.formula_kind} · **Base test:** `{rec.base_test_key}`"
    )
    if layout_name:
        st.markdown(f"**Word layout:** {layout_name}")
    render_section_title("Formula display")
    st.markdown(formula_display_preview_html(rec.formula_display or "—"), unsafe_allow_html=True)
    if rec.expression:
        render_section_title(
            "Math expression",
            "One-word labels such as Protein, Carbohydrate, and Fat are allowed here.",
        )
        st.code(rec.expression, language=None)

    if rec.inputs:
        st.dataframe(
            [
                {
                    "Key": i.field_key,
                    "Source": (
                        f"Previously calculated ({i.source_test_key})"
                        if (i.source_test_key or "").strip()
                        else "Abbreviation"
                    ),
                    "Label": i.label,
                    "Unit": i.unit or "—",
                    "Required": "Yes" if i.required else "No",
                }
                for i in rec.inputs
            ],
            use_container_width=True,
            hide_index=True,
        )

    if not rec.is_validated:
        if rec.formula_kind == FORMULA_KIND_EXPRESSION:
            _render_validation_wizard(rec, actor, f"cf_manage_{rec.id}")
        else:
            _render_draft_activation(rec, actor, f"cf_manage_{rec.id}")
        render_section_title(
            "Edit draft definition",
            "Open this box to change the math expression.",
        )
        with st.expander("Edit draft definition", expanded=False):
            _render_edit_form(rec, actor, require_reason=False)
    elif rec.is_active:
        with st.expander("Edit formula (new version — resets validation)", expanded=False):
            _render_edit_form(rec, actor, require_reason=True)

        if st.button("Deactivate formula", key="cf_deactivate_btn"):
            try:
                deactivate_formula(formula_id, actor=actor)
                st.success("Formula deactivated.")
                st.rerun()
            except Exception as exc:  # noqa: BLE001
                st.error(str(exc))
    else:
        st.warning("This formula is deactivated and cannot be edited.")

    versions = list_versions("custom_formulas", str(formula_id), limit=10)
    if versions:
        with st.expander("Version history", expanded=False):
            for v in versions:
                st.caption(
                    f"v{v.version_no} — {v.user_name} — {v.created_at:%Y-%m-%d %H:%M} — "
                    f"{v.edit_reason}"
                )


def _render_edit_form(rec: CustomFormula, actor, *, require_reason: bool = True) -> None:
    edit_reason = ""
    if require_reason:
        edit_reason = edit_reason_field(key=f"cf_edit_reason_{rec.id}")

    name = st.text_input("Test name *", value=rec.name, key=f"cf_edit_name_{rec.id}")
    method = st.text_input("Method", value=rec.method, key=f"cf_edit_method_{rec.id}")
    unit = st.text_input("Unit", value=rec.unit, key=f"cf_edit_unit_{rec.id}")
    formula_display = _render_formula_display_field(
        key=f"cf_edit_display_{rec.id}",
        value=rec.formula_display,
    )
    expression = st.text_input(
        "Expression *",
        value=rec.expression,
        key=f"cf_edit_expr_{rec.id}",
        help="Use the abbreviation (W, W1) or the previously calculated test key (protein, total_fat).",
    )
    use_dry = st.checkbox(
        "Apply dry-basis conversion",
        value=rec.use_dry_basis,
        key=f"cf_edit_dry_{rec.id}",
    )
    moisture_key = st.text_input(
        "Moisture input field key",
        value=rec.moisture_input_key or "",
        key=f"cf_edit_moisture_key_{rec.id}",
    )

    rows = [
        {
            "field_key": i.field_key,
            "label": i.label,
            "unit": i.unit,
            "source_test_key": i.source_test_key,
        }
        for i in rec.inputs
    ]
    count_key = f"cf_edit_field_count_{rec.id}"
    if count_key not in st.session_state:
        st.session_state[count_key] = max(1, len(rows))
    count = _render_input_editor(
        f"cf_edit_{rec.id}",
        rows,
        count_key,
        category=rec.category,
        exclude_test_key=rec.base_test_key or rec.test_key,
    )

    from services.formula_layouts import formula_layout_filename

    layout_upload, layout_remove = _render_layout_uploader(
        f"cf_edit_layout_{rec.id}",
        formula_layout_filename(rec.id),
    )

    if st.button("Save changes", key=f"cf_edit_save_{rec.id}"):
        try:
            if require_reason:
                require_edit_reason(edit_reason)
            else:
                edit_reason = edit_reason or "Draft definition update"
            inputs = _read_input_rows(
                f"cf_edit_{rec.id}",
                count,
                expression=expression,
                formula_kind=rec.formula_kind,
            )
            updated = update_formula(
                rec.id,
                name,
                method,
                unit,
                formula_display,
                expression,
                inputs,
                edit_reason,
                use_dry_basis=use_dry,
                moisture_input_key=moisture_key or None,
                actor=actor,
            )
            _store_formula_layout(updated.id, layout_upload, remove=layout_remove)
            st.success("Formula updated. Validation trials were reset if the definition changed.")
            st.rerun()
        except Exception as exc:  # noqa: BLE001
            st.error(str(exc))
