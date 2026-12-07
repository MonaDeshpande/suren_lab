"""Split test_protocol_flow.py into tests/unit/protocol_flow/ (classes; large classes halved)."""

from __future__ import annotations

import ast
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "tests" / "unit" / "test_protocol_flow.py"
DEST = ROOT / "tests" / "unit" / "protocol_flow"
MAX_CLASS_LINES = 900


def class_chunks(cls: ast.ClassDef, lines: list[str]) -> list[str]:
    methods = [n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    if not methods:
        return ["".join(lines[cls.lineno - 1 : cls.end_lineno])]
    total = cls.end_lineno - cls.lineno + 1
    if total <= MAX_CLASS_LINES:
        return ["".join(lines[cls.lineno - 1 : cls.end_lineno])]

    chunks: list[list[ast.AST]] = []
    cur: list[ast.AST] = []
    cur_lines = 2
    for m in methods:
        span = m.end_lineno - m.lineno + 1
        if cur and cur_lines + span > MAX_CLASS_LINES - 50:
            chunks.append(cur)
            cur = []
            cur_lines = 2
        cur.append(m)
        cur_lines += span
    if cur:
        chunks.append(cur)

    out: list[str] = []
    for group in chunks:
        body_lines = [f"class {cls.name}:\n"]
        if group and isinstance(group[0], ast.FunctionDef):
            # preserve class-level docstring if any
            for item in cls.body:
                if isinstance(item, ast.Expr) and isinstance(item.value, ast.Constant):
                    body_lines.append("".join(lines[item.lineno - 1 : item.end_lineno]))
                    break
        for m in group:
            body_lines.append("".join(lines[m.lineno - 1 : m.end_lineno]))
        out.append("".join(body_lines))
    return out


def slug(name: str) -> str:
    import re

    s = re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()
    return s.replace("__", "_")


def main() -> None:
    if not SRC.exists() or SRC.read_text(encoding="utf-8").startswith('"""Moved'):
        raise SystemExit(f"missing source {SRC}")
    backup = SRC.with_suffix(".py.bak_before_split")
    shutil.copy2(SRC, backup)
    text = SRC.read_text(encoding="utf-8")
    tree = ast.parse(text)
    lines = text.splitlines(keepends=True)
    classes = [n for n in tree.body if isinstance(n, ast.ClassDef)]
    first_class = classes[0].lineno
    header = "".join(lines[: first_class - 1])

    DEST.mkdir(exist_ok=True)
    (DEST / "helpers.py").write_text(header, encoding="utf-8")
    (DEST / "__init__.py").write_text('"""Protocol flow unit tests (split package)."""\n', encoding="utf-8")

    file_idx = 0
    for cls in classes:
        parts = class_chunks(cls, lines)
        for pi, part in enumerate(parts):
            file_idx += 1
            suffix = f"_{pi + 1}" if len(parts) > 1 else ""
            fname = f"test_{slug(cls.name)}{suffix}.py"
            content = (
                f'"""Tests for {cls.name} (part {pi + 1})."""\n\n'
                "import tests.unit.protocol_flow.helpers as _helpers\n"
                "from tests.unit.protocol_flow.helpers import *  # noqa: F403\n"
                "globals().update(\n"
                "    {k: getattr(_helpers, k) for k in dir(_helpers) if not k.startswith('__')}\n"
                ")\n\n"
                + part
            )
            (DEST / fname).write_text(content, encoding="utf-8")
            print(fname, content.count("\n"))

    SRC.write_text('"""Moved to tests/unit/protocol_flow/."""\n', encoding="utf-8")


if __name__ == "__main__":
    main()
