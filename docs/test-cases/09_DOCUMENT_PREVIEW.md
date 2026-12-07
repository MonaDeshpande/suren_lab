# Document preview — CTR, protocol, final report

**Purpose:** See **exactly** how generated documents look after a full Reception → Analyst → Reviewer cycle (same Python services as the Streamlit app).

**Output folder:** `tests/output_preview/app_flow/{food,water,micro}/`

**Automated:** [`tests/integration/test_app_document_bundle.py`](../../tests/integration/test_app_document_bundle.py) (`@pytest.mark.app_preview`)

---

## TC-DOC-001 — Prerequisites

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Environment |

| Requirement | Why |
|-------------|-----|
| Docker Postgres on port **5433** | Saves CTR, results, reviewer report |
| **Microsoft Word** or **LibreOffice** | DOCX → PDF for protocol and final report |
| `pip install -r requirements.txt` | Test dependencies |

CTR PDF is generated via ReportLab (Word not required for CTR PDF only).

---

## TC-DOC-002 — Run complete cycle preview

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Automated + visual |

### Steps

1. `docker compose up -d`
2. From repo root:
   ```powershell
   pytest -m app_preview tests/integration/test_app_document_bundle.py -v -s
   ```
3. Open each category folder under `tests/output_preview/app_flow/`.

### Expected

- **food**, **water**, **micro** each have:
  - `manifest.json` (lab code, sample code, test keys, file paths)
  - `{category}_ctr_latest.pdf`, `{category}_protocol_latest.pdf`, `{category}_final_report_latest.pdf` (and matching `.docx`)
  - Subfolders `ctr/`, `protocol/`, `final_report/` with timestamped files
- Dummy GST test customer rows are **removed** from DB after the test; **files remain on disk**.

### Realistic sample data

| Category | Sample name | Tests saved |
|----------|-------------|-------------|
| Food | Jaggery | Parameters **FSSAI** (CTR label only); jaggery-style panel + **Both** report format |
| Water | Potable water | 11 chemical + 2 micro (13) |
| Micro | Paneer gravy | 6 micro tests |

Runtime: allow **~2–5 minutes** for the full bundle (water protocol is large).

---

## TC-DOC-003 — Visual checklist (per category)

| Field | Value |
|-------|-------|
| **Priority** | P1 |
| **Type** | Manual |

For each of **food**, **water**, **micro**:

1. **CTR PDF** — Customer block, lab code, sample table row, **Parameters** column text, verification checklist area.
2. **Protocol PDF** — Letterhead, page-1 summary with results, worksheet sections for saved tests.
3. **Final report PDF** — Customer/report header, result table, specifications; **food** with Both format may show with-logo and without-logo pages. On **food** final reports, **Report No** should appear on the **right** of the Date line (not grouped with Date on the left). **Food/micro** header/footer may use [`reference/final_report_header_footer_template.docx`](../../reference/final_report_header_footer_template.docx) when present. **Water** final report **body** (tables, row spacing, fonts) must match [`reference/Water test report_template.docx`](../../reference/Water%20test%20report_template.docx) — compare filled output to an unfilled export of that template.

Record pass/fail in your release notes; no automated pixel diff.

---

## TC-DOC-004 — Regression via run_tests.bat

| Field | Value |
|-------|-------|
| **Priority** | P0 |
| **Type** | Regression |

### Steps

1. Run **`run_tests.bat`** (requires Postgres + Word/LibreOffice).
2. Confirm step **app_preview** passes (`tests/reports/junit_app.xml`).
3. Re-open `tests/output_preview/app_flow/*/manifest.json` — `generated_at` should be recent.

### Expected

Same artifacts as TC-DOC-002; included in standard test batch.

---

## Related

- [`docs/MANUAL_PDF_QA.md`](../MANUAL_PDF_QA.md) — Streamlit UI download buttons (optional)
- [`docs/TEST_STATUS.md`](../TEST_STATUS.md) — `run_tests.bat` steps
- [`tests/output_preview/app_flow/README.md`](../../tests/output_preview/app_flow/README.md) — folder layout
