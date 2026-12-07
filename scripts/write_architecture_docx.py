"""
Generate docs/ARCHITECTURE_Application_Overview.docx — CSV-style system architecture.

Run from project root:
  python scripts/write_architecture_docx.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from validation.docx_util import (  # noqa: E402
    add_bullets,
    add_cover,
    add_heading,
    add_para,
    add_signature_block,
    add_table,
    new_document,
    save_document,
)
from validation.inventory import PROJECT_ROOT, SYSTEM_NAME, SystemInventory, build_inventory  # noqa: E402

DEFAULT_OUT = PROJECT_ROOT / "docs" / "ARCHITECTURE_Application_Overview.docx"

# Curated map: area → (path, responsibility, key entry points)
CODE_MAP: list[tuple[str, str, str, str]] = [
    (
        "Application shell",
        "app.py",
        "Login gate, DB health check, schema bootstrap, workspace launcher.",
        "main(); calls require_login(), ensure_schema(), delete_expired_samples().",
    ),
    (
        "Authentication",
        "services/auth.py",
        "Password hashing (bcrypt), login session, password change, bootstrap admin.",
        "authenticate(), get_session_user(), change_password(), ensure_default_admin().",
    ),
    (
        "UI access control",
        "ui/auth.py",
        "Streamlit login form, forced password change, page/role gates.",
        "require_login(), require_page_access(), require_role(), user_can_access_page().",
    ),
    (
        "Users & roles",
        "services/users.py",
        "Staff accounts: create, roles (max 2), activate, reset password.",
        "create_user(), set_user_roles(), deactivate_user(), list_users().",
    ),
    (
        "Admin workspace",
        "pages/4_Admin.py",
        "User management UI and audit log viewer.",
        "Streamlit page; uses services/users.py, services/audit.py.",
    ),
    (
        "Reception workspace",
        "pages/1_Reception.py",
        "Customer Test Request (CTR), sample rows, customer master, CTR download.",
        "Streamlit page; delegates to services/requests/, customers, samples, ctr_pdf.",
    ),
    (
        "Request intake",
        "services/requests/",
        "Validate and persist CTR: samples, codes, tests, packages.",
        "save_test_request(), validation in validation.py, persist.py.",
    ),
    (
        "Customers",
        "services/customers.py",
        "Permanent customer master (GST lookup, contacts).",
        "upsert_customer(), get_customer_by_gst(), list_customers().",
    ),
    (
        "Samples",
        "services/samples.py",
        "Sample rows, status, retention purge, report format flags.",
        "generate_sample_code(), delete_expired_samples(), SampleRecord helpers.",
    ),
    (
        "CTR documents",
        "services/ctr_pdf.py, docx_filler.py",
        "Filled CTR Word/PDF from template.",
        "generate_ctr_documents(), fill_docx_bytes().",
    ),
    (
        "Analyst workspace",
        "pages/2_Analyst.py",
        "Protocol header, worksheets, results, protocol PDF/DOCX.",
        "Streamlit page; protocol_store, protocol_pdf, formula_eval.",
    ),
    (
        "Protocol persistence",
        "services/protocol_store.py",
        "Protocol header and per-test result rows in PostgreSQL.",
        "upsert_protocol_header(), save_test_result(), load_protocol().",
    ),
    (
        "Food/water protocol DOCX",
        "services/protocol_docx/",
        "Fill reference protocol Word layouts (Jaggery, Nutrition, Water).",
        "fill_protocol_docx_bytes(), fill_water_protocol_docx_bytes().",
    ),
    (
        "Micro protocol DOCX",
        "services/micro_protocol_docx.py",
        "Fill Micro Protocol_template.docx in place.",
        "fill_micro_protocol_docx_bytes().",
    ),
    (
        "Protocol PDF wrapper",
        "services/protocol_pdf.py",
        "Orchestrates DOCX generation and PDF conversion.",
        "generate_protocol_documents(), generate_protocol_pdf_bytes().",
    ),
    (
        "Test catalog & formulas",
        "services/protocols/test_catalog/",
        "Lab test definitions, calculators, worksheet bindings.",
        "calculators.py, accessors.py; used by Analyst worksheets.",
    ),
    (
        "Formula engine",
        "services/formula_eval.py, custom_formulas.py",
        "Evaluate worksheet expressions; admin custom formulas in DB.",
        "evaluate_formula(); custom formula CRUD.",
    ),
    (
        "Reviewer workspace",
        "pages/3_Reviewer.py",
        "Review intake + results; edit report fields; generate final report.",
        "Streamlit page; reviewer_report.generate_reviewer_final_report().",
    ),
    (
        "Reviewer report orchestration",
        "services/reviewer_report.py",
        "Build final report options; route food/water/micro generators.",
        "generate_reviewer_final_report().",
    ),
    (
        "Final report — food",
        "services/test_report_food_docx.py",
        "Fill Food_Final_Report_Template.docx; PDF via docx2pdf.",
        "fill_food_test_report_docx_bytes(), generate_food_test_report_pdf_bytes().",
    ),
    (
        "Final report — water",
        "services/test_report_water_docx.py",
        "Template-first hybrid fill for Water test report_template.docx.",
        "fill_water_test_report_docx_bytes(), generate_water_test_report_pdf_bytes().",
    ),
    (
        "Final report — micro",
        "services/test_report_micro_docx.py",
        "Template-first fill for Micro Test Report_template.docx.",
        "fill_micro_test_report_docx_bytes(), generate_micro_test_report_pdf_bytes().",
    ),
    (
        "Word templates routing",
        "services/document_templates.py",
        "Paths to client reference DOCX; with/without logo; unified templates.",
        "final_report_template_path(), client_template_manifest().",
    ),
    (
        "DOCX layout utilities",
        "services/docx_layout/",
        "Tables, text, letterhead, combine sections, grid lock.",
        "load_template(), set_cell_text(), combine_docx_bytes(), set_report_footer().",
    ),
    (
        "PDF conversion",
        "services/docx_to_pdf.py",
        "Word or LibreOffice DOCX → PDF when available.",
        "try_convert_docx_to_pdf().",
    ),
    (
        "Database connection",
        "db/connection.py",
        "PostgreSQL via psycopg2; loads .env.",
        "get_db(), get_connection(), test_connection().",
    ),
    (
        "Schema migrations",
        "db/migrate.py, db/schema.sql",
        "Idempotent schema upgrades on app startup.",
        "ensure_schema(); baseline in schema.sql.",
    ),
    (
        "Audit trail",
        "services/audit.py",
        "Records who/when/what for write actions.",
        "log_from_user(), list_audit_entries().",
    ),
    (
        "Backup & recovery",
        "scripts/db_backup_common.py",
        "Docker pg_dump / pg_restore for laboratory DB.",
        "create_backup(), restore_backup(); launched via backup.bat / recover.bat.",
    ),
]

DOCUMENT_PIPELINES: list[tuple[str, str, str]] = [
    (
        "Customer Test Request (CTR)",
        "Reception saves request → services/requests → CTR Word body + letterhead.",
        "reference/Customer Test Request form LLP.docx, CTR_template.docx",
    ),
    (
        "Protocol — food (Jaggery / Nutrition)",
        "Analyst results → protocol_docx fills category-specific protocol DOCX.",
        "reference/Jaggery Protocol LLP.docx, Basic Nutrition Protocol 2026.docx",
    ),
    (
        "Protocol — water",
        "Water readings + micro section → fill_water_protocol_docx_bytes.",
        "reference/Water protocol 2025.docx (11-table layout)",
    ),
    (
        "Protocol — micro",
        "Micro analyst rows → fill_micro_protocol_docx_bytes (values only).",
        "reference/Micro Protocol_template.docx",
    ),
    (
        "Final report — food",
        "Reviewer options → unified Food template; with/without logo pages.",
        "reference/Food_Final_Report_Template.docx",
    ),
    (
        "Final report — water",
        "Results + limit overrides → template-first value fill.",
        "reference/Water test report_template.docx",
    ),
    (
        "Final report — micro",
        "Results + reviewer limits/method → template-first hybrid.",
        "reference/Micro Test Report_template.docx",
    ),
]

PYTEST_OVERVIEW: list[tuple[str, str, str]] = [
    (
        "Unit tests",
        "tests/unit/",
        "No PostgreSQL required. Formulas, DOCX layout, validation rules, protocol DOCX layout.",
    ),
    (
        "Protocol flow unit pack",
        "tests/unit/protocol_flow/",
        "Water, Jaggery, Nutrition protocol generation and layout assertions.",
    ),
    (
        "Integration tests",
        "tests/integration/",
        "Requires Docker Postgres (port 5433). DB CRUD, admin, samples, app flow helpers.",
    ),
    (
        "App document preview",
        "tests/integration/test_app_document_bundle.py",
        "Marker app_preview: CTR + protocol + final report per category; writes tests/output_preview/app_flow/.",
    ),
    (
        "Top-level integration",
        "tests/test_db_integration.py, test_report_preview.py, test_analyst_workflow.py",
        "Multi-sample CTR, category rules, analyst protocol checks with DB.",
    ),
]

LAUNCHERS: list[tuple[str, str]] = [
    ("run_app.bat", "Start Docker DB if needed; launch Streamlit on port 8510 (LAN enabled)."),
    ("stop_app.bat", "Stop Streamlit; leaves Postgres running."),
    ("create_table.bat", "Apply schema / table creation for new installs."),
    ("run_tests.bat", "Full regression (excludes app_preview in step 4); step 5 app_preview; writes docs/TEST_RUN_LAST.docx."),
    ("backup.bat", "GUI backup of PostgreSQL to a chosen folder (.dump file)."),
    ("recover.bat", "GUI restore from .dump into local Docker database."),
]


def build(
    inv: SystemInventory | None = None,
    *,
    out_path: Path | None = None,
) -> Path:
    if inv is None:
        inv = build_inventory(ROOT)
    doc = new_document()
    add_cover(
        doc,
        doc_title="Application Architecture Overview",
        doc_code="ARCH-001",
        generated_at=inv.generated_at,
        subtitle="For laboratory staff and Computer System Validation (CSV) review",
    )

    add_heading(doc, "1. Document control", 1)
    add_para(
        doc,
        f"This document describes the functional and technical architecture of "
        f"{SYSTEM_NAME}. It supports validation, training, and technical handover.",
    )
    add_table(
        doc,
        ["Item", "Reference"],
        [
            ("Test plan", "docs/test-cases/00_TEST_PLAN.md"),
            ("Feature traceability", "docs/test-cases/TRACEABILITY.md"),
            ("Pytest status", "docs/TEST_STATUS.md"),
            ("Backup / recovery SOP", "docs/SOP_Database_Backup_and_Recovery.docx"),
            ("Validation URS / IQ / OQ / PQ", "validation/generate_all.py (separate package)"),
            ("Last test run summary", "docs/TEST_RUN_LAST.docx (after run_tests.bat)"),
        ],
    )

    add_heading(doc, "2. Intended use", 1)
    add_para(
        doc,
        "The application is a laboratory information workflow system: Reception captures "
        "the Customer Test Request (CTR); Analyst completes protocol worksheets and "
        "calculations; Reviewer issues the Final Test Report (QSF 7.8.2). Sample "
        "categories include food, water, and micro. Data is stored in PostgreSQL; "
        "printable documents use Word templates under reference/.",
    )

    add_heading(doc, "3. System context", 1)
    add_para(doc, "High-level data flow:")
    add_bullets(
        doc,
        [
            "Staff browsers → Streamlit UI (app.py + pages/) → Python services layer → PostgreSQL 16 (Docker).",
            "Document output: services fill reference/*.docx → optional PDF via Microsoft Word or LibreOffice.",
            "Multi-user: host PC runs run_app.bat; other PCs use http://<host-ip>:8510.",
            "Operational backup: backup.bat writes pg_dump files; recover.bat restores into the same Docker database.",
        ],
    )

    add_heading(doc, "4. Functional architecture", 1)
    add_heading(doc, "4.1 Roles", 2)
    add_table(
        doc,
        ["Role", "Workspace", "Primary responsibilities"],
        [
            ("admin", "Admin + all pages", "User accounts, roles, audit log; admin role is exclusive."),
            ("reception", "Reception", "CTR, customer master (GST), sample codes, CTR PDF/DOCX."),
            ("analyst", "Analyst", "Protocol, worksheets, results; assigned samples only."),
            ("reviewer", "Reviewer", "Review data; generate final report; status reported."),
        ],
    )
    add_para(
        doc,
        "Each user may hold one or two roles (except admin). Page access is enforced in "
        "ui/auth.py (require_role / require_page_access).",
    )

    add_heading(doc, "4.2 End-to-end workflow", 2)
    add_bullets(
        doc,
        [
            "Admin creates users → staff change temporary password on first login.",
            "Reception saves CTR → samples with codes and tests; expires_at = now + 50 days.",
            "Analyst completes protocol → status in_progress / completed.",
            "Reviewer generates final report → status reported.",
            "Expired samples purged on app open (services/samples.delete_expired_samples) or CLI cleanup script.",
            "Report format (with logo / without / both) selects final-report template sections.",
        ],
    )

    add_heading(doc, "4.3 Audit and retention", 2)
    add_para(
        doc,
        "Meaningful write actions call services/audit.log_from_user. Sample rows expire "
        "after 50 days; customer master and users are permanent. See docs/test-cases/07_RETENTION_AUDIT.md.",
    )

    add_heading(doc, "5. Technical layers", 1)
    add_table(
        doc,
        ["Layer", "Location", "Purpose"],
        [
            ("Presentation", "app.py, pages/, ui/", "Streamlit screens, forms, RBAC gates."),
            ("Business logic", "services/", "Domain rules, document generation, formulas."),
            ("Data access", "db/", "Connection, migrations, schema.sql."),
            ("Templates", "reference/", "Client-editable Word masters (not in DB)."),
            ("Operations", "scripts/, *.bat", "Install, seed, backup, validation doc generators."),
            ("Configuration", ".env, docker-compose.yml", "DB credentials, Docker Postgres on host port "
             f"{inv.docker_host_port or '5433'}."),
        ],
    )

    add_heading(doc, "6. Code map (key modules)", 1)
    add_para(
        doc,
        "The table below lists primary modules and entry points. It is not an exhaustive "
        "list of every helper function.",
    )
    add_table(
        doc,
        ["Functional area", "Module path", "Responsibility", "Key entry points"],
        [(a, b, c, d) for a, b, c, d in CODE_MAP],
    )

    add_heading(doc, "6.1 Streamlit pages (from codebase scan)", 2)
    if inv.pages:
        add_table(
            doc,
            ["File", "Title", "Roles", "Summary"],
            [
                (p.filename, p.title, ", ".join(p.roles), p.summary[:120])
                for p in inv.pages
            ],
        )
    else:
        add_para(doc, "No pages/ directory entries found.")

    add_heading(doc, "7. Document generation pipelines", 1)
    add_table(
        doc,
        ["Document", "Processing", "Reference templates"],
        [(a, b, c) for a, b, c in DOCUMENT_PIPELINES],
    )
    add_para(
        doc,
        "Template paths and routing logic live in services/document_templates.py "
        "(final_report_template_path, client_template_manifest).",
    )

    add_heading(doc, "8. Data and configuration", 1)
    add_heading(doc, "8.1 PostgreSQL", 2)
    add_bullets(
        doc,
        [
            f"Docker image: {inv.docker_image or 'postgres:16-alpine'}.",
            f"Host port: {inv.docker_host_port or '5433'} → container 5432.",
            "Volume sls_pgdata persists data between restarts.",
            "Default database name: sls_lab (see .env.example).",
        ],
    )

    add_heading(doc, "8.2 What lives where", 2)
    add_table(
        doc,
        ["Store", "Contents"],
        [
            ("PostgreSQL", "Users, customers, requests, samples, protocol, results, audit, formulas."),
            ("reference/", "Word templates for CTR, protocols, final reports."),
            ("assets/", "Optional runtime logo for some PDF paths."),
            (".env", "Connection secrets and app title (not committed)."),
        ],
    )

    if inv.tables:
        add_heading(doc, "8.3 Database tables (schema.sql)", 2)
        add_table(
            doc,
            ["Table", "Purpose (from schema comments)", "Columns (count)"],
            [
                (t.name, (t.comment or "—")[:100], str(len(t.columns)))
                for t in inv.tables[:25]
            ],
        )
        if len(inv.tables) > 25:
            add_para(doc, f"… and {len(inv.tables) - 25} additional tables in db/schema.sql.")

    add_heading(doc, "9. Verification and validation (pytest)", 1)
    add_heading(doc, "9.1 How tests are run", 2)
    add_bullets(
        doc,
        [
            "run_tests.bat — requires Docker Postgres; runs pytest -m 'not app_preview', then app_preview.",
            "Outputs: tests/reports/junit_main.xml, junit_app.xml, docs/TEST_RUN_LAST.docx.",
            "Manual test cases: docs/test-cases/*.md (TC-IDs referenced in TRACEABILITY.md).",
            "Preview artifacts: tests/output_preview/ (especially app_flow/ after app_preview).",
        ],
    )

    add_heading(doc, "9.2 Test layers", 2)
    add_table(
        doc,
        ["Layer", "Path", "Description"],
        [(a, b, c) for a, b, c in PYTEST_OVERVIEW],
    )

    add_heading(doc, "9.3 Pytest markers", 2)
    add_table(
        doc,
        ["Marker", "Meaning"],
        [
            ("(default unit)", "tests/unit — no live database."),
            ("integration", "Requires PostgreSQL; skipped if DB down (tests/conftest.py require_db)."),
            ("app_preview", "Full CTR + protocol + final report smoke per category."),
            ("e2e", "Long service-layer demo; excluded from run_tests.bat."),
        ],
    )

    add_heading(doc, "9.4 Feature → automated tests (traceability excerpt)", 2)
    add_para(
        doc,
        "Full matrix: docs/test-cases/TRACEABILITY.md. Representative rows:",
    )
    trace_rows = inv.traceability[:35]
    if trace_rows:
        add_table(
            doc,
            ["Feature", "Manual TC-IDs", "Automated tests"],
            [(r.feature, r.manual_tc_ids, r.automated) for r in trace_rows],
        )
        if len(inv.traceability) > 35:
            add_para(
                doc,
                f"Remaining {len(inv.traceability) - 35} rows — see TRACEABILITY.md.",
            )

    add_heading(doc, "9.5 Key pytest modules by area", 2)
    add_table(
        doc,
        ["Area", "Example test modules"],
        [
            ("Authentication", "tests/unit/test_auth_rules.py"),
            ("RBAC / pages", "tests/unit/test_page_access.py, test_users_roles.py"),
            ("Admin / users DB", "tests/integration/test_users_admin_db.py"),
            ("CTR validation", "tests/unit/test_validation.py, test_reception_save.py"),
            ("Formulas", "tests/unit/test_formulas.py, test_formula_eval.py"),
            ("Protocol DOCX", "tests/unit/protocol_flow/, test_protocol_flow.py"),
            ("Micro protocol", "tests/unit/test_micro_protocol_docx.py"),
            ("Final reports", "test_food_report_docx.py, test_water_report_docx.py, test_micro_report.py"),
            ("Templates", "tests/unit/test_document_templates.py"),
            ("App bundle", "tests/integration/test_app_document_bundle.py"),
        ],
    )

    add_heading(doc, "10. Operational controls", 1)
    add_table(
        doc,
        ["Launcher", "Purpose"],
        LAUNCHERS,
    )
    add_bullets(
        doc,
        [
            "Edit Word templates in reference/ on the client PC; restart Streamlit to pick up changes.",
            "Database backup/recovery: follow docs/SOP_Database_Backup_and_Recovery.docx.",
            "Regenerate this architecture document: run_validation.bat / run_validation.py "
            "(or python scripts/write_architecture_docx.py).",
        ],
    )

    add_heading(doc, "11. Boundaries (out of scope for automated test plan v1)", 1)
    add_bullets(
        doc,
        [
            "Browser UI automation (Playwright / Selenium).",
            "Pixel-perfect PDF visual comparison (manual spot-check only).",
            "Performance, load, or penetration testing beyond basic RBAC checks.",
            "Server-side session registry or duplicate-login blocking.",
        ],
    )

    add_signature_block(doc)
    return save_document(doc, out_path or DEFAULT_OUT)


if __name__ == "__main__":
    path = build()
    print(f"Wrote {path}")
