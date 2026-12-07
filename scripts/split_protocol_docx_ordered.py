"""Split monolith into ordered part files; core loads via shared namespace (exec chain)."""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "services" / "protocol_docx" / "_core_monolith_backup.py"
PKG = ROOT / "services" / "protocol_docx"
MAX_BODY = 880


def main() -> None:
    text = SRC.read_text(encoding="utf-8")
    tree = ast.parse(text)
    lines = text.splitlines(keepends=True)

    fut = text.index("from __future__ import annotations")
    idx = text.index("logger = logging.getLogger")
    header = text[fut : text.index("\n", idx) + 1] + "\n"

    nodes = [
        n
        for n in tree.body
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Assign, ast.AnnAssign))
        and n.lineno >= 104
    ]

    chunks: list[list[ast.AST]] = []
    cur: list[ast.AST] = []
    cur_lines = 0
    for node in nodes:
        span = node.end_lineno - node.lineno + 1
        if cur and cur_lines + span > MAX_BODY:
            chunks.append(cur)
            cur = []
            cur_lines = 0
        cur.append(node)
        cur_lines += span
    if cur:
        chunks.append(cur)

    for p in PKG.glob("part_*.py"):
        p.unlink()

    part_names: list[str] = []
    for i, group in enumerate(chunks, start=1):
        name = f"part_{i:02d}"
        part_names.append(name)
        body = "".join("".join(lines[n.lineno - 1 : n.end_lineno]) for n in group)
        if i == 1:
            content = f'"""Protocol DOCX part {i} (bootstrap + defs)."""\n\n' + header + body
        else:
            content = f'"""Protocol DOCX part {i} (defs only; loaded into shared namespace)."""\n\n' + body
        (PKG / f"{name}.py").write_text(content, encoding="utf-8")
        print(name, content.count("\n"))

    core = f'''"""Load protocol implementation parts into one namespace."""

from __future__ import annotations

import importlib.util
from pathlib import Path

_PKG = Path(__file__).resolve().parent
_PARTS = {part_names!r}


def _load_parts() -> dict:
    ns: dict = {{"__name__": "services.protocol_docx._runtime"}}
    for part in _PARTS:
        path = _PKG / f"{{part}}.py"
        source = path.read_text(encoding="utf-8")
        code = compile(source, str(path), "exec")
        exec(code, ns)  # noqa: S102
    return ns


_ns = _load_parts()
for _k, _v in _ns.items():
    if _k.startswith("__"):
        continue
    globals()[_k] = _v
'''
    (PKG / "core.py").write_text(core, encoding="utf-8")


if __name__ == "__main__":
    main()
