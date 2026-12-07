"""Shared helpers for protocol flow unit tests (re-export core + DOCX assertions)."""

from __future__ import annotations

from tests.unit.protocol_flow.helpers_core import *  # noqa: F403
from tests.unit.protocol_flow.docx_assertions import *  # noqa: F403

import tests.unit.protocol_flow.helpers_core as _core
import tests.unit.protocol_flow.docx_assertions as _docx

for _mod in (_core, _docx):
    for _k in dir(_mod):
        if _k.startswith("__"):
            continue
        globals()[_k] = getattr(_mod, _k)
