"""Generate docs/SOP_Database_Backup_and_Recovery.docx for laboratory staff."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "SOP_Database_Backup_and_Recovery.docx"


def _set_style(doc: Document) -> None:
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)


def _add_heading(doc: Document, text: str, level: int = 1) -> None:
    doc.add_heading(text, level=level)


def _p(doc: Document, text: str, *, bold: bool = False) -> None:
    para = doc.add_paragraph()
    run = para.add_run(text)
    run.bold = bold
    run.font.size = Pt(11)


def _bullets(doc: Document, items: list[str]) -> None:
    for item in items:
        doc.add_paragraph(item, style="List Bullet")


def build() -> Path:
    doc = Document()
    _set_style(doc)

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = title.add_run("S Testing Laboratory")
    r.bold = True
    r.font.size = Pt(16)

    sub = doc.add_paragraph()
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sr = sub.add_run("SOP — Database Backup and Recovery")
    sr.bold = True
    sr.font.size = Pt(14)

    meta = doc.add_paragraph()
    meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
    meta.add_run(
        f"Document for laboratory staff  |  Effective: {date.today().strftime('%d %B %Y')}"
    )

    _add_heading(doc, "1. Purpose", 1)
    _p(
        doc,
        "This guide explains how to save a safe copy of laboratory data and how to "
        "bring that data back if the computer or database fails. You do not need "
        "technical IT knowledge to follow these steps.",
    )

    _add_heading(doc, "2. What is being backed up?", 1)
    _p(
        doc,
        "Backup saves the laboratory database used by the Customer Test Request app. "
        "This includes customers, samples, protocols, results, users, and audit history.",
    )
    _p(
        doc,
        "Backup does not replace Word letterhead templates under the reference folder. "
        "Keep a separate copy of any customized Word templates if you have changed them.",
        bold=False,
    )

    _add_heading(doc, "3. Recommended backup schedule (3 drives)", 1)
    _p(
        doc,
        "Keep the same backup routine on three different storage places "
        "(for example: Drive A = daily USB, Drive B = weekly external disk, "
        "Drive C = monthly network / office server).",
    )
    _bullets(
        doc,
        [
            "Daily — at end of each working day (Drive A).",
            "Weekly — once a week, preferably Friday (Drive B).",
            "Monthly — on the 1st working day of each month (Drive C).",
        ],
    )
    _p(
        doc,
        "Each backup creates a new dated file (example: sls_lab_daily_2026-10-06_173000.dump). "
        "Older files are kept. Do not delete recent files unless your manager says so.",
    )

    _add_heading(doc, "4. How to take a backup", 1)
    _bullets(
        doc,
        [
            "Make sure Docker Desktop is running (green icon in the system tray).",
            "Double-click backup.bat in the S_LAB application folder.",
            "In the window, click Browse and select the folder on the correct drive "
            "(or paste the full folder path).",
            "Choose Backup type: daily, weekly, or monthly.",
            "Click Start Backup and wait for the success message.",
            "Confirm a new .dump file appears in that folder.",
            "Safely eject USB / external drives before removing them.",
        ],
    )
    _p(
        doc,
        "You may run the app while taking a backup. Backup does not erase existing "
        "files in the folder; it only adds a new file.",
    )

    _add_heading(doc, "5. How to recover after a crash", 1)
    _p(
        doc,
        "Use recovery only when the database is damaged, missing, or you must return "
        "to an earlier date. Recovery replaces the current database with the backup.",
        bold=True,
    )
    _bullets(
        doc,
        [
            "Start Docker Desktop and wait until it is ready.",
            "Double-click recover.bat in the S_LAB application folder.",
            "Click Browse file and select the .dump file you want to restore "
            "(or Browse folder — the newest .dump in that folder is used).",
            "Read the Destination note: recovery always restores into this computer’s "
            "laboratory database (the same one used by run_app.bat).",
            "Tick the confirmation box.",
            "Click Start Recovery and confirm when asked.",
            "Wait for the success message.",
            "Double-click run_app.bat and sign in as usual. The data should be ready "
            "to use — no extra database steps are required.",
        ],
    )

    _add_heading(doc, "6. Choosing which backup file to restore", 1)
    _bullets(
        doc,
        [
            "Prefer the most recent good backup from before the problem started.",
            "If today’s daily backup looks wrong, try yesterday’s daily or the last weekly.",
            "Write down the file name you restored (date and time) in the lab logbook.",
        ],
    )

    _add_heading(doc, "7. After recovery — quick checks", 1)
    _bullets(
        doc,
        [
            "Open the app with run_app.bat.",
            "Sign in with your normal username.",
            "Check that a known customer or recent sample appears.",
            "If login works and recent records are visible, recovery is complete.",
        ],
    )

    _add_heading(doc, "8. Common problems", 1)
    _bullets(
        doc,
        [
            "“Docker was not found / not running” — open Docker Desktop, wait 1–2 minutes, retry.",
            "“Database not ready” — wait a minute, click Check Database, then retry.",
            "Wrong folder selected — make sure you can see .dump files in that folder.",
            "App already open during recovery — recover.bat tries to stop it; if needed, "
            "run stop_app.bat first, then recover again.",
        ],
    )

    _add_heading(doc, "9. Security and good practice", 1)
    _bullets(
        doc,
        [
            "Treat backup drives as confidential laboratory records.",
            "Do not share .dump files by public email or public cloud links.",
            "Label drives clearly: Daily / Weekly / Monthly.",
            "Once every few months, practice recovery onto a spare PC or after hours "
            "(with manager approval) so staff know the steps before an emergency.",
        ],
    )

    _add_heading(doc, "10. Quick reference", 1)
    table = doc.add_table(rows=4, cols=2)
    table.style = "Table Grid"
    rows = [
        ("Take backup", "Double-click backup.bat → choose folder → Start Backup"),
        ("Recover data", "Double-click recover.bat → choose .dump → Start Recovery"),
        ("Open the app", "Double-click run_app.bat"),
        ("Stop the app", "Double-click stop_app.bat"),
    ]
    for i, (a, b) in enumerate(rows):
        table.rows[i].cells[0].text = a
        table.rows[i].cells[1].text = b

    doc.add_paragraph()
    foot = doc.add_paragraph()
    foot.add_run(
        "If recovery fails after two attempts, contact your system support person "
        "and keep the backup .dump file safe — do not delete it."
    )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUT)
    return OUT


if __name__ == "__main__":
    path = build()
    print(f"Wrote {path}")
