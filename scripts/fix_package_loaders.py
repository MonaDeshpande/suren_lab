"""Fix exec loaders to run in the package namespace (patch-friendly) and set __file__."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

LOADER = '''
def _load() -> None:
    import sys

    ns = sys.modules[__name__].__dict__
    _merge = globals().get("_MERGE_CONT", {})
    for part in _PARTS:
        path = _PKG / f"{part}.py"
        source = path.read_text(encoding="utf-8")
        cont = _merge.get(part)
        if cont:
            source += (_PKG / f"{cont}.py").read_text(encoding="utf-8")
        ns["__file__"] = str(path)
        exec(compile(source, str(path), "exec"), ns)  # noqa: S102
'''

TAIL = '''
_load()
'''


def main() -> None:
    for init in ROOT.rglob("__init__.py"):
        if "part_01.py" not in {p.name for p in init.parent.glob("part_*.py")}:
            continue
        text = init.read_text(encoding="utf-8")
        if "_PARTS" not in text:
            continue
        text = re.sub(
            r"def _load\(\).*?(?=\n_load\(\)|\n_ns = _load)",
            LOADER.strip() + "\n\n\n",
            text,
            flags=re.S,
        )
        text = re.sub(
            r"\n_ns = _load\(\)\nfor _k, _v in _ns\.items\(\):.*?globals\(\)\[_k\] = _v\n",
            "\n" + TAIL.strip() + "\n",
            text,
            flags=re.S,
        )
        if "_load()" not in text.split("def _load")[-1]:
            text = text.rstrip() + "\n\n" + TAIL.strip() + "\n"
        init.write_text(text, encoding="utf-8")
        print("fixed", init.parent.relative_to(ROOT))


if __name__ == "__main__":
    main()
