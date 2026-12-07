"""Extract shared test helpers from test_protocol_flow monolith backup."""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BAK = ROOT / "tests/unit/test_protocol_flow.py.bak_before_split"
OUT = ROOT / "tests/unit/protocol_flow/docx_assertions.py"

HELPER_NAMES = {
    "_footer_text",
    "_header_text",
    "_header_has_logo",
    "_last_worksheet_table_index",
    "_empty_paragraphs_after_element",
    "_technical_manager_paragraph",
    "_is_protocol_disclaimer_paragraph",
    "_trailing_body_is_signature_block",
    "_full_document_text",
    "_document_has_page_break",
    "_observation_heading_index",
    "_page_break_before_observation",
    "_body_index_after_summary",
    "_first_worksheet_body_index",
    "_table_grid_col_inches",
    "_table_grid_col_twips",
    "_usable_page_width_inches",
    "_table_tbl_ind",
    "_table_grid_sum_twips",
    "_table_outer_right_edge_twips",
    "_canonical_worksheet_outer_frame",
    "_empty_paragraphs_between_summary_and_observation",
    "_row_has_cant_split",
    "_paragraph_has_keep_next",
    "_paragraph_has_keep_lines",
    "_paragraph_has_page_break_before",
    "_water_chemical_worksheet_tables",
    "_appearance_table",
    "_cell_run_font",
    "_paragraph_run_font",
    "_cell_has_no_wrap",
    "_has_blank_line_before_result_table",
}


def _node_start(node: ast.AST) -> int:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        starts = [node.lineno] + [d.lineno for d in node.decorator_list]
        return min(starts)
    return node.lineno


def main() -> None:
    text = BAK.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    tree = ast.parse(text)

    chunks: list[str] = []
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if node.name not in HELPER_NAMES:
            continue
        start_line = node.lineno
        if node.name == "_table_grid_col_inches":
            start_line = node.lineno
        else:
            start_line = _node_start(node)
            if any(
                isinstance(d, ast.Call)
                and getattr(getattr(d.func, "attr", None), "__eq__", None)
                and d.func.attr == "skipif"
                for d in node.decorator_list
            ):
                start_line = node.lineno
        chunk = "".join(lines[start_line - 1 : node.end_lineno])
        chunks.append(chunk.rstrip() + "\n\n")

    water_identity = """
def _water_section_header_identity(section) -> tuple[str, str, str]:
    \"\"\"Protocol no, issued-to, issued-by from first body identity row (water/micro layout).\"\"\"
    doc = section._document
    row = doc.tables[0].rows[0]
    proto = _cell_text(row.cells[1]) if len(row.cells) > 1 else ""
    issued_to = _cell_text(row.cells[3]) if len(row.cells) > 3 else ""
    issued_by = _cell_text(row.cells[5]) if len(row.cells) > 5 else ""
    return proto, issued_to, issued_by
"""

    header = '''"""DOCX inspection helpers for protocol flow unit tests."""

from __future__ import annotations

import re

from docx import Document
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

from services.protocol_docx import (
    NUTRITION_TEMPLATE_PATH,
    OBSERVATION_TABLE_HEADING,
    WATER_TEMPLATE_PATH,
)
from services.document_templates import PROTOCOL_HEADER_FOOTER_PATH
from tests.unit.protocol_flow.helpers_core import (
    _cell_text,
    _summary_table_index,
)

'''

    body = header + "".join(chunks) + water_identity.strip() + "\n"
    OUT.write_text(body, encoding="utf-8")
    print("wrote", OUT.relative_to(ROOT), "lines", body.count("\n") + 1)


if __name__ == "__main__":
    main()
