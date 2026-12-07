"""Split protocol_docx core into modules under 1000 lines each."""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "services" / "protocol_docx" / "_core_monolith_backup.py"
PKG = ROOT / "services" / "protocol_docx"

HEADER = '''"""Protocol DOCX submodule."""
from __future__ import annotations

import io
import logging
import re
from copy import deepcopy
from datetime import date
from pathlib import Path
from typing import Any, Optional

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt
from docx.table import Table
from docx.text.paragraph import Paragraph

from services.document_templates import (
    JAGGERY_PROTOCOL_PATH,
    MICRO_PROTOCOL_PATH,
    NUTRITION_PROTOCOL_PATH,
    PROTOCOL_HEADER_FOOTER_PATH,
    PROTOCOL_LETTERHEAD_LOGO_PATH,
    WATER_PROTOCOL_PATH,
)
from services.protocol_store import (
    ProtocolHeader,
    TestResultRow,
    format_analysis_date_range,
    format_protocol_disclaimer_paragraphs,
)
from services.samples import REPORT_FORMAT_WITHOUT_LOGO, SampleRecord, normalize_report_format
from services.input_store import primary_inputs, recalc_inputs
from services.number_format import (
    format_final_number,
    format_input_number,
    strip_analyst_label_suffix,
)
from services.protocols.test_catalog import (
    CATEGORY_WATER,
    TEST_CATALOG,
    catalog_keys_for_category,
    default_water_micro_procedure,
    food_formula_display,
    FOOD_FORMULA_DISPLAY,
    get_test,
    normalize_category,
    protein_normality_key,
    protein_normality_label,
    protein_titrant_from,
    test_unsaved_display_name,
)
from services.protocol_worksheet_bindings import (
    JAGGERY_SUGAR_READINGS,
    JAGGERY_SUGAR_TEST_KEYS,
    NUTRITION_SUGAR_READINGS,
    NUTRITION_SUGAR_TEST_KEYS,
    SUGAR_FORMULA_ROW_INDEX,
    WorksheetBinding,
    find_sugar_worksheet_table,
    food_formula_row_map,
    food_readings_row_map,
    food_worksheet_bindings_for_sample,
    resolve_binding_table,
    resolve_reading_row_index,
    table_text,
)
from services.protocol_docx.constants import *  # noqa: F403
from services.protocol_docx.constants import _WATER_STRUCT_SPACING_TWIPS
from services.protocol_docx import ooxml as _ooxml

_table_grid_col_twips = _ooxml._table_grid_col_twips
_ensure_table_tbl_pr = _ooxml._ensure_table_tbl_pr
_set_table_tbl_w = _ooxml._set_table_tbl_w
_table_tbl_ind_twips = _ooxml._table_tbl_ind_twips
_set_table_tbl_ind = _ooxml._set_table_tbl_ind
_apply_row_cell_widths_from_grid = _ooxml._apply_row_cell_widths_from_grid
_replace_table_grid_columns = _ooxml._replace_table_grid_columns
_set_table_equal_column_widths = _ooxml._set_table_equal_column_widths
_replace_table_grid_from_reference = _ooxml._replace_table_grid_from_reference
_set_table_single_column_width = _ooxml._set_table_single_column_width
_scale_table_grid_to_width = _ooxml._scale_table_grid_to_width
_table_grid_width_inches = _ooxml._table_grid_width_inches
_usable_page_width_inches = _ooxml._usable_page_width_inches
_make_table_inline = _ooxml._make_table_inline
_prune_table_to_column_count = _ooxml._prune_table_to_column_count
TARGET_PRINTABLE_WIDTH_TWIPS = _ooxml.TARGET_PRINTABLE_WIDTH_TWIPS

_WORKSHEET_CELL_MARGIN_TWIPS = 50
_WORKSHEET_CELL_SPACING_TWIPS = 40

logger = logging.getLogger(__name__)

'''

MODULE_ORDER = [
    "text_style",
    "formulas",
    "doc_ops",
    "doc_letterhead",
    "worksheet_common",
    "worksheet_summary",
    "food_layout",
    "water_worksheets",
    "water_micro",
    "water_finalize",
    "worksheet_fill",
    "fill",
]


