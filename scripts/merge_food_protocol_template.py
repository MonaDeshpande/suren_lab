"""
One-off: append FSSAI-only worksheet blocks from Jaggery Protocol into
Basic Nutrition Protocol 2026.docx (unified food template).

Run from repo root: python scripts/merge_food_protocol_template.py
"""

from __future__ import annotations

import shutil
from copy import deepcopy
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn

ROOT = Path(__file__).resolve().parent.parent
NUTRITION_PATH = ROOT / "reference" / "Basic Nutrition Protocol 2026.docx"
JAGGERY_PATH = ROOT / "reference" / "Jaggery Protocol LLP.docx"
BACKUP_PATH = ROOT / "reference" / "Basic Nutrition Protocol 2026.pre_merge.docx"

# Jaggery tables to append (FSSAI / jaggery-only worksheets not in nutrition base).
JAGGERY_APPEND_TABLE_INDICES = (6, 9, 10, 12, 14, 15)


def _body_children(doc: Document):
    return list(doc.element.body)


def _is_sect_pr(el) -> bool:
    return el.tag == qn("w:sectPr")


def _table_index_for_element(body_children, target_tbl) -> int | None:
    idx = -1
    for el in body_children:
        if el.tag == qn("w:tbl"):
            idx += 1
            if el is target_tbl:
                return idx
    return None


def _elements_to_append(jag: Document) -> list:
    body = _body_children(jag)
    out: list = []
    seen_tbl: set[int] = set()
    for tidx in JAGGERY_APPEND_TABLE_INDICES:
        if tidx >= len(jag.tables):
            raise SystemExit(f"Jaggery table {tidx} missing")
        tbl_el = jag.tables[tidx]._tbl
        pos = body.index(tbl_el)
        # Include one paragraph immediately before the table (section title line).
        if pos > 0 and body[pos - 1].tag == qn("w:p"):
            prev = body[pos - 1]
            prev_text = "".join(
                t.text or "" for t in prev.iter() if t.tag == qn("w:t")
            ).strip()
            if prev_text and "protocol no" not in prev_text.lower():
                if prev not in out:
                    out.append(prev)
        if tidx not in seen_tbl:
            out.append(tbl_el)
            seen_tbl.add(tidx)
    return out


def main() -> None:
    if not NUTRITION_PATH.exists() or not JAGGERY_PATH.exists():
        raise SystemExit("Missing nutrition or jaggery protocol reference file")

    if not BACKUP_PATH.exists():
        shutil.copy2(NUTRITION_PATH, BACKUP_PATH)

    nut = Document(str(NUTRITION_PATH))
    jag = Document(str(JAGGERY_PATH))
    to_copy = _elements_to_append(jag)
    body = nut.element.body
    insert_at = len(body)
    for i, el in enumerate(body):
        if _is_sect_pr(el):
            insert_at = i
            break
    for el in to_copy:
        body.insert(insert_at, deepcopy(el))
        insert_at += 1

    nut.save(str(NUTRITION_PATH))
    merged = Document(str(NUTRITION_PATH))
    print(f"Saved {NUTRITION_PATH.name}: {len(merged.tables)} tables")
    for i, t in enumerate(merged.tables):
        hint = (t.rows[0].cells[0].text or "")[:70].replace("\n", " ")
        print(f"  t{i}: {hint}")


if __name__ == "__main__":
    main()
