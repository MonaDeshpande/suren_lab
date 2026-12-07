"""Facade: exec-load domain modules in source order."""

from __future__ import annotations

from pathlib import Path

_PKG = Path(__file__).resolve().parent
_PARTS = [
    'models',
    'formatting',
    'sample_codes',
    'sample_test_sync',
    'resolve_tests',
    'persist',
    'validation',
]
_MERGE_CONT = {}


def _load() -> None:
    import sys

    ns = sys.modules[__name__].__dict__
    _merge = _MERGE_CONT
    for part in _PARTS:
        path = _PKG / f"{part}.py"
        source = path.read_text(encoding="utf-8")
        cont = _merge.get(part)
        if cont:
            source += (_PKG / f"{cont}.py").read_text(encoding="utf-8")
        ns["__file__"] = str(path)
        exec(compile(source, str(path), "exec"), ns)  # noqa: S102


_load()
