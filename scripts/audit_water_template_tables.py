"""Print table index map for reference/Water protocol 2025.docx (layout audit)."""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from docx import Document

from services.document_templates import WATER_PROTOCOL_PATH


def _cell_layout_line(cell) -> str:
    from docx.oxml.ns import qn

    parts: list[str] = []
    for para in cell.paragraphs:
        p_pr = para._element.pPr
        jc = ""
        tabs = False
        if p_pr is not None:
            j = p_pr.find(qn("w:jc"))
            if j is not None:
                jc = j.get(qn("w:val")) or ""
            tabs = p_pr.find(qn("w:tabs")) is not None
        text = (para.text or "").replace("\n", "|")[:50]
        parts.append(f"jc={jc or '-'} tabs={tabs} {text!r}")
    return " || ".join(parts)


def main() -> None:
    import sys

    from services.protocol_docx import WATER_REF_TABLE_TDS, WATER_TDS_FORMULA_ROW_INDICES

    ref = Document(str(WATER_PROTOCOL_PATH))
    print(f"tables: {len(ref.tables)}")
    for i, table in enumerate(ref.tables):
        ncol = len(table.columns) if table.rows else 0
        hdr = " | ".join((c.text or "").strip() for c in table.rows[0].cells)
        repeat = (
            len(table.rows) == 1
            and (table.rows[0].cells[0].text or "").strip().startswith("Protocol No")
        )
        print(f"{i}: cols={ncol} repeat={repeat} hdr={hdr[:80]}")
    if "--tds-formula" in sys.argv and WATER_REF_TABLE_TDS < len(ref.tables):
        t = ref.tables[WATER_REF_TABLE_TDS]
        for ri in WATER_TDS_FORMULA_ROW_INDICES:
            if ri < len(t.rows):
                print(f"TDS row {ri}: {_cell_layout_line(t.rows[ri].cells[0])}")


if __name__ == "__main__":
    main()