def classify(name: str) -> str:
    n = name
    if n in {
        "fill_protocol_docx_bytes",
        "suggest_protocol_filename",
        "unsaved_selected_test_names",
        "append_protocol_disclaimer",
        "worked_formula_lines",
        "_protocol_layout_reference_path",
        "_template_path",
        "_is_food_protocol",
        "_worksheet_formulas_for",
        "_worksheet_readings_for",
    }:
        return "fill"
    if n in {"_finalize_water_protocol_doc", "apply_water_template_header_footer"}:
        return "water_finalize"
    if n.startswith("_finalize") or n in {
        "_normalize_water_page1_sample_table",
        "_unify_water_page1_tables_to_header",
        "_resync_water_page1_tables_from_reference",
        "_water_header_first_table",
        "_water_header_first_table_width_twips",
        "_water_page1_body_tables_for_width_unify",
        "_append_water_protocol_disclaimer",
        "_strip_water_body_signature_blocks",
        "_fill_water_template_signature_blocks",
        "_fill_water_body_signature_paragraphs",
        "_fill_water_micro_signature_paragraphs",
        "_ensure_water_protocol_footers",
        "_ensure_water_protocol_section_headers",
        "_ensure_water_micro_section_header",
        "_apply_water_protocol_letterhead_and_footer",
        "_clone_water_header_into_section",
        "_clone_water_footer_into_section",
        "_style_water_footer_tables",
        "_restore_water_footer_director_approval",
        "_apply_water_section_page_groups",
        "_apply_water_final_page_keep_together",
        "_apply_cant_split_all_water_body_tables",
        "_apply_water_structural_spacing",
        "_remove_water_body_prepared_signoff_tables",
    }:
        return "water_finalize"
    if "micro" in n and "water" in n or n.startswith("_water_micro") or n.startswith("_fill_water_micro"):
        return "water_micro"
    if n.startswith("_water") or n.startswith("_fill_water") or n.startswith("_sync_water") or n.startswith("_copy_water") or n.startswith("_restore_water") or n.startswith("_style_water") or n.startswith("_apply_water") and "micro" not in n:
        return "water_worksheets"
    if n.startswith("_nutrition") or n.startswith("_food") or n.startswith("_jaggery") or n.startswith("_normalize_food") or n.startswith("_normalize_jaggery") or n in {"resolve_food_worksheet_table", "_replace_page1_body_with_reference_layout", "_moisture_from", "_fill_sugar_formula_row", "_fill_sugar_formula_cell"}:
        return "food_layout"
    if n.startswith("_fill_worksheet") or n in {"_promote_inline_worksheet_section_titles", "_clean_bare_unit_placeholders", "_keep_page1_block_together", "_fill_reference_sample_info_table", "_apply_repeating_protocol_header"}:
        return "worksheet_fill"
    if n in {"worked_formula_lines"} or n.startswith("_formula") or n.startswith("_format_worksheet") or n.startswith("_fmt_num") or n.startswith("_input_num") or n.startswith("_result_context") or n.startswith("_answer") or n.startswith("_suffix_unit") or n.startswith("_format_reading") or n.startswith("_computed_result") or n.startswith("_split_worked"):
        return "formulas"
    if n.startswith("_apply_run") or n.startswith("_apply_paragraph_font") or n.startswith("_apply_cell_font") or n.startswith("_apply_table") or n.startswith("_set_cell") or n.startswith("_set_paragraph_text") or n.startswith("_cell_text") or n.startswith("_fmt_date") or n.startswith("_set_row_cant") or n.startswith("_set_cell_margin") or n.startswith("_set_paragraph_cell") or n.startswith("_apply_worksheet_cell") or n.startswith("_set_paragraph_keep") or n.startswith("_set_paragraph_page") or n.startswith("_set_paragraph_single") or n.startswith("_clear_paragraph") or n.startswith("_set_paragraph_ooxml") or n.startswith("_apply_water_page1") or n.startswith("_apply_water_protocol_identity") or n.startswith("_apply_protocol_identity") or n.startswith("_apply_sample_info") or n.startswith("_apply_footer_table"):
        return "text_style"
    if n.startswith("_copy_protocol") or n.startswith("_copy_table") or n.startswith("_remap_") or n.startswith("_apply_letterhead") or n.startswith("_fill_protocol_letterhead") or n.startswith("_fill_letterhead") or n.startswith("_nutrition_page1") or n.startswith("_nutrition_repeating") or n.startswith("_nutrition_header") or n.startswith("_nutrition_footer"):
        return "doc_letterhead"
    if n.startswith("_delete_") or n.startswith("_insert_") or n.startswith("_remove_") or n.startswith("_strip_") or n.startswith("_paragraph_") or n.startswith("_body_element") or n.startswith("_consolidate") or n.startswith("_apply_reference_page") or n.startswith("_copy_section") or n.startswith("_signature") or n.startswith("_replace_signature") or n.startswith("_replace_paragraph") or n.startswith("_replace_table") or n.startswith("_disclaimer_paragraph") or n.startswith("_merge_adjacent") or n.startswith("_insert_table_row") or n.startswith("_chain_") or n.startswith("_blank_director") or n.startswith("_apply_standard_protocol") or n.startswith("_apply_protocol_end") or n.startswith("_normalize_protocol_header") or n.startswith("_normalize_result_table") or n.startswith("_page1_sample_block") or n.startswith("_ensure_blank_line") or n.startswith("_normalize_protocol_typography") or n.startswith("_is_body_signature") or n.startswith("_insert_body_table") or n.startswith("_append_section"):
        return "doc_ops"
    if n.startswith("_rebuild") or n.startswith("_summary") or n.startswith("_find_summary") or n.startswith("_is_summary") or n.startswith("_prune_worksheet") or n.startswith("_renumber_worksheet") or n.startswith("_conducted") or n.startswith("_keys_for"):
        return "worksheet_summary"
    return "worksheet_common"


