"""Split services/protocol_docx/core.py into domain modules (move-only refactor)."""

from __future__ import annotations

import ast
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "services" / "protocol_docx" / "core.py"
PKG = ROOT / "services" / "protocol_docx"

COMMON_HEADER = textwrap.dedent(
    '''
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

    logger = logging.getLogger(__name__)
    '''
).strip() + "\n\n"

# Explicit module targets for fill orchestration + public API
FILL_NAMES = {
    "_protocol_layout_reference_path",
    "_template_path",
    "_is_food_protocol",
    "_worksheet_formulas_for",
    "_worksheet_readings_for",
    "fill_protocol_docx_bytes",
    "suggest_protocol_filename",
    "unsaved_selected_test_names",
    "append_protocol_disclaimer",
    "worked_formula_lines",
}

WATER_MICRO_PREFIXES = ("_water_micro", "_fill_water_micro", "_compact_water_micro")
WATER_FINALIZE_NAMES = {
    "_finalize_water_protocol_doc",
    "apply_water_template_header_footer",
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
}

FOOD_PREFIXES = (
    "_nutrition",
    "_food",
    "_jaggery",
    "_fill_nutrition",
    "_fill_jaggery",
    "_normalize_food",
    "_normalize_jaggery",
    "_is_food",
    "_canonical_food",
    "_unify_food",
    "_apply_food",
    "_fill_sugar",
    "_fill_food",
    "_promote_appearance",
    "_appearance_result",
    "_is_appearance",
    "resolve_food",
    "_replace_page1_body",
    "_is_nutrition",
    "_apply_nutrition",
    "_carbohydrate_heading",
    "_tail_formula_paragraphs",
    "_moisture_from",
)

TEXT_STYLE_PREFIXES = (
    "_apply_run",
    "_apply_paragraph_font",
    "_apply_cell_font",
    "_apply_table_font",
    "_apply_table_header",
    "_apply_table_data",
    "_apply_protocol_identity",
    "_apply_sample_info",
    "_apply_footer_table",
    "_apply_water_page1_sample",
    "_apply_water_protocol_identity",
    "_set_cell",
    "_set_paragraph_text",
    "_cell_text",
    "_fmt_date",
    "_set_cell_no_wrap",
    "_set_row_cant_split",
    "_set_cell_margins",
    "_set_paragraph_cell_spacing",
    "_apply_worksheet_cell_padding",
    "_set_paragraph_keep",
    "_set_paragraph_page_break",
    "_set_paragraph_single_line",
    "_clear_paragraph",
    "_set_paragraph_ooxml",
    "_apply_table_borders",
)

FORMULA_NAMES = {
    "_formula_lines",
    "_split_worked_formula_line",
    "_formula_readings_text",
    "_format_worksheet_formula_description",
    "_format_worksheet_reading_line",
    "_fmt_num",
    "_input_num",
    "_result_context",
    "_computed_result_value",
    "_answer_text",
    "_answer_from_value",
    "_suffix_unit",
    "_input_field_unit",
    "_format_reading_text",
    "_fill_sugar_formula_cell",
    "_fill_sugar_formula_row",
}


def _classify(name: str) -> str:
    if name in FILL_NAMES:
        return "fill"
    if name in WATER_FINALIZE_NAMES:
        return "water_finalize"
    if name.startswith("_water_micro") or name.startswith("_fill_water_micro"):
        return "water_micro"
    if name.startswith("_micro_block") or name == "_paragraph_is_in_micro_section":
        return "water_micro"
    if name.startswith("_water") or name.startswith("_fill_water") or name.startswith("_sync_water"):
        return "water_worksheets"
    if name == "apply_water_template_header_footer":
        return "water_finalize"
    if any(name.startswith(p) for p in FOOD_PREFIXES):
        return "food_layout"
    if name in FORMULA_NAMES or name == "worked_formula_lines":
        return "formulas"
    if any(name.startswith(p) for p in TEXT_STYLE_PREFIXES):
        return "text_style"
    if name.startswith("_fill_worksheet") or name in {
        "_promote_inline_worksheet_section_titles",
        "_clean_bare_unit_placeholders",
        "_keep_page1_block_together",
        "_fill_reference_sample_info_table",
        "_apply_repeating_protocol_header",
    }:
        return "worksheet_fill"
    return "worksheet_common"


