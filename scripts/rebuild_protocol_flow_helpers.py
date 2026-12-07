"""Rebuild tests/unit/protocol_flow/helpers.py from the monolith backup."""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BAK = ROOT / "tests/unit/test_protocol_flow.py.bak_before_split"
OUT = ROOT / "tests/unit/protocol_flow/helpers.py"


def main() -> None:
    text = BAK.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    tree = ast.parse(text)

    first_def = min(
        n.lineno
        for n in tree.body
        if isinstance(n, (ast.FunctionDef, ast.ClassDef))
    )
    header = "".join(lines[: first_def - 1])

    chunks: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            continue
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Assign, ast.AnnAssign)):
            start = node.lineno
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                starts = [node.lineno] + [d.lineno for d in node.decorator_list]
                start = min(starts)
            chunks.append("".join(lines[start - 1 : node.end_lineno]))

    body = "\n\n".join(chunks)
    if body and not body.endswith("\n"):
        body += "\n"

    out_text = header.rstrip() + "\n\n\n" + body
    OUT.write_text(out_text, encoding="utf-8")
    print("wrote", OUT, "lines", out_text.count("\n"))


if __name__ == "__main__":
    main()
