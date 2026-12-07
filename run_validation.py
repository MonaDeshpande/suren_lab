"""
S Testing Laboratory — validation document generator entry point.

Double-click this file (if .py is associated with Python), or run:
  python run_validation.py

Generates URS, FS/DS, Risk, IQ/OQ/PQ, SOP, and Application Architecture Overview.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from validation.generate_all import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