def main() -> None:
    src = CORE.read_text(encoding="utf-8")
    tree = ast.parse(src)
    lines = src.splitlines(keepends=True)

    # Top-level slice indices
    chunks: dict[str, list[tuple[int, int, str]]] = {
        m: [] for m in [
            "text_style",
            "doc_ops",
            "formulas",
            "worksheet_common",
            "food_layout",
            "water_worksheets",
            "water_micro",
            "water_finalize",
            "worksheet_fill",
            "fill",
        ]
    }

    module_level: dict[str, list[str]] = {k: [] for k in chunks}

    body_start = 0
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            name = node.name
            mod = _classify(name)
            chunks[mod].append((node.lineno - 1, node.end_lineno, name))
        elif isinstance(node, ast.ClassDef):
            chunks["worksheet_common"].append((node.lineno - 1, node.end_lineno, node.name))
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    mod = _classify(t.id)
                    if mod == "worksheet_common" and t.id.startswith("WATER_"):
                        mod = "water_worksheets"
                    if t.id in {"WATER_MICRO_OBSERVATION_ROWS", "WATER_DIRECTOR_NAME", "WATER_DIRECTOR_ROLE"}:
                        mod = "water_worksheets"
                    if t.id in {
                        "BARE_UNIT_PLACEHOLDERS",
                        "SECTION_TITLE_NUM_RE",
                        "_OBSERVATION_SECTION_KEYWORDS",
                        "RESULT_ONLY_ROW_LABELS",
                        "RESULT_ONLY_TITLE_PATTERNS",
                        "WORKSHEET_RESULT_CELLS",
                        "_FOOD_SUGAR_READING_SKIP_KEYS",
                    }:
                        mod = "worksheet_common"
                    module_level[mod].append("".join(lines[node.lineno - 1 : node.end_lineno]))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            mod = _classify(node.target.id)
            module_level[mod].append("".join(lines[node.lineno - 1 : node.end_lineno]))

    # Reclassify doc_ops by name patterns
    doc_ops_names = {
        n
        for _, _, n in sum(chunks.values(), [])
        if n.startswith(
            (
                "_delete_",
                "_insert_",
                "_remove_",
                "_strip_",
                "_append_section",
                "_paragraph_",
                "_body_element",
                "_consolidate",
                "_apply_reference",
                "_copy_section",
                "_copy_protocol",
                "_copy_table",
                "_remap_",
                "_apply_letterhead",
                "_fill_protocol_letterhead",
                "_fill_letterhead",
                "_is_body_signature",
                "_signature_",
                "_replace_signature",
                "_replace_paragraph",
                "_replace_table",
                "_disclaimer_paragraph",
                "_merge_adjacent",
                "_insert_table_row",
                "_chain_signature",
                "_chain_keep",
                "_chain_nonempty",
                "_chain_formula",
                "_blank_director",
                "_apply_standard_protocol_footer",
                "_apply_protocol_end_signatures",
                "_normalize_protocol_header",
                "_normalize_result_table",
                "_page1_sample_block",
                "_ensure_blank_line",
                "_normalize_protocol_typography",
            )
        )
    }
    for mod in list(chunks):
        moved = []
        kept = []
        for item in chunks[mod]:
            if item[2] in doc_ops_names and mod not in {"fill", "water_finalize", "food_layout"}:
                moved.append(item)
            else:
                kept.append(item)
        chunks[mod] = kept
        chunks["doc_ops"].extend(moved)

    for mod, items in chunks.items():
        if not items and not module_level[mod]:
            continue
        parts = [f'"""Protocol DOCX — {mod.replace("_", " ")}."""\n\n', COMMON_HEADER]
        for block in module_level[mod]:
            parts.append(block)
            if not block.endswith("\n"):
                parts.append("\n")
        for start, end, _name in sorted(items, key=lambda x: x[0]):
            parts.append("".join(lines[start:end]))
            if not parts[-1].endswith("\n"):
                parts.append("\n")
        out = PKG / f"{mod}.py"
        out.write_text("".join(parts), encoding="utf-8")
        print(f"wrote {out.name}: {out.read_text(encoding='utf-8').count(chr(10))} lines")

    # core.py becomes aggregator
    agg = ['"""Compatibility aggregate; import submodules."""\n\n']
    for mod in [
        "text_style",
        "doc_ops",
        "formulas",
        "worksheet_common",
        "food_layout",
        "water_worksheets",
        "water_micro",
        "water_finalize",
        "worksheet_fill",
        "fill",
    ]:
        agg.append(f"from services.protocol_docx.{mod} import *  # noqa: F403\n")
    CORE.write_text("".join(agg), encoding="utf-8")
    print("updated core.py aggregator")


if __name__ == "__main__":
    main()
