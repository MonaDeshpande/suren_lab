# Custom formulas (Admin)

**Module:** Admin → Custom formulas  
**Service:** [`services/custom_formulas.py`](../../services/custom_formulas.py)  
**UI:** [`ui/custom_formulas_panel.py`](../../ui/custom_formulas_panel.py)

Custom tests are scoped by **sample category only** (Food, Water, Micro, or an admin-defined category such as Pharma). CTR **Parameters** / package type do **not** gate custom formulas.

---

## TC-CF-001 — Prerequisites

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Environment |

| Requirement | Why |
|-------------|-----|
| Admin login | Custom formulas panel |
| Docker Postgres | Drafts and validation stored in DB |

---

## TC-CF-002 — Create draft (Food / Water / Micro)

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Manual + automated |

### Steps

1. Admin → **Custom formulas** → **Create formula**.
2. Choose category **Food**, **Water**, or **Micro** (no package/parameters field).
3. Enter test name, formula display, expression, input keys.
4. **Save draft & start validation**.

### Expected

- Draft saved; `test_key` assigned; not visible in Analyst catalog until activated.
- Automated: [`tests/integration/test_custom_formulas_db.py::test_draft_not_in_catalog_until_activated`](../../tests/integration/test_custom_formulas_db.py)

---

## TC-CF-003 — Create draft (Other category)

| Field | Value |
|-------|-------|
| **Priority** | P1 |
| **Type** | Manual + automated |

### Steps

1. Category **Other (new category…)**.
2. Enter key (e.g. `pharma`) and label (e.g. `Pharma`).
3. Save draft and complete validation.

### Expected

- Category row in `sample_categories`; formula scoped to that key.
- Automated: `test_custom_formula_with_new_category`

---

## TC-CF-004 — Six validation trials

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Manual + automated |

### Rules

| Trials | Mode |
|--------|------|
| 1–3 | Calculator first — enter inputs + your calculator answer; app shows answer for comparison |
| 4–6 | App first — app shows answer; enter matching calculator result |

Progress checklist shows 6 steps. All must match before **Activate**.

### Expected

- Automated: `test_six_trials_record_modes_in_order`, `test_admin_can_create_draft_but_not_activate_until_validated`

---

## TC-CF-005 — Mismatch resets trials

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Automated |

Wrong calculator answer on any trial clears all completed trials.

### Expected

- `test_mismatch_resets_all_trials`

---

## TC-CF-006 — Activate → Reception and Analyst

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Manual + automated |

After activate, custom test appears in Reception custom-test picker and Analyst catalog for that **category**.

### Expected

- `custom_formulas_for_scope(category)` includes formula.
- `load_custom_lab_tests()` contains `test_key`.
- Water/micro: `test_custom_formula_visible_for_water_and_micro`

---

## TC-CF-007 — Deactivate / edit (copy-on-write)

| Field | Value |
|-------|-------|
| **Priority** | P1 |
| **Type** | Automated |

Validated edit with reason creates new version row; old row deactivated.

### Expected

- `test_validated_update_clones_row_and_deactivates_old`

---

## Limitations

New categories get **calculation + intake** via the shared catalog merge. Full **protocol / final report** templates are built for Food, Water, Micro, and Cattle Feed; other categories may need future template work.

---

## Related

- Sample categories (optional separate panel): [`ui/sample_categories_panel.py`](../../ui/sample_categories_panel.py)
- Built-in catalog math: [`05_FORMULAS.md`](05_FORMULAS.md)
