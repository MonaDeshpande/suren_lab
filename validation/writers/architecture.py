"""Generate Application Architecture Overview Word document (CSV handoff)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

from validation.inventory import PROJECT_ROOT, SystemInventory


def _architecture_build():
    script = PROJECT_ROOT / "scripts" / "write_architecture_docx.py"
    spec = importlib.util.spec_from_file_location(
        "_sls_write_architecture_docx",
        script,
    )
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load architecture builder: {script}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.build


def write_architecture(inv: SystemInventory, out_dir: Path, stamp: str) -> Path:
    """
    Write docs/ARCHITECTURE_Application_Overview.docx (primary handoff location).

    Also writes a dated copy under docs/validation/generated/ for the validation pack.
    """
    build = _architecture_build()
    primary = build(inv=inv, out_path=PROJECT_ROOT / "docs" / "ARCHITECTURE_Application_Overview.docx")
    dated = out_dir / f"ARCHITECTURE_Application_Overview_{stamp}.docx"
    dated.write_bytes(primary.read_bytes())
    return primary
