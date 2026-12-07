"""Generate Functional and Design Specification (FS/DS) Word draft."""

from __future__ import annotations

from pathlib import Path

from validation.docx_util import (
    add_bullets,
    add_cover,
    add_heading,
    add_para,
    add_signature_block,
    add_table,
    dated_filename,
    new_document,
    save_document,
)
from validation.inventory import ORGANIZATION, SYSTEM_NAME, SystemInventory
from validation.writers.urs import _req_rows


def _fs_id(urs_id: str) -> str:
    if urs_id.startswith("URS-"):
        return "FS-" + urs_id[4:]
    return f"FS-{urs_id}"


def write_fs_ds(inv: SystemInventory, out_dir: Path, stamp: str) -> Path:
    doc = new_document()
    add_cover(
        doc,
        doc_title="Functional and Design Specification (FS/DS)",
        doc_code="SLS-VAL-FS-DS",
        generated_at=inv.generated_at,
    )

    add_heading(doc, "Part I — Functional specification", level=1)

    add_heading(doc, "1. Purpose", level=1)
    add_para(
        doc,
        f"This FS/DS states what {SYSTEM_NAME} does and how the as-built "
        "code realizes those functions. It is reverse-engineered from the codebase "
        "for validation planning and traceability to SLS-VAL-URS. "
        f"Organization: {ORGANIZATION}.",
    )

    add_heading(doc, "2. Scope", level=1)
    add_para(doc, "In scope:")
    add_bullets(
        doc,
        [
            "Authentication and role-based access",
            "Reception Customer Test Request (CTR), customer master, and sample codes",
            "Analyst protocols, catalog formulas, and worksheet results",
            "Reviewer final test report",
            "Admin user management",
            "Audit trail, retention, and document generation",
        ],
    )
    add_para(doc, "Out of scope:")
    add_bullets(
        doc,
        [
            "Laboratory physical methods beyond the software worksheets",
            "External LIMS integrations not present in this repository",
        ],
    )

    add_heading(doc, "3. Roles and pages", level=1)
    add_para(doc, f"Roles discovered: {', '.join(inv.roles) or '(none)'}.")
    page_rows = [
        (p.filename, p.title, ", ".join(p.roles), p.summary or "")
        for p in inv.pages
    ] or [("(none)", "", "", "")]
    add_table(
        doc,
        ("Page", "Title", "Allowed roles", "Summary"),
        page_rows,
    )

    add_heading(doc, "4. Workflow", level=1)
    add_bullets(
        doc,
        [
            "Reception saves the Customer Test Request, assigns sample codes, and records tests to perform.",
            "Analyst opens a sample by sample code, completes the protocol header and worksheet calculations, and marks the sample completed.",
            "Reviewer reviews reception and analyst data and issues the Final Test Report PDF, setting status to reported.",
            "Cleanup on app open, or scripts/cleanup_expired_samples.py, removes sample rows after 50 days. Customer master records stay.",
        ],
    )

    add_heading(doc, "5. Functional requirements", level=1)
    add_para(
        doc,
        "Each row traces to one user requirement in SLS-VAL-URS. "
        "The FS identifier uses the same suffix as the URS identifier.",
    )
    fs_rows = [
        (_fs_id(urs_id), urs_id, category, text, source)
        for urs_id, category, text, source in _req_rows(inv)
    ]
    add_table(
        doc,
        ("FS ID", "URS ID", "Category", "Function", "Realized by"),
        fs_rows or [("(none)", "", "", "", "")],
    )

    add_heading(doc, "6. Module behavior", level=1)
    add_heading(doc, "6.1 Services", level=2)
    service_rows = []
    for svc in inv.services:
        funcs = ", ".join(svc.public_functions) or "(no public functions)"
        service_rows.append((svc.name, svc.path, svc.docstring or "", funcs))
    add_table(
        doc,
        ("Module", "Path", "Purpose", "Public functions"),
        service_rows or [("(none)", "", "", "")],
    )
    add_heading(doc, "6.2 Pages", level=2)
    add_table(
        doc,
        ("Page", "Title", "Allowed roles", "Behavior"),
        page_rows,
    )

    add_heading(doc, "Part II — Design specification", level=1)

    add_heading(doc, "7. Runtime", level=1)
    add_table(
        doc,
        ("Element", "Specification"),
        [
            ("Application", "Streamlit pages launched from app.py"),
            ("Database", inv.docker_image or "PostgreSQL"),
            ("Host port", inv.docker_host_port or "5433"),
            ("Environment", ", ".join(inv.env_keys) or "see .env.example"),
        ],
    )

    add_heading(doc, "8. Technical modules", level=1)
    add_table(
        doc,
        ("Path", "Public functions"),
        [
            (svc.path, ", ".join(svc.public_functions) or "(none)")
            for svc in inv.services
        ]
        or [("(none)", "")],
    )

    add_heading(doc, "9. Database", level=1)
    add_para(doc, "Tables are defined in db/schema.sql.")
    table_rows = []
    for table in inv.tables:
        cols = ", ".join(table.columns[:12])
        if len(table.columns) > 12:
            cols += "…"
        table_rows.append((table.name, table.comment or "", cols))
    add_table(
        doc,
        ("Table", "Comment", "Columns"),
        table_rows or [("(none)", "", "")],
    )

    add_heading(doc, "10. Audit and retention", level=1)
    add_para(
        doc,
        "Sample rows expire after 50 days and are purgeable on app open or via "
        "scripts/cleanup_expired_samples.py. Customer master records are permanent.",
    )
    add_para(doc, "Audit actions recorded by the application:")
    add_bullets(doc, inv.audit_actions or ["(none discovered)"])

    add_heading(doc, "11. Interfaces", level=1)
    add_table(
        doc,
        ("Interface", "Description"),
        [
            (
                "CTR and protocol",
                "DOCX and PDF with generator stamp (Generated by and date/time)",
            ),
            (
                "Final test report",
                "PDF without a generator stamp; reviewer signs the customer-facing document",
            ),
            (
                "Automated tests",
                "pytest under tests/; manual cases in docs/test-cases/",
            ),
        ],
    )

    if inv.warnings:
        add_heading(doc, "12. Generation warnings", level=1)
        add_bullets(doc, inv.warnings)

    add_signature_block(doc)
    path = out_dir / dated_filename("SLS_FS_DS", stamp)
    return save_document(doc, path)
