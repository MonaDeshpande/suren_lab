# Reception / CTR — Test Cases

**Module:** Customer Test Request intake  
**Related code:** `pages/1_Reception.py`, `ui/components.py`, `services/requests.py`, `services/customers.py`, `services/test_packages.py`, `services/ctr_pdf.py`, `services/docx_filler.py`, `services/docx_to_pdf.py`  
**Access:** `admin`, `reception`

**UI layout (sample intake):**
- **New request flow:** sample category → sample table → package tests (report format + with-logo / without-logo multiselects) → customer lookup & details → request header fields → lab workflow.
- **Test package (product):** on **New sample registration**, each **Apply package to sample table** fills row 1 when empty, then adds each selected product as the next Sr. No (2, 3, …) without clearing prior rows; **Apply the same package again** for another batch/packing (separate Code/batch no. and Sample qty. per Sr.). **Water / Micro / other categories:** use **+** on the sample table and set the **Category** column on the same CTR (mixed categories, TC-REC-037). Switching to **Edit existing request** clears the new-intake draft (by design); other workspaces do not.
- **Printed CTR blocks:** customer details, request header fields, and the 5-column sample table match LLP.docx. **Lab Code** (`SLS/26/306`) is entered **once per request**; each sample uses the same base with `/01`, `/02`, … on IDs and the verification checklist (not re-typed per Sr.). Code/batch no. is optional customer reference per row. Food **Parameters** column shows the package type label (FSSAI, Basic Nutrition, Detailed Nutrition, or custom text for Other) for CTR printing only — it does **not** limit which tests reception can select (mixed FSSAI and nutrition-panel tests on one sample is allowed). Full test names appear in the list below the sample table on the CTR. **Storage temperature** is chosen from a dropdown (2°C to 8°C, 4°C, Room Temp, or Other with free text). **Mode of report delivery** allows multiple selections (Collect, Courier, Email/Whatsapp).
- **Lab workflow (not printed):** per-row Sample ID preview (derived from Lab Code), protocol number, assigned analyst, and **Sample verification** checklist inputs. **Water** and **Micro** rows always appear here with **fixed tests assigned automatically**; reception enters protocol no., analyst(s) (water: chemical + micro), and per-sample test request details. Report format for Food is chosen in the **Sample & test selection** block.
- **Generated CTR layout:** page 1 = request header; each sample gets its own page (one-row sample table + tests list below); final page(s) = per-sample **Sample Verification Checklist** (Sr No / Particulars / Remark).

---

## TC-REC-001 — Save CTR happy path (single sample)

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Positive |
| **Preconditions** | Logged in as reception; DB connected |
| **Steps** | 1. Enter sample name (e.g. Jaggery); select report format and ≥1 test from the product package. 2. Fill customer: name, GST, contact person, contact number, email. 3. Set request date (today). 4. **Save & Generate Form**. |
| **Expected** | Save succeeds; sample code shown (`SLS/26/306` for single sample); PDF download available; status of sample `pending`. |
| **Postconditions** | Rows in `customers`, `test_requests`, `request_samples`; audit `request.save` and `report.ctr` (if PDF OK). |

---

## TC-REC-002 — Multi-sample CTR

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Positive |
| **Steps** | Set Lab Code `SLS/26/306`; add 3 sample rows with names + catalog tests; save. |
| **Expected** | Three sample codes: `SLS/26/306/1`, `SLS/26/306/2`, `SLS/26/306/3`. |

---

## TC-REC-003 — Validation: missing customer name

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Negative |
| **Steps** | Leave customer name blank; fill other required fields; save. |
| **Expected** | Error: Customer details (name) are required. No DB save. |

---

## TC-REC-004 — Validation: missing GST

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Negative |
| **Steps** | Omit GST; save. |
| **Expected** | Error: GST number is required. |

---

## TC-REC-005 — Validation: missing contact person / number / email

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Negative |
| **Steps** | Separately omit contact person, then number, then email. |
| **Expected** | Matching required-field errors for each. |

---

## TC-REC-006 — Validation: missing request date

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Negative |
| **Steps** | Clear date if possible; save. |
| **Expected** | Error: Date is required. |

---

## TC-REC-007 — Validation: no sample rows

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Negative |
| **Steps** | Leave all sample rows empty; save. |
| **Expected** | Error: Add at least one sample row. |