def main() -> None:
    text = SRC.read_text(encoding="utf-8")
    tree = ast.parse(text)
    lines = text.splitlines(keepends=True)

    buckets: dict[str, list[str]] = {m: [] for m in MODULE_ORDER}

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            mod = classify(node.name)
            if mod not in buckets:
                mod = "worksheet_common"
            chunk = "".join(lines[node.lineno - 1 : node.end_lineno])
            buckets[mod].append(chunk)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            chunk = "".join(lines[node.lineno - 1 : node.end_lineno])
            # route constants
            name = None
            if isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        name = t.id
            elif isinstance(node.target, ast.Name):
                name = node.target.id
            if name:
                if name.startswith("WATER_MICRO") or name in {"WATER_DIRECTOR_NAME", "WATER_DIRECTOR_ROLE"}:
                    buckets["water_worksheets"].append(chunk)
                elif name in {"BARE_UNIT_PLACEHOLDERS", "SECTION_TITLE_NUM_RE", "_OBSERVATION_SECTION_KEYWORDS", "RESULT_ONLY_ROW_LABELS", "RESULT_ONLY_TITLE_PATTERNS", "_FOOD_SUGAR_READING_SKIP_KEYS"}:
                    buckets["worksheet_common"].append(chunk)
                elif name == "WATER_MICRO_OBSERVATION_ROWS":
                    buckets["water_worksheets"].append(chunk)
                else:
                    buckets["worksheet_common"].append(chunk)

    # remove old split files
    for p in PKG.glob("*.py"):
        if p.name not in {"__init__.py", "constants.py", "ooxml.py", "core.py", "_core_monolith_backup.py"}:
            p.unlink()

    for mod in MODULE_ORDER:
        body = buckets.get(mod) or []
        if not body:
            continue
        content = HEADER + "".join(b if b.endswith("\n") else b + "\n" for b in body)
        (PKG / f"{mod}.py").write_text(content, encoding="utf-8")
        lc = content.count("\n")
        print(mod, lc)

    agg = '"""Aggregate protocol_docx submodules (stable import surface via __init__)."""\n\n'
    for mod in MODULE_ORDER:
        if (PKG / f"{mod}.py").exists():
            agg += f"from services.protocol_docx.{mod} import *  # noqa: F403\n"
    (PKG / "core.py").write_text(agg, encoding="utf-8")


if __name__ == "__main__":
    main()
