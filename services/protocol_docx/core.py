"""Load protocol implementation parts into one namespace."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_PKG = Path(__file__).resolve().parent
_PARTS = ['text_style', 'water_readings', 'formulas_doc_ops', 'layout_sync', 'water_micro_finalize', 'letterhead_page1', 'worksheet_fill', 'fill']


def _load_parts() -> None:
    import sys

    ns = sys.modules[__name__].__dict__
    for part in _PARTS:
        path = _PKG / f"{part}.py"
        ns["__file__"] = str(path)
        source = path.read_text(encoding="utf-8")
        code = compile(source, str(path), "exec")
        exec(code, ns)  # noqa: S102


_load_parts()
_ns = sys.modules[__name__].__dict__
for _k, _v in list(_ns.items()):
    if _k.startswith("__"):
        continue
    globals()[_k] = _v
