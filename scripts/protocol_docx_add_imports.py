"""Add cross-imports between protocol_docx submodules based on global name usage."""

from __future__ import annotations

import ast
import re
from pathlib import Path

PKG = Path(__file__).resolve().parents[1] / "services" / "protocol_docx"
SKIP = {"__init__.py", "constants.py", "ooxml.py", "core.py", "_core_monolith_backup.py"}
BUILTIN = set(dir(__builtins__)) | {
    "Document",
    "Table",
    "Paragraph",
    "Optional",
    "Any",
    "Path",
    "date",
    "io",
    "re",
    "logging",
    "deepcopy",
    "OxmlElement",
    "qn",
    "Inches",
    "Pt",
    "WD_SECTION",
    "WD_ALIGN_PARAGRAPH",
    "logger",
}


def defs_in_module(tree: ast.AST) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    names.add(t.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
    return names


def used_globals(tree: ast.AST) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            names.add(node.id)
    return names


def main() -> None:
    files = [p for p in PKG.glob("*.py") if p.name not in SKIP]
    mod_for: dict[str, str] = {}
    trees: dict[Path, ast.AST] = {}
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        trees[path] = tree
        mod = path.stem
        for name in defs_in_module(tree):
            if name not in mod_for or mod_for[name] == mod:
                mod_for[name] = mod

    # constants / ooxml
    for path in (PKG / "constants.py", PKG / "ooxml.py"):
        if path.exists():
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for name in defs_in_module(tree):
                mod_for[name] = path.stem

    header_end_re = re.compile(r"^logger = logging.getLogger\(__name__\)\s*$", re.M)

    for path in files:
        text = path.read_text(encoding="utf-8")
        tree = trees[path]
        local = defs_in_module(tree)
        used = used_globals(tree)
        need = sorted(
            n
            for n in used
            if n not in local
            and n not in BUILTIN
            and not n.startswith("__")
            and n in mod_for
            and mod_for[n] != path.stem
        )
        if not need:
            continue
        by_mod: dict[str, list[str]] = {}
        for n in need:
            by_mod.setdefault(mod_for[n], []).append(n)
        import_lines = []
        for mod, names in sorted(by_mod.items()):
            if mod == "constants":
                import_lines.append(
                    f"from services.protocol_docx.constants import {', '.join(names)}  # noqa: F401"
                )
            elif mod == "ooxml":
                import_lines.append(
                    f"from services.protocol_docx import ooxml as _ooxml_ref  # noqa: F401"
                )
            else:
                import_lines.append(
                    f"from services.protocol_docx.{mod} import {', '.join(names)}  # noqa: F401"
                )
        block = "\n".join(import_lines) + "\n\n"
        m = header_end_re.search(text)
        if not m:
            continue
        insert_at = m.end()
        # remove old cross-import block if present
        rest = text[insert_at:]
        if rest.startswith("\n\n# --- cross-module ---"):
            rest = rest.split("\n\n", 2)[-1]
        text = text[:insert_at] + "\n\n# --- cross-module ---\n" + block + rest.lstrip("\n")
        path.write_text(text, encoding="utf-8")
        print(path.name, "imports", len(need))


if __name__ == "__main__":
    main()
