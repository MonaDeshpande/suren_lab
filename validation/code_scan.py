"""
Deep AST scan of application Python modules and test catalogue for complete architecture docs.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from validation.inventory import (
    PROJECT_ROOT,
    TestCaseInfo,
    TraceabilityRow,
    _parse_field_table,
    _read_text,
    build_inventory,
)

APP_ROOT_DIRS = ("pages", "ui", "services", "db")
APP_SINGLE_FILES = ("app.py",)


@dataclass
class CallableInfo:
    kind: str  # function | method | async_function
    name: str
    qualname: str
    params: str
    returns: str
    docstring: str
    summary: str
    is_private: bool


@dataclass
class ClassInfo:
    name: str
    docstring: str
    summary: str
    methods: list[CallableInfo] = field(default_factory=list)


@dataclass
class ModuleScan:
    rel_path: str
    module_docstring: str
    module_summary: str
    classes: list[ClassInfo] = field(default_factory=list)
    functions: list[CallableInfo] = field(default_factory=list)
    parse_error: str = ""


@dataclass
class PytestCaseInfo:
    rel_path: str
    name: str
    docstring: str
    summary: str
    class_name: str = ""


@dataclass
class ManualTestCaseInfo(TestCaseInfo):
    postconditions: str = ""


def _one_line(text: str, max_len: int = 500) -> str:
    s = " ".join((text or "").strip().split())
    if len(s) > max_len:
        return s[: max_len - 3] + "..."
    return s


def _format_args(args: ast.arguments) -> str:
    parts: list[str] = []
    posonly = getattr(args, "posonlyargs", []) or []
    all_pos = list(posonly) + list(args.args)
    defaults = [None] * (len(all_pos) - len(args.defaults)) + list(args.defaults)
    for arg, default in zip(all_pos, defaults):
        if arg.arg in ("self", "cls"):
            continue
        ann = ""
        if arg.annotation:
            ann = f": {_unparse_annotation(arg.annotation)}"
        if default is not None:
            parts.append(f"{arg.arg}{ann}={ast.unparse(default)}")
        else:
            parts.append(f"{arg.arg}{ann}")
    if args.vararg:
        parts.append(f"*{args.vararg.arg}")
    for arg in args.kwonlyargs:
        parts.append(arg.arg)
    if args.kwarg:
        parts.append(f"**{args.kwarg.arg}")
    return ", ".join(parts)


def _unparse_annotation(node: ast.AST) -> str:
    try:
        return ast.unparse(node)
    except Exception:  # noqa: BLE001
        return "..."


def _collect_calls(body: list[ast.stmt], limit: int = 8) -> list[str]:
    calls: list[str] = []
    for node in ast.walk(ast.Module(body=body, type_ignores=[])):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                calls.append(node.func.id)
            elif isinstance(node.func, ast.Attribute):
                calls.append(node.func.attr)
    seen: set[str] = set()
    out: list[str] = []
    for c in calls:
        if c.startswith("_") or c in seen:
            continue
        seen.add(c)
        out.append(c)
        if len(out) >= limit:
            break
    return out


def _infer_summary(name: str, params: str, doc: str, calls: list[str], kind: str) -> str:
    if doc:
        first = doc.strip().split("\n\n")[0].strip()
        first = first.split(".")[0].strip()
        if first:
            return _one_line(first, 320)

    label = "Method" if kind == "method" else "Function"
    base = f"{label} `{name}`"
    if params:
        base += f"({params})"
    if calls:
        base += f". Calls: {', '.join(calls)}."
    else:
        base += "."
    return _one_line(base, 320)


def _scan_callable(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    *,
    kind: str,
    qualname: str,
) -> CallableInfo:
    doc = ast.get_docstring(node) or ""
    params = _format_args(node.args)
    ret = ""
    if node.returns:
        ret = _unparse_annotation(node.returns)
    calls = _collect_calls(node.body)
    return CallableInfo(
        kind=kind,
        name=node.name,
        qualname=qualname,
        params=params,
        returns=ret,
        docstring=doc,
        summary=_infer_summary(node.name, params, doc, calls, kind),
        is_private=node.name.startswith("_"),
    )


def _scan_class(node: ast.ClassDef) -> ClassInfo:
    doc = ast.get_docstring(node) or ""
    methods: list[CallableInfo] = []
    for item in node.body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            mkind = "method"
            methods.append(
                _scan_callable(
                    item,
                    kind=mkind,
                    qualname=f"{node.name}.{item.name}",
                )
            )
    summary = _one_line(doc.split(".")[0] if doc else f"Class `{node.name}`.", 320)
    return ClassInfo(name=node.name, docstring=doc, summary=summary, methods=methods)


def scan_python_module(path: Path, root: Path) -> ModuleScan:
    rel = path.relative_to(root).as_posix()
    try:
        text = _read_text(path)
        tree = ast.parse(text)
    except SyntaxError as exc:
        return ModuleScan(
            rel_path=rel,
            module_docstring="",
            module_summary=f"Could not parse: {exc}",
            parse_error=str(exc),
        )

    mod_doc = ast.get_docstring(tree) or ""
    mod_summary = _one_line(
        mod_doc.split(".")[0] if mod_doc else f"Python module at {rel}.",
        400,
    )

    classes: list[ClassInfo] = []
    functions: list[CallableInfo] = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            classes.append(_scan_class(node))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            kind = "async_function" if isinstance(node, ast.AsyncFunctionDef) else "function"
            functions.append(
                _scan_callable(node, kind=kind, qualname=node.name),
            )

    return ModuleScan(
        rel_path=rel,
        module_docstring=mod_doc,
        module_summary=mod_summary,
        classes=classes,
        functions=functions,
    )


def iter_app_python_files(root: Path) -> list[Path]:
    paths: list[Path] = []
    for name in APP_SINGLE_FILES:
        p = root / name
        if p.is_file():
            paths.append(p)
    for dirname in APP_ROOT_DIRS:
        d = root / dirname
        if not d.is_dir():
            continue
        for p in sorted(d.rglob("*.py")):
            if "__pycache__" in p.parts:
                continue
            paths.append(p)
    return paths


def scan_application(root: Optional[Path] = None) -> list[ModuleScan]:
    root = (root or PROJECT_ROOT).resolve()
    return [scan_python_module(p, root) for p in iter_app_python_files(root)]


def scan_manual_test_cases(root: Optional[Path] = None) -> list[ManualTestCaseInfo]:
    root = (root or PROJECT_ROOT).resolve()
    tc_dir = root / "docs" / "test-cases"
    results: list[ManualTestCaseInfo] = []
    if not tc_dir.is_dir():
        return results
    for path in sorted(tc_dir.glob("*.md")):
        if path.name in ("00_TEST_PLAN.md", "TRACEABILITY.md"):
            continue
        text = _read_text(path)
        parts = re.split(r"(?=^## TC-[A-Z]+-\d+)", text, flags=re.MULTILINE)
        for part in parts:
            hm = re.match(
                r"^##\s+(TC-[A-Z]+-\d+)\s*[—\-–]\s*(.+)$",
                part.strip(),
                flags=re.MULTILINE,
            )
            if not hm:
                continue
            tc_id = hm.group(1).strip()
            title = hm.group(2).strip()
            results.append(
                ManualTestCaseInfo(
                    tc_id=tc_id,
                    title=title,
                    priority=_parse_field_table(part, "Priority"),
                    tc_type=_parse_field_table(part, "Type"),
                    preconditions=_parse_field_table(part, "Preconditions"),
                    steps=_parse_field_table(part, "Steps"),
                    expected=_parse_field_table(part, "Expected"),
                    source_file=path.name,
                    postconditions=_parse_field_table(part, "Postconditions"),
                )
            )
    return results


def scan_pytest_cases(root: Optional[Path] = None) -> list[PytestCaseInfo]:
    root = (root or PROJECT_ROOT).resolve()
    tests_dir = root / "tests"
    results: list[PytestCaseInfo] = []
    if not tests_dir.is_dir():
        return results

    for path in sorted(tests_dir.rglob("test_*.py")):
        if "__pycache__" in path.parts:
            continue
        rel = path.relative_to(root).as_posix()
        try:
            tree = ast.parse(_read_text(path))
        except SyntaxError:
            continue

        class_stack: list[str] = []

        class Visitor(ast.NodeVisitor):
            def visit_ClassDef(self, node: ast.ClassDef) -> None:
                class_stack.append(node.name)
                self.generic_visit(node)
                class_stack.pop()

            def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
                if not node.name.startswith("test_"):
                    return
                doc = ast.get_docstring(node) or ""
                summary = _one_line(doc.split(".")[0] if doc else f"Automated test `{node.name}`.", 280)
                qual = ".".join(class_stack + [node.name]) if class_stack else node.name
                results.append(
                    PytestCaseInfo(
                        rel_path=rel,
                        name=qual,
                        docstring=doc,
                        summary=summary,
                        class_name=class_stack[-1] if class_stack else "",
                    )
                )

        Visitor().visit(tree)

    return results


def scan_operational_scripts(root: Optional[Path] = None) -> list[tuple[str, str]]:
    """One-line description per operational script (module docstring)."""
    root = (root or PROJECT_ROOT).resolve()
    scripts_dir = root / "scripts"
    maintenance_prefixes = (
        "split_",
        "patch_",
        "merge_",
        "replace_",
        "extract_",
        "rebuild_",
        "fix_",
        "check_",
        "audit_",
        "protocol_docx_",
        "domain_facade",
    )
    operational_names = {
        "seed_admin.py",
        "table_creation.py",
        "init_db.py",
        "db_backup_common.py",
        "backup_gui.py",
        "recover_gui.py",
        "cleanup_expired_samples.py",
        "wipe_customer_by_gst.py",
        "write_architecture_docx.py",
        "write_complete_architecture_docx.py",
        "write_test_run_report_docx.py",
        "write_backup_recovery_sop_docx.py",
    }
    rows: list[tuple[str, str]] = []
    maintenance: list[str] = []
    if not scripts_dir.is_dir():
        return rows
    for path in sorted(scripts_dir.glob("*.py")):
        doc = _one_line(_module_doc(path), 200)
        if path.name in operational_names:
            rows.append((f"scripts/{path.name}", doc or "Operational utility script."))
        elif path.name.startswith(maintenance_prefixes) or any(
            path.name.startswith(p) for p in maintenance_prefixes
        ):
            maintenance.append(path.name)
        else:
            rows.append((f"scripts/{path.name}", doc or "Support script."))
    if maintenance:
        rows.append(
            (
                f"scripts/ ({len(maintenance)} maintenance tools)",
                "One-off refactors and splitters: "
                + ", ".join(maintenance[:12])
                + ("…" if len(maintenance) > 12 else ""),
            )
        )
    return rows


def _module_doc(path: Path) -> str:
    try:
        tree = ast.parse(_read_text(path))
        return ast.get_docstring(tree) or ""
    except SyntaxError:
        return ""


def load_traceability(root: Optional[Path] = None) -> list[TraceabilityRow]:
    from validation.inventory import _scan_traceability

    return _scan_traceability(root or PROJECT_ROOT)


def build_complete_scan(root: Optional[Path] = None):
    """Return inventory plus deep scans for document generation."""
    root = (root or PROJECT_ROOT).resolve()
    inv = build_inventory(root)
    return {
        "inventory": inv,
        "modules": scan_application(root),
        "manual_tests": scan_manual_test_cases(root),
        "pytest_tests": scan_pytest_cases(root),
        "scripts": scan_operational_scripts(root),
        "traceability": load_traceability(root),
    }
