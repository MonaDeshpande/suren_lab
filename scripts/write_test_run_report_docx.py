"""Build docs/TEST_RUN_LAST.docx from pytest JUnit XML."""

from __future__ import annotations

import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

from docx import Document
from docx.enum.text import WD_PARAGRAPH_ALIGNMENT
from docx.shared import Pt

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_JUNIT_PATHS = [
    ROOT / "tests/reports/junit_main.xml",
    ROOT / "tests/reports/junit_app.xml",
]
DEFAULT_OUT = ROOT / "docs/TEST_RUN_LAST.docx"
APP_PREVIEW_ROOT = ROOT / "tests/output_preview/app_flow"


def _human_title(nodeid: str) -> str:
    """Turn pytest node id into a readable title."""
    if "::" in nodeid:
        _, test_part = nodeid.rsplit("::", 1)
    else:
        test_part = nodeid
    name = test_part.split("[", 1)[0]
    if name.startswith("test_"):
        name = name[5:]
    words = re.sub(r"_+", " ", name).strip()
    if words:
        return words[0].upper() + words[1:]
    return nodeid


def _professional_blurb(title: str) -> str:
    return (
        f"This check verifies that {title.lower()} behaves as expected for the "
        "laboratory document workflow."
    )


def _parse_junit(path: Path) -> tuple[dict[str, int], list[dict], list[dict], float]:
    tree = ET.parse(path)
    root = tree.getroot()
    if root.tag == "testsuites":
        suites = list(root.findall("testsuite"))
    else:
        suites = [root]

    totals = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
    passed: list[dict] = []
    failed: list[dict] = []
    duration = 0.0

    for suite in suites:
        totals["tests"] += int(suite.get("tests") or 0)
        totals["failures"] += int(suite.get("failures") or 0)
        totals["errors"] += int(suite.get("errors") or 0)
        totals["skipped"] += int(suite.get("skipped") or 0)
        duration += float(suite.get("time") or 0)

        for case in suite.findall("testcase"):
            nodeid = case.get("classname", "") + "::" + case.get("name", "")
            nodeid = nodeid.strip(":")
            entry = {
                "nodeid": nodeid,
                "title": _human_title(case.get("name", nodeid)),
                "time": float(case.get("time") or 0),
            }
            fail = case.find("failure")
            err = case.find("error")
            skip = case.find("skipped")
            if fail is not None:
                msg = (fail.get("message") or fail.text or "").strip()
                entry["reason"] = msg.splitlines()[0][:500] if msg else "Assertion failed."
                failed.append(entry)
            elif err is not None:
                msg = (err.get("message") or err.text or "").strip()
                entry["reason"] = msg.splitlines()[0][:500] if msg else "Error during test."
                failed.append(entry)
            elif skip is not None:
                continue
            else:
                passed.append(entry)

    totals["passed"] = len(passed)
    return totals, passed, failed, duration


def _merge_junit(paths: list[Path]) -> tuple[dict[str, int], list[dict], list[dict], float]:
    totals = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0, "passed": 0}
    passed: list[dict] = []
    failed: list[dict] = []
    duration = 0.0
    for path in paths:
        if not path.is_file():
            continue
        t, p, f, d = _parse_junit(path)
        for key in ("tests", "failures", "errors", "skipped"):
            totals[key] += t[key]
        totals["passed"] += t["passed"]
        passed.extend(p)
        failed.extend(f)
        duration += d
    return totals, passed, failed, duration


def write_report(junit_paths: list[Path], out_path: Path) -> None:
    existing = [p for p in junit_paths if p.is_file()]
    if not existing:
        print("[WARN] No JUnit files found for test report.", file=sys.stderr)
        return

    totals, passed, failed, duration = _merge_junit(existing)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    doc = Document()
    title = doc.add_heading("S Testing Laboratory — Test Run Report", level=0)
    title.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER

    run_at = datetime.now(timezone.utc).astimezone()
    doc.add_paragraph(f"Generated: {run_at.strftime('%d %B %Y, %H:%M %Z')}")
    doc.add_paragraph(
        "Command: run_tests.bat — pytest (not app_preview) then pytest -m app_preview"
    )
    doc.add_paragraph("")

    doc.add_heading("App document preview (app_flow)", level=1)
    app_cases = [
        p
        for p in passed + failed
        if "app_preview" in p["nodeid"].lower()
        or "complete_document_preview" in p["nodeid"].lower()
    ]
    if not app_cases:
        doc.add_paragraph(
            "No app_preview test results in this run (check junit_app.xml)."
        )
    else:
        for item in app_cases:
            ok = item in passed
            status = "Passed" if ok else "Not passed"
            doc.add_paragraph(
                f"{item['title']} — {status}. "
                "Generates CTR, protocol, and final report for food, water, and micro "
                "via the same services as the live app; dummy customer rows are removed after the test."
            )
            if not ok:
                doc.add_paragraph(f"Reason: {item.get('reason', 'See console.')}")
    if APP_PREVIEW_ROOT.is_dir():
        doc.add_paragraph(f"Preview folder: {APP_PREVIEW_ROOT}")
    doc.add_paragraph("")

    doc.add_heading("Summary", level=1)
    summary = doc.add_table(rows=2, cols=6)
    hdr = ["Total", "Passed", "Failed", "Errors", "Skipped", "Duration (s)"]
    for i, label in enumerate(hdr):
        summary.rows[0].cells[i].text = label
    vals = [
        str(totals["tests"]),
        str(totals["passed"]),
        str(len([f for f in failed])),
        str(totals["errors"]),
        str(totals["skipped"]),
        f"{duration:.1f}",
    ]
    for i, val in enumerate(vals):
        summary.rows[1].cells[i].text = val
    doc.add_paragraph("")

    doc.add_heading("Failed and error tests", level=1)
    if not failed:
        doc.add_paragraph("No failures recorded in this run.")
    else:
        for item in failed:
            doc.add_heading(item["title"], level=2)
            doc.add_paragraph(_professional_blurb(item["title"]))
            p = doc.add_paragraph()
            p.add_run("Result: ").bold = True
            p.add_run(f"Not passed — {item.get('reason', 'See pytest log.')}")
            doc.add_paragraph(f"Technical id: {item['nodeid']}")
            doc.add_paragraph("")

    doc.add_heading("Passed tests", level=1)
    by_file: dict[str, list[str]] = {}
    for item in passed:
        file_part = item["nodeid"].split("::", 1)[0]
        by_file.setdefault(file_part, []).append(item["title"])

    for file_part in sorted(by_file.keys()):
        doc.add_heading(file_part.replace("/", " — "), level=2)
        for title in by_file[file_part]:
            doc.add_paragraph(f"• {title} — Passed.", style="List Bullet")

    doc.save(out_path)
    print(f"Wrote {out_path.relative_to(ROOT)}")


def main(argv: list[str]) -> int:
    if len(argv) > 1:
        junit_paths = [Path(argv[1])]
    else:
        junit_paths = DEFAULT_JUNIT_PATHS
    out = Path(argv[2]) if len(argv) > 2 else DEFAULT_OUT
    write_report(junit_paths, out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