---

## TC-REC-008 — Validation: sample name missing

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Negative |
| **Steps** | Fill batch/qty but leave sample name empty with tests selected (or equivalent non-empty row without name). |
| **Expected** | Error for that Sr. No requiring sample name. |

---

## TC-REC-009 — Validation: no catalog tests and no parameters

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Negative |
| **Steps** | Sample with name but no catalog tests and empty parameters. |
| **Expected** | Error: select at least one catalog test. |

---

## TC-REC-010 — Empty sample rows skipped

| Field | Value |
|-------|-------|
| **Priority** | P1 |
| **Type** | Boundary |
| **Steps** | Fill sample 1; leave sample 2 completely blank; save. |
| **Expected** | Only sample 1 saved; no error for blank trailing row. |

---

## TC-REC-011 — Customer upsert by GST

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Positive |
| **Steps** | 1. Save CTR with GST `27AAAAA0000A1Z5`, name Company A. 2. Save another CTR same GST, updated name/contact. |
| **Expected** | One permanent customer; fields updated; GST stored uppercase; audit `customer.upsert`. |

---

## TC-REC-012 — Customer search / picker

| Field | Value |
|-------|-------|
| **Priority** | P1 |
| **Type** | Positive |
| **Preconditions** | Existing customers in DB |
| **Steps** | Search by partial GST or name; select existing customer. |
| **Expected** | Form fields populate from selected customer. Empty search may show recent customers. |

---

## TC-REC-013 — Sample code format (lab-code derived)

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Boundary |
| **Steps** | Set Lab Code `SLS/26/306`; save one sample; then save a CTR with two samples using the same lab code. |
| **Expected** | Single sample → `SLS/26/306`; two samples → `SLS/26/306/1` and `SLS/26/306/2`. **Lab workflow** previews IDs live before save. |

---

## TC-REC-014 — Single sample uses lab code without suffix

| Field | Value |
|-------|-------|
| **Priority** | P1 |
| **Type** | Boundary |
| **Steps** | Set Lab Code `SLS/26/307`; add one sample row; save. |
| **Expected** | Sample code equals lab code exactly: `SLS/26/307` (no `/1` suffix). |

---

## TC-REC-015 — Shared catalog applies to all samples

| Field | Value |
|-------|-------|
| **Priority** | P1 |
| **Type** | Positive |
| **Steps** | Select Moisture + Total ash; add two sample names; save. |
| **Expected** | Both samples store same selected test keys / display names. |

---

## TC-REC-016 — Sample expires_at is ~50 days

| Field | Value |
|-------|-------|
| **Priority** | P1 |
| **Type** | Positive |
| **Steps** | Save CTR; inspect DB `request_samples.expires_at` (or note creation time). |
| **Expected** | `expires_at` ≈ `created_at + 50 days`. Initial status `pending`. |

---

## TC-REC-017 — PDF generated with stamp

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Positive |
| **Steps** | After successful save, download filled PDF. |
| **Expected** | PDF downloads; contains customer/sample data; generated-by / datetime stamp present when implemented. |

---

## TC-REC-018 — DOCX optional / PDF still OK

| Field | Value |
|-------|-------|
| **Priority** | P1 |
| **Type** | Boundary |
| **Preconditions** | Missing Word template or Word conversion failure possible |
| **Steps** | Save CTR; attempt Word download. |
| **Expected** | If DOCX fails, PDF still available; user sees warning for Word, not total failure. |

---

## TC-REC-019 — Lab code and optional fields persist

| Field | Value |
|-------|-------|
| **Priority** | P2 |
| **Type** | Positive |
| **Steps** | Fill lab code, service type Urgent, delivery mode (one or more of Collect / Courier / Email/Whatsapp), storage temperature (dropdown: 2°C to 8°C, 4°C, Room Temp, or Other with custom text), payment remarks; save. |
| **Expected** | Values stored on `test_requests` and appear on generated form / reviewer reception block. |

---

## TC-REC-020 — Parameters-only path (no catalog keys)

| Field | Value |
|-------|-------|
| **Priority** | P2 |
| **Type** | Positive |
| **Notes** | If UI allows free-text parameters without catalog, validator accepts when parameters non-empty. |
| **Expected** | Save OK; `tests_json` may be null; analyst may see full catalog fallback. |

