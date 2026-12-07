"""
Generate docs/ARCHITECTURE_Complete.docx — full functional and technical architecture.

Run from project root:
  python scripts/write_complete_architecture_docx.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from validation.code_scan import (  # noqa: E402
    CallableInfo,
    ModuleScan,
    build_complete_scan,
)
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
from validation.inventory import PROJECT_ROOT, SYSTEM_NAME, SystemInventory  # noqa: E402

# Reuse curated narrative from the CSV overview
from scripts.write_architecture_docx import (  # noqa: E402
    CODE_MAP,
    DOCUMENT_PIPELINES,
    LAUNCHERS,
    PYTEST_OVERVIEW,
)

DEFAULT_OUT = PROJECT_ROOT / "docs" / "ARCHITECTURE_Complete.docx"

OUT_OF_SCOPE = [
    "reference/backup/ — archived copies of older modules and templates.",
    "tmp/ — temporary inspection and one-off scripts.",
    "assets/ — scratch extraction utilities (not part of runtime).",
    "__pycache__/ — Python bytecode caches.",
    "validation/ — document generators for CSV pack; not loaded by Streamlit at runtime.",
]


def _callable_rows(items: list[CallableInfo]) -> list[tuple[str, str, str, str]]:
    rows: list[tuple[str, str, str, str]] = []
    for c in items:
        vis = "private" if c.is_private else "public"
        ret = c.returns or "—"
        rows.append((c.qualname, c.params or "—", ret, f"[{vis}] {c.summary}"))
    return rows


def _add_module_section(doc, mod: ModuleScan) -> None:
    add_heading(doc, mod.rel_path, 3)
    add_para(doc, mod.module_summary)
    if mod.parse_error:
        add_para(doc, f"Parse note: {mod.parse_error}")
        return

    if mod.classes:
        add_heading(doc, "Classes", 4)
        for cls in mod.classes:
            add_para(doc, f"{cls.name}: {cls.summary}", bold=True)
            if cls.methods:
                add_table(
                    doc,
                    ["Method", "Parameters", "Returns", "Description"],
                    _callable_rows(cls.methods),
                )

    if mod.functions:
        add_heading(doc, "Module-level functions", 4)
        add_table(
            doc,
            ["Function", "Parameters", "Returns", "Description"],
            _callable_rows(mod.functions),
        )

    if not mod.classes and not mod.functions:
        add_para(doc, "No top-level functions or classes (package or re-export module).")


def _add_modules_by_area(doc, modules: list[ModuleScan], prefix: str, title: str) -> None:
    subset = [m for m in modules if m.rel_path == prefix or m.rel_path.startswith(prefix + "/")]
    if not subset:
        return
    add_heading(doc, title, 2)
    for mod in subset:
        _add_module_section(doc, mod)


def build(
    *,
    out_path: Path | None = None,
    data: dict | None = None,
) -> Path:
    if data is None:
        data = build_complete_scan(ROOT)
    inv: SystemInventory = data["inventory"]
    modules: list[ModuleScan] = data["modules"]
    manual_tests = data["manual_tests"]
    pytest_tests = data["pytest_tests"]
    scripts = data["scripts"]
    traceability = data["traceability"]

    doc = new_document()
    add_cover(
        doc,
        doc_title="Complete Application Architecture",
        doc_code="ARCH-COMPLETE-001",
        generated_at=inv.generated_at,
        subtitle="Functional and technical reference — generated from source code",
    )

    add_heading(doc, "1. Document control", 1)
    add_para(
        doc,
        f"This document describes how {SYSTEM_NAME} behaves in the laboratory, "
        "how it is structured technically, what each application source file and "
        "callable does, and how manual and automated tests verify the system. "
        "It was generated automatically from the codebase on this computer.",
    )
    add_table(
        doc,
        ["Item", "Reference"],
        [
            ("Short CSV architecture overview", "docs/ARCHITECTURE_Application_Overview.docx"),
            ("Manual test plan", "docs/test-cases/00_TEST_PLAN.md"),
            ("Manual test cases", "docs/test-cases/*.md"),
            ("Traceability matrix", "docs/test-cases/TRACEABILITY.md"),
            ("Regenerate this document", "generate_architecture_doc.bat"),
        ],
    )

    add_heading(doc, "2. Application purpose and behaviour", 1)
    add_para(
        doc,
        "The system supports S Testing Laboratory staff from customer test request "
        "through protocol work and final reporting. Multiple users may work at the "
        "same time; each browser session is independent. Data is stored in PostgreSQL.",
    )
    add_heading(doc, "2.1 User roles and workspaces", 2)
    add_table(
        doc,
        ["Role", "Workspace", "Behaviour"],
        [
            ("admin", "Admin + all pages", "Creates staff accounts, assigns roles, views audit log. Admin cannot share other roles."),
            ("reception", "Reception", "Captures Customer Test Request (CTR), customer master (GST), sample rows and codes, downloads CTR documents."),
            ("analyst", "Analyst", "Completes protocol worksheets, calculations, and protocol documents for assigned samples."),
            ("reviewer", "Reviewer", "Reviews reception and analyst data; generates Final Test Report (QSF 7.8.2); may update customer master."),
        ],
    )
    add_heading(doc, "2.2 End-to-end sample lifecycle", 2)
    add_bullets(
        doc,
        [
            "Staff sign in; new accounts must change a temporary password on first login.",
            "Reception saves a CTR with samples, tests, and customer details; sample rows receive codes and an expiry (50-day retention).",
            "Analyst opens assigned samples, enters protocol readings and calculated results, and generates protocol PDF/DOCX.",
            "Reviewer confirms data and generates the final report; sample status moves to reported when applicable.",
            "Expired sample rows are purged on application startup (and via optional cleanup script); customers and users remain permanent.",
            "Printable documents use Word templates under reference/; the app fills values and may convert to PDF.",
        ],
    )
    add_heading(doc, "2.3 Audit and compliance behaviour", 2)
    add_para(
        doc,
        "Meaningful create, update, and delete actions are recorded in audit_log with "
        "user identity and timestamp. Generator stamps appear on CTR and protocol "
        "outputs; the final report is signed offline by the reviewer.",
    )

    add_heading(doc, "3. Technical architecture", 1)
    add_heading(doc, "3.1 System context", 2)
    add_bullets(
        doc,
        [
            "Presentation: Streamlit (app.py, pages/, ui/).",
            "Business logic: services/ (requests, samples, protocol, reports, formulas).",
            "Persistence: PostgreSQL 16 via Docker; schema in db/schema.sql with idempotent migrations.",
            "Templates: reference/*.docx edited by the lab; not stored in the database.",
            "LAN access: host runs run_app.bat; clients use http://<host-ip>:8510.",
        ],
    )
    add_heading(doc, "3.2 Layer summary", 2)
    add_table(
        doc,
        ["Layer", "Location", "Purpose"],
        [
            ("Presentation", "app.py, pages/, ui/", "Screens, forms, role gates."),
            ("Business logic", "services/", "Rules, document generation, formulas, audit."),
            ("Data access", "db/", "Connection, migrations, seed helpers."),
            ("Templates", "reference/", "Client Word masters."),
            ("Operations", "scripts/, *.bat", "Install, backup, document generators."),
            ("Configuration", ".env, docker-compose.yml", f"DB on host port {inv.docker_host_port or '5433'}."),
        ],
    )
    add_heading(doc, "3.3 Key modules (functional map)", 2)
    add_table(
        doc,
        ["Area", "Module", "Responsibility", "Entry points"],
        [(a, b, c, d) for a, b, c, d in CODE_MAP],
    )
    add_heading(doc, "3.4 Streamlit pages", 2)
    if inv.pages:
        add_table(
            doc,
            ["File", "Title", "Roles", "Summary"],
            [(p.filename, p.title, ", ".join(p.roles), p.summary[:160]) for p in inv.pages],
        )
    add_heading(doc, "3.5 Document generation pipelines", 2)
    add_table(
        doc,
        ["Document", "Processing", "Templates"],
        [(a, b, c) for a, b, c in DOCUMENT_PIPELINES],
    )
    add_heading(doc, "3.6 Database tables (complete)", 2)
    if inv.tables:
        add_table(
            doc,
            ["Table", "Purpose", "Column count", "Columns"],
            [
                (
                    t.name,
                    (t.comment or "—")[:120],
                    str(len(t.columns)),
                    ", ".join(t.columns[:40]) + ("…" if len(t.columns) > 40 else ""),
                )
                for t in inv.tables
            ],
        )
    else:
        add_para(doc, "No tables found in db/schema.sql.")

    add_heading(doc, "4. Application source catalogue", 1)
    add_para(
        doc,
        "The following sections list every Python module in the running application "
        "(app.py, pages/, ui/, services/, db/). Descriptions prefer docstrings from "
        "source code; where none exist, a short summary is inferred from names and calls.",
    )
    add_para(
        doc,
        f"Total modules scanned: {len(modules)}. "
        f"Total module-level functions: {sum(len(m.functions) for m in modules)}. "
        f"Total class methods: {sum(sum(len(c.methods) for c in m.classes) for m in modules)}.",
    )

    _add_modules_by_area(doc, modules, "app.py", "4.1 Application entry")
    _add_modules_by_area(doc, modules, "pages", "4.2 Pages")
    _add_modules_by_area(doc, modules, "db", "4.3 Database layer")
    _add_modules_by_area(doc, modules, "ui", "4.4 User interface")
    _add_modules_by_area(doc, modules, "services", "4.5 Services (business logic)")

    add_heading(doc, "5. Verification and test cases", 1)
    add_heading(doc, "5.1 How tests are executed", 2)
    add_bullets(
        doc,
        [
            "run_tests.bat — Docker Postgres required; pytest unit/integration then app_preview.",
            "Manual cases — documented under docs/test-cases/ with TC-IDs.",
            "Traceability — docs/test-cases/TRACEABILITY.md links features to manual and automated tests.",
        ],
    )
    add_heading(doc, "5.2 Automated test layers", 2)
    add_table(doc, ["Layer", "Path", "Description"], [(a, b, c) for a, b, c in PYTEST_OVERVIEW])
    add_heading(doc, "5.3 Pytest markers", 2)
    add_table(
        doc,
        ["Marker", "Meaning"],
        [
            ("(default)", "tests/unit — no live database."),
            ("integration", "Requires PostgreSQL."),
            ("app_preview", "Full document smoke per sample category."),
            ("e2e", "Long demos; excluded from default run_tests.bat."),
        ],
    )

    add_heading(doc, "5.4 Manual test cases (complete)", 2)
    add_para(doc, f"Total manual test cases: {len(manual_tests)}.")
    if manual_tests:
        by_file: dict[str, list] = {}
        for tc in manual_tests:
            by_file.setdefault(tc.source_file, []).append(tc)
        for fname in sorted(by_file):
            add_heading(doc, fname, 3)
            for tc in by_file[fname]:
                add_para(doc, f"{tc.tc_id} — {tc.title}", bold=True)
                add_table(
                    doc,
                    ["Field", "Value"],
                    [
                        ("Priority", tc.priority or "—"),
                        ("Type", tc.tc_type or "—"),
                        ("Preconditions", tc.preconditions or "—"),
                        ("Steps", tc.steps or "—"),
                        ("Expected", tc.expected or "—"),
                        ("Postconditions", tc.postconditions or "—"),
                    ],
                )

    add_heading(doc, "5.5 Automated pytest catalogue", 2)
    add_para(doc, f"Total automated test functions: {len(pytest_tests)}.")
    if pytest_tests:
        by_path: dict[str, list] = {}
        for pt in pytest_tests:
            by_path.setdefault(pt.rel_path, []).append(pt)
        for rel in sorted(by_path):
            add_heading(doc, rel, 3)
            add_table(
                doc,
                ["Test", "What it verifies"],
                [(t.name, t.summary) for t in by_path[rel]],
            )

    add_heading(doc, "5.6 Feature traceability", 2)
    if traceability:
        add_table(
            doc,
            ["Feature", "Manual TC-IDs", "Automated tests"],
            [(r.feature, r.manual_tc_ids, r.automated) for r in traceability],
        )
    else:
        add_para(doc, "TRACEABILITY.md not found or empty.")

    add_heading(doc, "6. Operational launchers and scripts", 1)
    add_table(doc, ["Launcher", "Purpose"], LAUNCHERS)
    if scripts:
        add_heading(doc, "6.1 Python operational scripts", 2)
        add_table(doc, ["Script", "Purpose"], scripts)

    add_heading(doc, "7. Dependencies and configuration", 1)
    add_heading(doc, "7.1 Python packages", 2)
    add_bullets(doc, inv.dependencies[:50] if inv.dependencies else ["See requirements.txt"])
    if len(inv.dependencies) > 50:
        add_para(doc, f"… and {len(inv.dependencies) - 50} more lines in requirements.txt.")
    add_heading(doc, "7.2 Environment variables", 2)
    add_bullets(doc, inv.env_keys or ["See .env.example"])
    add_heading(doc, "7.3 Audit action names (from code scan)", 2)
    add_para(doc, ", ".join(inv.audit_actions) if inv.audit_actions else "None found.")

    add_heading(doc, "8. Out of scope for this catalogue", 1)
    add_bullets(doc, OUT_OF_SCOPE)

    add_para(
        doc,
        "Review this draft against the deployed application version before using it "
        "as a controlled record. Regenerate after significant code changes.",
    )
    add_signature_block(doc)

    out = out_path or DEFAULT_OUT
    return save_document(doc, out)


def main() -> int:
    try:
        path = build()
    except Exception as exc:  # noqa: BLE001
        print(f"[ERROR] {exc}")
        return 1
    print(f"[OK] Complete architecture document: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
