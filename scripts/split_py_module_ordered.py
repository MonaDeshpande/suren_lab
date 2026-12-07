"""Split a large Python module into ordered parts + exec loader (preserves source order)."""

from __future__ import annotations

import ast
import shutil
import sys
from pathlib import Path

MAX_PART_LINES = 850
MAX_FILE_LINES = 999
ROOT = Path(__file__).resolve().parents[1]


def _split_oversized_part(part_path: Path) -> str | None:
    """If a part file exceeds MAX_FILE_LINES, split its last top-level function."""
    text = part_path.read_text(encoding="utf-8")
    nlines = text.count("\n") + (1 if text and not text.endswith("\n") else 0)
    if nlines <= MAX_FILE_LINES:
        return None

    tree = ast.parse(text)
    funcs = [
        n
        for n in tree.body
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    if not funcs:
        raise ValueError(f"Cannot split {part_path}: no top-level function")
    func = funcs[-1]
    lines = text.splitlines(keepends=True)
    func_start = _node_start(func) - 1
    func_end = func.end_lineno

    lo, hi = func_start + 1, func_end
    best_mid = func_end
    while lo <= hi:
        mid = (lo + hi) // 2
        prefix = "".join(lines[:mid])
        plines = prefix.count("\n") + (1 if prefix and not prefix.endswith("\n") else 0)
        if plines <= MAX_FILE_LINES:
            best_mid = mid
            lo = mid + 1
        else:
            hi = mid - 1

    if best_mid >= func_end:
        raise ValueError(f"Cannot split {part_path}: function alone exceeds limit")

    cont_name = f"{part_path.stem}_cont.py"
    cont_path = part_path.parent / cont_name
    prefix = "".join(lines[:best_mid])
    suffix = "".join(lines[best_mid:func_end])
    after = "".join(lines[func_end:])
    part_path.write_text(prefix, encoding="utf-8")
    cont_path.write_text(suffix + after, encoding="utf-8")
    return cont_name.removesuffix(".py")


def _node_start(node: ast.AST) -> int:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        starts = [node.lineno] + [d.lineno for d in node.decorator_list]
        return min(starts)
    return node.lineno


def split_module(module_path: Path) -> None:
    module_path = module_path.resolve()
    if not module_path.is_file():
        return
    text = module_path.read_text(encoding="utf-8")
    if text.count("\n") <= 999:
        print("ok", module_path, text.count("\n"))
        return

    tree = ast.parse(text)
    lines = text.splitlines(keepends=True)

    nodes = [
        n
        for n in tree.body
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Assign, ast.AnnAssign))
    ]
    if not nodes:
        return

    first_line = _node_start(nodes[0])
    header = "".join(lines[: first_line - 1])

    chunks: list[list[ast.AST]] = []
    cur: list[ast.AST] = []
    cur_lines = 0
    header_lines = header.count("\n")
    for node in nodes:
        span = node.end_lineno - _node_start(node) + 1
        budget = MAX_PART_LINES - (header_lines if not cur else 0)
        if cur and cur_lines + span > budget:
            chunks.append(cur)
            cur = []
            cur_lines = 0
        cur.append(node)
        cur_lines += span
    if cur:
        chunks.append(cur)

    pkg_dir = module_path.parent / module_path.stem
    shutil.copy2(module_path, module_path.with_suffix(".py.bak_split"))
    pkg_dir.mkdir(exist_ok=True)
    for old in pkg_dir.glob("part_*.py"):
        old.unlink()

    part_names: list[str] = []
    merge_cont: dict[str, str] = {}
    for i, group in enumerate(chunks, start=1):
        name = f"part_{i:02d}"
        part_names.append(name)
        body = "".join(
            "".join(lines[_node_start(n) - 1 : n.end_lineno]) for n in group
        )
        content = header + body
        part_path = pkg_dir / f"{name}.py"
        part_path.write_text(content, encoding="utf-8")
        cont = _split_oversized_part(part_path)
        if cont:
            merge_cont[name] = cont

    merge_repr = repr(merge_cont)

    loader = f'''"""Facade: exec-load split parts."""

from __future__ import annotations

from pathlib import Path

_PKG = Path(__file__).resolve().parent
_PARTS = {part_names!r}
_MERGE_CONT = {merge_repr}


def _load() -> None:
    import sys

    ns = sys.modules[__name__].__dict__
    _merge = _MERGE_CONT
    for part in _PARTS:
        path = _PKG / f"{{part}}.py"
        source = path.read_text(encoding="utf-8")
        cont = _merge.get(part)
        if cont:
            source += (_PKG / f"{{cont}}.py").read_text(encoding="utf-8")
        ns["__file__"] = str(path)
        exec(compile(source, str(path), "exec"), ns)  # noqa: S102


_load()
'''
    (pkg_dir / "__init__.py").write_text(loader, encoding="utf-8")
    module_path.unlink()
    print(f"split {module_path.name} -> {len(part_names)} parts")


def main(argv: list[str]) -> None:
    for arg in argv:
        split_module(Path(arg))


if __name__ == "__main__":
    main(sys.argv[1:])