---

## TC-REC-021 — Edit existing CTR requires reason

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Positive |
| **Preconditions** | Saved CTR in DB |
| **Steps** | Open **Edit existing request** tab; search and select request; change lab code or sample name; enter edit reason (≥10 chars); save. |
| **Expected** | Request updated; audit `request.update` with edit reason; version row in `entity_versions`; CTR PDF regenerates. |

---

## TC-REC-022 — Edit blocked without reason

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Negative |
| **Steps** | Edit existing request; leave edit reason blank or &lt;10 chars; save. |
| **Expected** | Save blocked with validation error; no DB change. |

---

## TC-REC-023 — Customer update on new CTR requires reason

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Positive |
| **Steps** | Pick existing customer (or reuse GST); change name/address; provide edit reason; save new CTR. |
| **Expected** | Customer updated; audit `customer.update`; version snapshot saved; new request still created. |

---

## TC-REC-025 — Analyst assignment required per sample

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Negative |
| **Steps** | Save CTR with sample name/code/tests but no analyst selected in **Lab workflow**. |
| **Expected** | Error: assign an analyst; no DB save. |

---

## TC-REC-024 — Sample code locked after analyst starts

| Field | Value |
|-------|-------|
| **Priority** | P1 |
| **Type** | Negative |
| **Preconditions** | Sample with status `in_progress` or later |
| **Steps** | Edit request; attempt to change locked sample code or remove row. |
| **Expected** | Update rejected with clear error; UI warns which codes are locked. |

---

## TC-REC-026 — Report format per sample

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Positive |
| **Steps** | On a sample row, choose **A — With Logo**, **B — Without Logo**, or **Both**. Save CTR. |
| **Expected** | `report_format` stored on `request_samples`; post-save table shows format label. Default for new rows: A — With Logo. |

---

## TC-REC-027 — Both format: logo sets from package

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Positive |
| **Preconditions** | Food test package defines both with-logo and without-logo test lists (disjoint) |
| **Steps** | Select **Both** report format on a sample row whose package has both sets. Save. |
| **Expected** | After product name resolves or **Apply package**, **Tests with logo** and **Tests without logo** multiselects are **pre-filled from the package's saved WL/NWL lists** (full food catalog remains the option pool). Reception may **remove** tests only if needed; re-selecting the whole package is not required. `tests_with_logo_json` and `tests_without_logo_json` store the chosen keys; `tests_json` is the union for analyst work (one checklist row per sample on Analyst). **Parameters** (FSSAI / Basic Nutrition / etc.) is CTR labeling only and does not limit which tests appear in the multiselects. |

---

## TC-REC-028 — Both format validation (package sets)

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Negative |
| **Steps** | Select **Both** when the resolved package has only with-logo tests (no without-logo set), or only without-logo tests. Save. |
| **Expected** | Validation error; no DB save. |

---

## TC-REC-029 — Create Food test package (dual logo sets)

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Positive |
| **Preconditions** | Logged in as reception; DB connected |
| **Steps** | Open **Test packages** tab. Enter product name (e.g. Jaggery), test type FSSAI, select **With logo tests** and **Without logo tests** (no overlap). **Create package**. |
| **Expected** | Rows in `sample_test_package_tests` with `logo_scope` `with_logo` / `without_logo`; version 1; audit `package.create`. |

---

## TC-REC-030a — Apply package pre-fills intake test lists

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Positive |
| **Preconditions** | Active product-memory package with saved with-logo and without-logo test keys |
| **Steps** | **Apply package to sample table** (or enter matching product name). Inspect WL/NWL multiselects without manually selecting every test. |
| **Expected** | Selected keys match the package's saved WL/NWL defaults, not the entire food catalog. Optional trim only. |

---

## TC-REC-030 — CTR Food row resolves package tests

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Positive |
| **Preconditions** | Package exists for Jaggery + FSSAI |
| **Steps** | New CTR → **Sample table** Food row: name **Jaggery**, Parameters **FSSAI**; **Lab workflow**: sample code, analyst, report format. Save. |
| **Expected** | Tests auto-loaded from package; CTR **Parameters** column shows **FSSAI** (or selected label); `package_id` and `package_version_no` stored; product name **Jaggery** is the sample name only. |

---

