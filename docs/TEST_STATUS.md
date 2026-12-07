# Pytest status record (`run_tests.bat`)

Command (see [`run_tests.bat`](../run_tests.bat)):

1. Requires **Docker Postgres on port 5433** (batch exits with error if DB is down).
2. `pytest -m "not app_preview"` → `tests/reports/junit_main.xml`
3. `pytest -m app_preview` → `tests/reports/junit_app.xml` (mandatory app smoke)
4. `scripts/write_test_run_report_docx.py` → **[docs/TEST_RUN_LAST.docx](TEST_RUN_LAST.docx)**

Last updated: 2026-10-05 (micro layout template + water printable-width caps).

## Latest run report

After each `run_tests.bat`, open **[docs/TEST_RUN_LAST.docx](TEST_RUN_LAST.docx)** for a Word summary (includes an **App document preview** section). Raw JUnit: `tests/reports/junit_main.xml` and `tests/reports/junit_app.xml`.

## Canonical app preview (`app_flow`)

On successful `run_tests.bat`, **`tests/output_preview/app_flow/{food,water,micro}/`** is updated with **CTR + protocol + final report** (DOCX and PDF) for each category using **realistic** sample data (food: Jaggery panel; water: 13 tests; micro: 6 tests). Each folder includes **`manifest.json`** and **`{category}_*_latest.pdf`** for quick open. See [`docs/test-cases/09_DOCUMENT_PREVIEW.md`](test-cases/09_DOCUMENT_PREVIEW.md). Dummy GST rows are **deleted** after [`test_complete_document_preview_bundle_all_categories`](../tests/integration/test_app_document_bundle.py) (`@pytest.mark.app_preview`); **files stay on disk**.

Requires **Microsoft Word or LibreOffice** for PDF (batch fails if conversion fails).

If many **protocol_flow** tests fail with `NameError` on helpers, ensure `tests/unit/protocol_flow/helpers.py` re-exports `docx_assertions` (incomplete split from the old monolithic `test_protocol_flow.py`).

## Food final report template

Food chemical final reports fill [`reference/Food_Final_Report_Template.docx`](../reference/Food_Final_Report_Template.docx): page 1 for with-logo tests, page 2 for without-logo tests (page 2 omitted when not needed). Column widths and customer boxes come from the template; the app only inserts or removes **test rows** vertically. Reviewer edits **Specification** (per test) and **Remark** in section 6 before generating.

## Micro protocol template

Analyst micro protocols use fill-in-place on [`reference/Micro Protocol_template.docx`](../reference/Micro%20Protocol_template.docx) (letterhead, results table, optional disclaimer table in the same file). Values only — no merge from `Micro Protocol.docx`.

**Smoke file (step 4, no Postgres):** [`tests/output_preview/app_flow/micro/protocol/Micro_Protocol_smoke_latest.docx`](../tests/output_preview/app_flow/micro/protocol/Micro_Protocol_smoke_latest.docx) (and `.pdf` when Word/LibreOffice is available) is refreshed by `tests/unit/test_micro_protocol_docx.py`. Full **LAB-APP-*** micro bundle still requires step 5 (`app_preview`) and Postgres.

## Water reference (2026-09-30)

Water template **11-table** index map in `protocol_docx`.

## Water reference parity

Water protocols load [`reference/Water protocol 2025.docx`](reference/Water%20protocol%202025.docx) (**11 body tables**, indices 0–10). Table index constants (`WATER_REF_TABLE_*`, `WATER_REF_MICRO_*`) live in [`services/protocol_docx.py`](../services/protocol_docx.py). Audit: `python scripts/audit_water_template_tables.py`.

Layout expectations: horizontal magnesium calculation line in Readings, 3-line signature blocks, **no** appended disclaimer. Repeat `Protocol No` mini-tables are optional (skipped in tests when absent).

## Summary

| Category | Approx. count | Notes |
|----------|---------------|--------|
| Collected (`not app_preview`) | ~640+ | App preview deselected in step 4 |
| Unit (`tests/unit/`) | ~570+ | No PostgreSQL; protocol tests write **DOCX only** |
| Integration | ~70+ | Requires Docker Postgres on port **5433** |

## Not run by `run_tests.bat`

