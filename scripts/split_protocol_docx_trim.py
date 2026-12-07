"""Split any protocol_docx module over max_lines by halving function defs."""

from __future__ import annotations

import ast
from pathlib import Path

PKG = Path(__file__).resolve().parents[1] / "services" / "protocol_docx"
MAX = 999


def split_file(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    if text.count("\n") <= MAX:
        return
    tree = ast.parse(text)
    lines = text.splitlines(keepends=True)
    # find end of header (first def/class at col 0)
    first_def = min(
        n.lineno - 1
        for n in tree.body
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    )
    header = "".join(lines[:first_def])
    func_nodes = [
        n
        for n in tree.body
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    ]
    const_nodes = [
        n for n in tree.body if n not in func_nodes and (n.lineno - 1) >= first_def
    ]
    mid = len(func_nodes) // 2
    part_a_funcs = func_nodes[:mid]
    part_b_funcs = func_nodes[mid:]

    def chunk(nodes):
        parts = ["".join(lines[n.lineno - 1 : n.end_lineno]) for n in const_nodes]
        parts += ["".join(lines[n.lineno - 1 : n.end_lineno]) for n in nodes]
        return "".join(p if p.endswith("\n") else p + "\n" for p in parts)

    base = path.stem
    part_b_name = f"{base}_b"
    path.write_text(header + chunk(part_a_funcs), encoding="utf-8")
    (PKG / f"{part_b_name}.py").write_text(header + chunk(part_b_funcs), encoding="utf-8")
    print(f"split {path.name} -> {part_b_name}.py")


def main() -> None:
    for path in sorted(PKG.glob("*.py")):
        if path.name in {"__init__.py", "constants.py", "ooxml.py", "core.py", "_core_monolith_backup.py"}:
            continue
        split_file(path)
    # rebuild core aggregator
    mods = []
    for path in sorted(PKG.glob("*.py")):
        if path.name in {"__init__.py", "constants.py", "ooxml.py", "core.py", "_core_monolith_backup.py"}:
            continue
        mods.append(path.stem)
    # preserve order from existing core
    order = []
    core = PKG / "core.py"
    if core.exists():
        for line in core.read_text(encoding="utf-8").splitlines():
            if line.startswith("from services.protocol_docx.") and " import" in line:
                mod = line.split(".")[2].split(" import")[0]
                if mod not in order:
                    order.append(mod)
    for m in sorted(mods):
        if m not in order:
            order.append(m)
    agg = '"""Aggregate protocol_docx submodules."""\n\n'
    for mod in order:
        agg += f"from services.protocol_docx.{mod} import *  # noqa: F403\n"
    core.write_text(agg, encoding="utf-8")
    for path in sorted(PKG.glob("*.py")):
        if path.name in {"__init__.py", "constants.py", "ooxml.py", "core.py", "_core_monolith_backup.py"}:
            continue
        print(path.name, path.read_text(encoding="utf-8").count("\n"))


if __name__ == "__main__":
    main()