## TC-REC-031 — Missing package blocks save

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Negative |
| **Steps** | Food row with sample name + Parameters (test type) but no matching active package. Save. |
| **Expected** | Validation error directing user to **Test packages** tab; no DB save. |

---

## TC-REC-032 — Package update creates version

| Field | Value |
|-------|-------|
| **Priority** | P1 |
| **Type** | Positive |
| **Steps** | Edit package tests with edit reason ≥10 chars. Save. |
| **Expected** | `current_version_no` increments; prior state in `entity_versions`; **Compare versions** shows added/removed tests highlighted. |

---

## TC-REC-033 — Package version pinned on sample

| Field | Value |
|-------|-------|
| **Priority** | P1 |
| **Type** | Positive |
| **Steps** | Save CTR using package v1. Update package to v2. Re-open saved CTR. |
| **Expected** | Sample still references `package_version_no` from intake (v1 tests unchanged on that row). |

---

## TC-REC-034 — Activate deactivated package

| Field | Value |
|-------|-------|
| **Priority** | P1 |
| **Type** | Positive |
| **Preconditions** | Inactive Food test package exists; no other active package for same product + type |
| **Steps** | Open **Test packages** → select inactive package → enter edit reason ≥10 chars → **Activate package**. |
| **Expected** | `is_active = TRUE`; package resolves at CTR intake; audit `package.activate`; version snapshot archived. |

---

## TC-REC-035 — Sample shows package defined / not defined

| Field | Value |
|-------|-------|
| **Priority** | P1 |
| **Type** | Positive |
| **Steps** | On New/Edit CTR, enter Food sample name + Parameters. Observe **Package assignment** block per row. Save request and review post-save sample table. |
| **Expected** | Row shows **Defined** / **Not defined** / **Inactive** with package `#id`, version, and WL/NWL detail; saved table includes **Package**, **Pkg version**, and **Package status** columns. Edit mode shows **Intake package** pinned version when reopening a saved CTR. |

---

## TC-REC-036 — Micro category auto-assigns 6 tests

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Positive |
| **Preconditions** | Logged in as reception |
| **Steps** | Select sample category **Micro**; fill customer + sample name; assign analyst + protocol no; save. |
| **Expected** | All 6 microbiological tests auto-assigned (TPC, T.coliform, E. Coli, Salmonella, S. aureus, Yeast and Mould). No Parameters package selection. Sample status `pending`. |
| **Automated** | `test_validation.py::test_micro_category_with_bundle_ok`, `test_formulas.py::test_micro_tests_count` |

---

## TC-REC-037 — Multi-type CTR, same customer (with/without logo)

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Positive / Regression |
| **Preconditions** | Logged in as reception; DB connected; two distinct analysts available for water row |
| **Steps** | 1. Select one customer (e.g. ABC Foods Pvt Ltd). 2. Set Lab Code `SLS/26/900`. 3. Add five sample rows under the same CTR: **Water** (Potable Water), **Micro** (Cooked Food: Paneer Gravy), **Food with logo** (Jaggery, format A), **Food both** (Jaggery, format A+B with WL/NWL tests from package), **Cattle Feed** (Cattle Feed Mix). 4. Assign analysts, protocol numbers, and complete verification checklist per row. 5. Use mixed storage temperatures including **Other** free text (e.g. 25). 6. **Save & Generate Form**; download CTR PDF and DOCX. |
| **Expected** | Five sample codes `SLS/26/900/01` … `/05`; per-row category stored; food row 3 `with_logo`, row 4 `both` with separate WL/NWL sets; `verify_sample_code` auto-filled from derived sample code; storage values show `°C` where applicable; CTR checklist uses `✓` not `X`; PDF and DOCX downloadable. |
| **Automated** | `tests/test_db_integration.py` (DB persistence), `tests/test_report_preview.py::test_ctr_multi_sample_document_bundle_writes_preview` and `test_ctr_preview_from_db_round_trip` (CTR via `generate_ctr_documents`: ReportLab PDF with lab header/footer + Word DOCX with CTR template letterhead → `tests/output_preview/ctr/`) |

---

## Known gap (exploratory)

| ID | Note |
|----|------|
| TC-REC-EXP-01 | UI may mark Address with `*`; `validate_request` does **not** require address — document actual behaviour. |
| TC-REC-EXP-02 | No GST format / checksum validation. |
