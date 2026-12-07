"""Assert application/test Python files are under 1000 lines."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {
    "__pycache__",
    ".pytest_cache",
    ".venv",
    "venv",
    "node_modules",
    "reference",
    "tmp",
}
SKIP_SUFFIXES = (".bak_split", ".bak_before_split", "_monolith_backup.py")
MAX = 999


def main() -> int:
    bad: list[tuple[int, Path]] = []
    for path in ROOT.rglob("*.py"):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if "backup" in path.parts:
            continue
        if path.name.endswith(SKIP_SUFFIXES) or "_backup" in path.name:
            continue
        n = path.read_text(encoding="utf-8", errors="replace").count("\n")
        if n > MAX:
            bad.append((n, path.relative_to(ROOT)))
    bad.sort(reverse=True)
    for n, rel in bad:
        print(f"{n + 1:5d} lines  {rel}")
    if bad:
        print(f"\nFAIL: {len(bad)} file(s) over {MAX} lines")
        return 1
    print(f"OK: all scanned .py files <= {MAX} lines")
    return 0


if __name__ == "__main__":
    sys.exit(main())
