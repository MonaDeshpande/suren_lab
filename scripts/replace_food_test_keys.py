"""Replace legacy bn_* food test keys in Python sources (one-off codemod)."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Longest keys first to avoid partial replacements.
REPLACEMENTS: list[tuple[str, str]] = [
    ("acid_insoluble_ash", "acid_insoluble_ash"),
    ("carbohydrate", "carbohydrate"),
    ("added_sugar", "added_sugar"),
    ("total_sugar", "total_sugar"),
    ("total_ash_wet", "total_ash_wet"),
    ("total_fat", "total_fat"),
    ("crude_fibre", "crude_fibre"),
    ("moisture", "moisture"),
    ("protein", "protein"),
    ("calories", "calories"),
]

SKIP_DIRS = {".git", ".pytest_cache", "reference", "downloads", "node_modules", "__pycache__"}


def should_process(path: Path) -> bool:
    if path.suffix != ".py":
        return False
    parts = set(path.parts)
    if parts & SKIP_DIRS:
        return False
    if "reference" in path.parts and "backup" in path.parts:
        return False
    return True


def main() -> None:
    changed = 0
    for path in ROOT.rglob("*.py"):
        if not should_process(path):
            continue
        text = path.read_text(encoding="utf-8")
        orig = text
        for old, new in REPLACEMENTS:
            text = text.replace(f'"{old}"', f'"{new}"')
            text = text.replace(f"'{old}'", f"'{new}'")
        if text != orig:
            path.write_text(text, encoding="utf-8")
            changed += 1
            print(path.relative_to(ROOT))
    print(f"Updated {changed} files")


if __name__ == "__main__":
    main()