| Item | Reason |
|------|--------|
| Manual Streamlit QA | [`MANUAL_PDF_QA.md`](MANUAL_PDF_QA.md) — not automated |

## Other document preview folders (optional)

| Output folder | Requires | Tests |
|---------------|----------|--------|
| **`tests/output_preview/app_flow/`** | **Postgres + PDF** | **`app_preview` in run_tests.bat (mandatory)** |
| `tests/output_preview/ctr/` | Postgres for multi-sample | `test_report_preview.py` (CTR-only layout) |

If Postgres is not running, **`run_tests.bat` stops at step 3** with an error (it no longer completes with only unit tests).

**PDF locked in Explorer/Word:** preview writers use a timestamped alternate filename if the target PDF is open (`write_preview_bytes`).

Water page-1 **sample info** (body table 0) is generated as **4 columns** (label \| value \| label \| value); protocol identity stays in the section header table.

## Skipped when PostgreSQL is down

Fixture [`require_db`](../tests/conftest.py) skips with: *PostgreSQL not available — start docker compose to run integration tests*.

Includes:

- [`tests/integration/test_app_document_bundle.py`](../tests/integration/test_app_document_bundle.py)
- [`tests/integration/test_custom_formulas_db.py`](../tests/integration/test_custom_formulas_db.py), [`tests/integration/test_admin_formula_permissions_db.py`](../tests/integration/test_admin_formula_permissions_db.py)
- [`tests/test_analyst_workflow.py`](../tests/test_analyst_workflow.py) (integration DB tests)
- [`tests/test_report_preview.py`](../tests/test_report_preview.py)
- All `tests/integration/test_*_db.py`

## Permanent `@pytest.mark.skip` in protocol flow tests

Obsolete permanently skipped food protocol tests were removed from [`tests/unit/test_protocol_flow.py`](../tests/unit/test_protocol_flow.py). That file has **no** `@pytest.mark.skip` decorators; only `@pytest.mark.skipif` (missing templates) remains.

## Conditional skips (`skipif`)

- **Water template missing** — [`TestWaterProtocolGeneration`](../tests/unit/test_protocol_flow.py) and related layout tests if [`reference/Water protocol 2025.docx`](../reference/Water%20protocol%202025.docx) is absent.
- **Nutrition template missing** — food protocol classes if Basic Nutrition template absent.
- **Reference docx missing** — [`test_water_report_docx.py`](../tests/unit/test_water_report_docx.py), [`test_micro_protocol_docx.py`](../tests/unit/test_micro_protocol_docx.py).

## Common failure causes

| Cause | Symptom | Where |
|-------|---------|--------|
| Word/LibreOffice unavailable or busy | `require_pdf` failure with install message | Integration protocol previews, `test_app_document_bundle` |
| Reference template changed | Water grid/identity/footer tests fail | `test_water_*`, micro grid tests |
| Postgres state | Integration DB tests fail (not skip) | `test_*_db.py` |
| `WATER_REF_REPEAT_HEADER_INDICES` empty | `test_water_keeps_repeat_protocol_header_tables` → `assert []` | [`constants.py`](../services/protocol_docx/constants.py); audit water template |
| Food PDF remark | `test_food_without_package_type_uses_standard_food_remark` | Standard food remark; CTR Parameters do not switch paths |

After the protocol-flow helper restore (2026-10-05), a typical unit run is **~560 passed / ~12 failed** (mostly water layout + one PDF remark), not the ~48 failures seen when helpers were missing (`NameError` on `_table_grid_col_twips`, etc.).

## Word vs PDF artifacts

| Test area | DOCX | PDF |
|-----------|------|-----|
| `tests/unit/test_protocol_flow.py` | Yes (in-memory / optional tmp) | No |
| Integration dummy / analyst workflow / app_flow | Yes | Yes, when Word/LibreOffice succeeds |
| Streamlit Analyst generate | Yes | Yes via `generate_protocol_documents` |

## Useful commands

```text
pytest tests/unit/test_protocol_flow.py -k water -q
pytest tests/integration/test_app_document_bundle.py -q
pytest tests/integration/test_custom_formulas_db.py tests/integration/test_admin_formula_permissions_db.py -q
pytest -m "not app_preview" -ra --tb=short -q
```

The last command prints a skip/fail summary (`-ra`) after a full local run.
