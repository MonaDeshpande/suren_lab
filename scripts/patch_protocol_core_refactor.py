"""One-off: wire core.py to constants/ooxml and remove duplicate definitions."""
from pathlib import Path

path = Path("services/protocol_docx/core.py")
text = path.read_text(encoding="utf-8")

insert = """
from services.protocol_docx.constants import *  # noqa: F403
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

"""

marker = "from services.protocol_worksheet_bindings import ("
idx = text.index(marker)
end = text.index(")", idx) + 1
text = text[:end] + insert + text[end:]

keep_ref_fn = """
logger = logging.getLogger(__name__)


def _protocol_layout_reference_path() -> Path:
    \"\"\"Canonical client header/footer reference; falls back to nutrition template.\"\"\"
    if PROTOCOL_HEADER_FOOTER_PATH.exists():
        return PROTOCOL_HEADER_FOOTER_PATH
    logger.warning(
        "Protocol header/footer reference missing: %s — using nutrition template.",
        PROTOCOL_HEADER_FOOTER_PATH,
    )
    return NUTRITION_TEMPLATE_PATH

"""

if "WATER_TEMPLATE_PATH = WATER_PROTOCOL_PATH" in text:
    start = text.index("WATER_TEMPLATE_PATH = WATER_PROTOCOL_PATH")
    end_block = text.index("NUTRITION_PARAGRAPH_FORMULA_TESTS = FOOD_PARAGRAPH_FORMULA_TESTS")
    end_block = text.index("\n", end_block) + 1
    text = text[:start] + keep_ref_fn + text[end_block:]

if "PROTOCOL_HEADER_FONT = (" in text:
    start2 = text.index("PROTOCOL_HEADER_FONT = (")
    end2 = text.index("_WATER_STRUCT_SPACING_TWIPS = int(Pt(2).twips)")
    end2 = text.index("\n", end2) + 1
    text = text[:start2] + text[end2:]

s = text.find("def _set_table_equal_column_widths(")
if s != -1:
    e = text.find("def _normalize_protocol_header_single_line", s)
    if e != -1:
        text = text[:s] + text[e:]

s = text.find("def _make_table_inline(table) -> None:")
if s != -1:
    e = text.find("def _set_paragraph_keep_with_next", s)
    if e != -1:
        text = text[:s] + text[e:]

s = text.find("def _table_grid_col_twips(table) -> list[int]:")
if s != -1:
    e = text.find("def _worksheet_third_column_header", s)
    if e != -1:
        text = text[:s] + text[e:]

dup = 'SUMMARY_HEADER_LABELS = ("Sr No.", "Parameter", "Method", "Result", "Unit")\nOBSERVATION_TABLE_HEADING = "OBSERVATION TABLE :"\n\n'
if text.count(dup) >= 1:
    text = text.replace(dup, "", 1)

path.write_text(text, encoding="utf-8")
print("patched core.py")
