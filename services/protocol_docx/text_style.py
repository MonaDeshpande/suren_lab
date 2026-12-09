"""Protocol DOCX part 1 (bootstrap + defs)."""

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

def _protocol_layout_reference_path() -> Path:
    """Canonical client header/footer reference; falls back to nutrition template."""
    if PROTOCOL_HEADER_FOOTER_PATH.exists():
        return PROTOCOL_HEADER_FOOTER_PATH
    logger.warning(
        "Protocol header/footer reference missing: %s — using nutrition template.",
        PROTOCOL_HEADER_FOOTER_PATH,
    )
    return NUTRITION_TEMPLATE_PATH
def _template_path(sample: SampleRecord) -> Path:
    if normalize_category(sample.category) == CATEGORY_WATER:
        return WATER_TEMPLATE_PATH
    return NUTRITION_TEMPLATE_PATH
def _is_food_protocol(sample: SampleRecord) -> bool:
    return normalize_category(sample.category) != CATEGORY_WATER
def _worksheet_formulas_for(sample: SampleRecord) -> dict[str, tuple[int, list[int]]]:
    if normalize_category(sample.category) == CATEGORY_WATER:
        return WATER_WORKSHEET_FORMULAS
    return food_formula_row_map(sample)
def _worksheet_readings_for(
    sample: SampleRecord,
) -> dict[str, tuple[int, list[tuple[int, str]]]]:
    if normalize_category(sample.category) == CATEGORY_WATER:
        return WATER_WORKSHEET_READINGS
    return food_readings_row_map(sample)
def _analysis_date_display(header: ProtocolHeader) -> str:
    return format_analysis_date_range(
        header.date_of_analysis_from,
        header.date_of_analysis_to,
        legacy_single=header.date_of_analysis,
    )
def _fmt_date(d: Optional[date]) -> str:
    if d is None:
        return ""
    return d.strftime("%d/%m/%Y")
def _cell_text(cell) -> str:
    """Full cell text across paragraphs (trimmed)."""
    return "\n".join(p.text for p in cell.paragraphs).strip()
def _set_cell(cell, text: str) -> None:
    """
    Replace cell text in-place, preserving first-paragraph alignment and fonts.

    Uses run-level updates instead of ``cell.text = …`` or ``paragraph.text = …``
    so template jc / rPr survive printed fill values.
    """
    text = text or ""
    if not cell.paragraphs:
        cell.text = text
        return
    _set_paragraph_text(cell.paragraphs[0], text)
    for para in cell.paragraphs[1:]:
        _set_paragraph_text(para, "")


def _set_cell_multiline(cell, text: str) -> None:
    """Replace cell text with one paragraph per line (preserves first-para formatting)."""
    text = text or ""
    lines = text.split("\n") if text else [""]
    if not cell.paragraphs:
        cell.text = text
        return
    while len(cell.paragraphs) < len(lines):
        cell.add_paragraph("")
    for i, line in enumerate(lines):
        _set_paragraph_text(cell.paragraphs[i], line)
    for j in range(len(lines), len(cell.paragraphs)):
        _set_paragraph_text(cell.paragraphs[j], "")
def _set_paragraph_text(paragraph, text: str) -> None:
    """Replace a single paragraph's text, clearing extra runs."""
    text = text or ""
    if not paragraph.runs:
        paragraph.text = text
        return
    paragraph.runs[0].text = text
    for run in paragraph.runs[1:]:
        run.text = ""
def _apply_run_font(
    run,
    name: str,
    size_pt: float,
    *,
    bold: bool = False,
) -> None:
    """Set explicit font family, size, and optional bold on a run."""
    r_pr = run._element.get_or_add_rPr()
    r_fonts = r_pr.find(qn("w:rFonts"))
    if r_fonts is None:
        r_fonts = OxmlElement("w:rFonts")
        r_pr.insert(0, r_fonts)
    for attr in (qn("w:ascii"), qn("w:hAnsi"), qn("w:cs")):
        r_fonts.set(attr, name)
    half_points = str(int(round(size_pt * 2)))
    for tag_name in ("w:sz", "w:szCs"):
        sz_el = r_pr.find(qn(tag_name))
        if sz_el is None:
            sz_el = OxmlElement(tag_name)
            r_pr.append(sz_el)
        sz_el.set(qn("w:val"), half_points)
    b_el = r_pr.find(qn("w:b"))
    if bold:
        if b_el is None:
            r_pr.append(OxmlElement("w:b"))
    elif b_el is not None:
        r_pr.remove(b_el)
def _apply_paragraph_font(
    paragraph: Paragraph,
    name: str,
    size_pt: float,
    *,
    bold: bool = False,
) -> None:
    if not paragraph.runs:
        run = paragraph.add_run(paragraph.text or "")
        if paragraph.text:
            paragraph.text = ""
    for run in paragraph.runs:
        _apply_run_font(run, name, size_pt, bold=bold)
def _apply_cell_font(
    cell,
    name: str,
    size_pt: float,
    *,
    bold: bool = False,
) -> None:
    for paragraph in cell.paragraphs:
        _apply_paragraph_font(paragraph, name, size_pt, bold=bold)
def _apply_table_font(
    table,
    name: str,
    size_pt: float,
    *,
    bold: bool = False,
) -> None:
    for row in table.rows:
        for cell in row.cells:
            _apply_cell_font(cell, name, size_pt, bold=bold)
def _apply_table_header_row_font(table, row_index: int = 0) -> None:
    name, size = TABLE_HEADER_FONT
    if row_index >= len(table.rows):
        return
    for cell in table.rows[row_index].cells:
        _apply_cell_font(cell, name, size, bold=True)
def _apply_table_data_fonts(table) -> None:
    data_name, data_size = TABLE_DATA_FONT
    for row in table.rows[1:]:
        for cell in row.cells:
            _apply_cell_font(cell, data_name, data_size)
def _apply_protocol_identity_row_fonts(row) -> None:
    name, size = PROTOCOL_HEADER_FONT
    for cell in row.cells:
        _apply_cell_font(cell, name, size)
        _set_cell_no_wrap(cell)
def _apply_water_page1_sample_row_fonts(table) -> None:
    label_name, label_size = TABLE_HEADER_FONT
    data_name, data_size = TABLE_DATA_FONT
    for row_idx in (2, 3):
        if row_idx >= len(table.rows):
            continue
        for col_idx, cell in enumerate(table.rows[row_idx].cells):
            if col_idx in (0, 4):
                _apply_cell_font(cell, label_name, label_size, bold=True)
            elif col_idx in (3, 7):
                _apply_cell_font(cell, data_name, data_size)
def _apply_run_color(run, color_hex: str) -> None:
    color = (color_hex or "").lstrip("#").upper()
    if not color:
        return
    r_pr = run._element.get_or_add_rPr()
    color_el = r_pr.find(qn("w:color"))
    if color_el is None:
        color_el = OxmlElement("w:color")
        r_pr.append(color_el)
    color_el.set(qn("w:val"), color)
def _apply_water_protocol_identity_row_fonts(row) -> None:
    name, size = WATER_PROTOCOL_HEADER_FONT
    for cell in row.cells:
        _apply_cell_font(cell, name, size)
        _set_cell_no_wrap(cell)
def _apply_water_page1_sample_row_fonts_styled(table) -> None:
    label_name, label_size = WATER_TABLE_HEADER_FONT
    data_name, data_size = WATER_TABLE_DATA_FONT
    for row_idx in (2, 3):
        if row_idx >= len(table.rows):
            continue
        for col_idx, cell in enumerate(table.rows[row_idx].cells):
            if col_idx in (0, 4):
                _apply_cell_font(cell, label_name, label_size, bold=True)
            elif col_idx in (3, 7):
                _apply_cell_font(cell, data_name, data_size)
def _apply_sample_info_table_fonts(table) -> None:
    label_name, label_size = TABLE_HEADER_FONT
    data_name, data_size = TABLE_DATA_FONT
    for row in table.rows:
        for col_idx, cell in enumerate(row.cells):
            if col_idx in (0, 2):
                _apply_cell_font(cell, label_name, label_size, bold=True)
            else:
                _apply_cell_font(cell, data_name, data_size)
def _apply_footer_table_fonts(table) -> None:
    label_name, label_size = TABLE_HEADER_FONT
    data_name, data_size = TABLE_DATA_FONT
    for row in table.rows:
        if row.cells:
            _apply_cell_font(row.cells[0], label_name, label_size, bold=True)
        if len(row.cells) > 1:
            _apply_cell_font(row.cells[1], data_name, data_size)
def _set_cell_no_wrap(cell) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    if tc_pr.find(qn("w:noWrap")) is None:
        tc_pr.append(OxmlElement("w:noWrap"))
def _normalize_protocol_header_single_line(table) -> None:
    """Keep Protocol No header labels/values on one line."""
    _set_table_equal_column_widths(table)
    for row in table.rows:
        for cell in row.cells:
            _set_cell_no_wrap(cell)
def _normalize_result_table_title(doc: Document) -> None:
    for paragraph in doc.paragraphs:
        if (paragraph.text or "").strip() != "Result Table:":
            continue
        _set_paragraph_text(paragraph, "Result Table:")
        title_name, title_size = RESULT_TABLE_TITLE_FONT
        _apply_paragraph_font(paragraph, title_name, title_size, bold=True)
        return
def _page1_sample_block_table(doc: Document, sample: SampleRecord):
    if normalize_category(sample.category) == CATEGORY_WATER:
        if doc.tables and len(doc.tables[0].rows) >= 2:
            first = (doc.tables[0].rows[0].cells[0].text or "").strip().lower()
            if first.startswith("protocol no"):
                return doc.tables[0]
        return None
    for table in doc.tables:
        if _is_sample_info_table(table):
            return table
    return None
def _ensure_blank_line_before_result_table(
    doc: Document,
    sample: SampleRecord,
) -> None:
    block_table = _page1_sample_block_table(doc, sample)
    if block_table is None:
        return
    tbl_el = block_table._tbl
    next_el = tbl_el.getnext()
    if next_el is None:
        return
    if next_el.tag.endswith("p"):
        para = Paragraph(next_el, doc)
        text = (para.text or "").strip()
        if text == "Result Table:":
            blank = OxmlElement("w:p")
            tbl_el.addnext(blank)
            return
        if not text:
            following = next_el.getnext()
            if following is not None and following.tag.endswith("p"):
                following_text = (Paragraph(following, doc).text or "").strip()
                if following_text == "Result Table:":
                    return
    if next_el.tag.endswith("p") and (
        Paragraph(next_el, doc).text or ""
    ).strip() == "Result Table:":
        blank = OxmlElement("w:p")
        tbl_el.addnext(blank)
def _mark_paragraph_bold(paragraph: Paragraph) -> None:
    """Turn on bold and leave the font and size already on the paragraph."""
    if not paragraph.runs and (paragraph.text or "").strip():
        paragraph.add_run(paragraph.text)
    for run in paragraph.runs:
        if not (run.text or ""):
            continue
        r_pr = run._element.get_or_add_rPr()
        if r_pr.find(qn("w:b")) is None:
            r_pr.append(OxmlElement("w:b"))
        if r_pr.find(qn("w:bCs")) is None:
            r_pr.append(OxmlElement("w:bCs"))


def _test_name_columns(table) -> list[int]:
    """Summary or 'Name of test' columns. Worksheet reading columns are skipped."""
    if not table.rows:
        return []
    headers = [(cell.text or "").strip().lower() for cell in table.rows[0].cells]
    if not (_is_summary_table(table) or any("name of test" in header for header in headers)):
        return []
    columns: list[int] = []
    for index, header in enumerate(headers):
        if "name of test" in header or header in {"parameter", "parameters"}:
            columns.append(index)
    return columns


def _bold_protocol_test_names(doc: Document) -> None:
    """Bold worksheet section titles and the test-name column of summary tables."""
    for paragraph in doc.paragraphs:
        first = (paragraph.text or "").split("\n", 1)[0].strip()
        if _is_observation_section_title_line(first):
            _mark_paragraph_bold(paragraph)
    for table in doc.tables:
        for index in _test_name_columns(table):
            for row in table.rows[1:]:
                if index >= len(row.cells):
                    continue
                for paragraph in row.cells[index].paragraphs:
                    _mark_paragraph_bold(paragraph)


def _normalize_protocol_typography(doc: Document, sample: SampleRecord) -> None:
    """Apply Cambria typography to food-protocol documents (water keeps template fonts)."""
    if normalize_category(sample.category) == CATEGORY_WATER:
        return
    _normalize_result_table_title(doc)
    header_name, header_size = PROTOCOL_HEADER_FONT
    table_header_font = TABLE_HEADER_FONT
    table_data_font = TABLE_DATA_FONT

    for section in doc.sections:
        for table in section.header.tables:
            if table.rows and len(table.rows[0].cells) >= 6:
                _apply_table_font(table, header_name, header_size)
                _normalize_protocol_header_single_line(table)

    for table in doc.tables:
        if _is_summary_table(table):
            h_name, h_size = table_header_font
            d_name, d_size = table_data_font
            if table.rows:
                for cell in table.rows[0].cells:
                    _apply_cell_font(cell, h_name, h_size, bold=True)
            for row in table.rows[1:]:
                for cell in row.cells:
                    _apply_cell_font(cell, d_name, d_size)
        elif _is_worksheet_table(table):
            if table.rows:
                for cell in table.rows[0].cells:
                    _apply_cell_font(
                        cell, table_header_font[0], table_header_font[1], bold=True
                    )
            for row in table.rows[1:]:
                for cell in row.cells:
                    _apply_cell_font(cell, table_data_font[0], table_data_font[1])
        elif _is_sample_info_table(table):
            _apply_sample_info_table_fonts(table)
        elif _is_appearance_only_table(table):
            _apply_table_font(table, TABLE_DATA_FONT[0], TABLE_DATA_FONT[1])

    for section in doc.sections:
        for table in section.footer.tables:
            _apply_footer_table_fonts(table)
def _set_row_cant_split(row) -> None:
    """Prevent a table row from splitting across pages."""
    tr_pr = row._tr.get_or_add_trPr()
    if tr_pr.find(qn("w:cantSplit")) is None:
        tr_pr.append(OxmlElement("w:cantSplit"))
_WORKSHEET_CELL_MARGIN_TWIPS = 50
_WORKSHEET_CELL_SPACING_TWIPS = 40
def _set_cell_margins(cell, margin_twips: int = _WORKSHEET_CELL_MARGIN_TWIPS) -> None:
    """Inset worksheet cell text from borders (w:tcMar)."""
    tc_pr = cell._tc.get_or_add_tcPr()
    existing = tc_pr.find(qn("w:tcMar"))
    if existing is not None:
        tc_pr.remove(existing)
    tc_mar = OxmlElement("w:tcMar")
    for side in ("top", "left", "bottom", "right"):
        side_el = OxmlElement(f"w:{side}")
        side_el.set(qn("w:w"), str(margin_twips))
        side_el.set(qn("w:type"), "dxa")
        tc_mar.append(side_el)
    tc_pr.append(tc_mar)
def _set_paragraph_cell_spacing(
    paragraph,
    *,
    before: int = _WORKSHEET_CELL_SPACING_TWIPS,
    after: int = _WORKSHEET_CELL_SPACING_TWIPS,
) -> None:
    """Light vertical spacing inside worksheet cells."""
    p_pr = paragraph._element.get_or_add_pPr()
    spacing = p_pr.find(qn("w:spacing"))
    if spacing is None:
        spacing = OxmlElement("w:spacing")
        p_pr.append(spacing)
    spacing.set(qn("w:before"), str(before))
    spacing.set(qn("w:after"), str(after))
def _apply_worksheet_cell_padding(table) -> None:
    """Readable inset between cell borders and text on observation worksheets."""
    for row in table.rows:
        for cell in row.cells:
            _set_cell_margins(cell)
            for para in cell.paragraphs:
                _set_paragraph_cell_spacing(para)
def _set_paragraph_keep_with_next(paragraph) -> None:
    """Keep paragraph with the following block (e.g. section title + table)."""
    p_pr = paragraph._element.get_or_add_pPr()
    if p_pr.find(qn("w:keepNext")) is None:
        p_pr.append(OxmlElement("w:keepNext"))
def _set_paragraph_page_break_before(paragraph: Paragraph) -> None:
    """Force the following block to start on a new page (Word w:pageBreakBefore)."""
    p_pr = paragraph._element.get_or_add_pPr()
    if p_pr.find(qn("w:pageBreakBefore")) is None:
        p_pr.append(OxmlElement("w:pageBreakBefore"))
def _set_paragraph_keep_lines(paragraph: Paragraph) -> None:
    """Avoid splitting a short formula paragraph across pages."""
    p_pr = paragraph._element.get_or_add_pPr()
    if p_pr.find(qn("w:keepLines")) is None:
        p_pr.append(OxmlElement("w:keepLines"))
def _paragraphs_in_table(table: Table) -> list[Paragraph]:
    paras: list[Paragraph] = []
    for row in table.rows:
        for cell in row.cells:
            for para in cell.paragraphs:
                if (para.text or "").strip():
                    paras.append(para)
    return paras
def _is_nutrition_body_formula_paragraph(text: str) -> bool:
    """Basic Nutrition calculation paragraphs between worksheets (not worksheet tail)."""
    lower = (text or "").lower()
    if "moisture + ash + fat + protein" in lower:
        return True
    if "(protein + carbohydrate)" in lower:
        return True
    if "protein" in lower and "carbohydrate" in lower and "x 4" in lower:
        return True
    return False
def _is_nutrition_paragraph_formula_heading(first_line: str) -> bool:
    """Numbered Carbohydrate / Energy heading lines with no worksheet table."""
    raw = (first_line or "").strip()
    if not raw or len(raw) > 48 or not raw.rstrip().endswith("="):
        return False
    stripped = SECTION_TITLE_NUM_RE.sub("", raw, count=1).strip().lstrip(". ").lower()
    return stripped.startswith("carbohydrate") or stripped.startswith("energy")
def _tail_formula_paragraphs_after_table(
    doc: Document, table_el
) -> list[Paragraph]:
    """Body paragraphs after a worksheet until the next section title or table."""
    paras: list[Paragraph] = []
    next_el = table_el.getnext()
    while next_el is not None:
        if next_el.tag.endswith("tbl"):
            break
        if next_el.tag.endswith("p"):
            para = Paragraph(next_el, doc)
            text = (para.text or "").strip()
            if not text or _paragraph_is_page_break_only(next_el):
                next_el = next_el.getnext()
                continue
            if _is_observation_heading(text):
                break
            first = text.split("\n", 1)[0].strip()
            if _is_nutrition_body_formula_paragraph(text):
                break
            if _is_nutrition_paragraph_formula_heading(first):
                break
            if _is_observation_section_title_line(first):
                break
            if _is_body_signature_paragraph(text):
                break
            paras.append(para)
        next_el = next_el.getnext()
    return paras
def _chain_keep_with_next(paragraphs: list[Paragraph]) -> None:
    """Link paragraphs so the group moves to the next page together when needed."""
    for para in paragraphs[:-1]:
        if (para.text or "").strip():
            _set_paragraph_keep_with_next(para)
            _set_paragraph_keep_lines(para)
def _chain_nonempty_paragraphs_in_cell(cell) -> None:
    """Keep multi-paragraph formula blocks inside one worksheet cell on one page."""
    paras = [p for p in cell.paragraphs if (p.text or "").strip()]
    if len(paras) < 2:
        if paras:
            _set_paragraph_keep_lines(paras[0])
        return
    _chain_keep_with_next(paras)
    _set_paragraph_keep_lines(paras[-1])
def _chain_formula_rows_together(table, row_indices: list[int]) -> None:
    """Link consecutive formula rows so symbolic + worked lines do not split across pages."""
    paras: list[Paragraph] = []
    for row_idx in row_indices:
        if row_idx >= len(table.rows):
            continue
        row = table.rows[row_idx]
        for cell in row.cells:
            for para in cell.paragraphs:
                if (para.text or "").strip():
                    paras.append(para)
    if len(paras) >= 2:
        _chain_keep_with_next(paras)
        _set_paragraph_keep_lines(paras[-1])
def _carbohydrate_heading_before_formula(
    doc: Document,
    formula_para: Paragraph,
) -> Paragraph | None:
    prev = formula_para._element.getprevious()
    while prev is not None:
        if prev.tag.endswith("tbl"):
            break
        if prev.tag.endswith("p"):
            para = Paragraph(prev, doc)
            text = (para.text or "").strip()
            if not text or _paragraph_is_page_break_only(prev):
                prev = prev.getprevious()
                continue
            first = text.split("\n", 1)[0].strip()
            if _is_nutrition_paragraph_formula_heading(first):
                return para
            break
        prev = prev.getprevious()
    return None
def _apply_nutrition_formula_paragraph_layout(
    doc: Document,
    by_key: dict[str, TestResultRow],
) -> None:
    """Keep protein/carb/calorie body formulas from splitting across pages."""
    if "protein" in by_key:
        nitrogen_para: Paragraph | None = None
        protein_para: Paragraph | None = None
        for para in doc.paragraphs:
            lower = (para.text or "").lower()
            if nitrogen_para is None and (
                "nitrogen content" in lower
                or "normality of naoh" in lower
                or "normality of hcl" in lower
            ):
                nitrogen_para = para
            if protein_para is None and lower.strip().startswith("total protein"):
                protein_para = para
        protein_chain = [p for p in (nitrogen_para, protein_para) if p is not None]
        if protein_chain:
            for para in protein_chain:
                _set_paragraph_keep_lines(para)
            _chain_keep_with_next(protein_chain)

    if "carbohydrate" in by_key:
        carb_formula: Paragraph | None = None
        for para in doc.paragraphs:
            if "moisture + ash + fat + protein" in (para.text or "").lower():
                carb_formula = para
                break
        if carb_formula is not None:
            heading = _carbohydrate_heading_before_formula(doc, carb_formula)
            carb_chain = [p for p in (heading, carb_formula) if p is not None]
            for para in carb_chain:
                _set_paragraph_keep_lines(para)
            if len(carb_chain) >= 2:
                _chain_keep_with_next(carb_chain)
            elif carb_chain:
                _set_paragraph_keep_lines(carb_chain[0])

    if "calories" in by_key:
        for para in doc.paragraphs:
            text = para.text or ""
            lower = text.lower()
            if "(protein + carbohydrate)" in lower or (
                "protein" in lower and "carbohydrate" in lower and "x 4" in lower
            ):
                _set_paragraph_keep_lines(para)
                break
def _remove_existing_disclaimer_blocks(doc: Document) -> None:
    """Remove template disclaimer paragraphs so only one disclaimer is appended."""
    disclaimer_started = False
    for para in list(doc.paragraphs):
        text = (para.text or "").strip()
        lower = text.lower()
        if lower.startswith("disclaimer"):
            disclaimer_started = True
            _delete_paragraph(para)
            continue
        if disclaimer_started:
            if re.match(r"^\d+\.\s", text) or not text:
                _delete_paragraph(para)
                continue
            disclaimer_started = False
    for section in doc.sections:
        footers = [section.footer]
        if section.different_first_page_header_footer:
            footers.append(section.first_page_footer)
        if section._sectPr.find(qn("w:evenAndOddHeaders")) is not None:
            footers.append(section.even_page_footer)
        for footer in footers:
            _remove_footer_disclaimer_content(footer)
def _remove_footer_disclaimer_content(footer) -> None:
    """Drop disclaimer paragraphs and tables from a footer variant."""
    root = footer._element
    for child in list(root):
        if not (child.tag.endswith("tbl") or child.tag.endswith("p")):
            continue
        blob = " ".join((node.text or "") for node in child.iter(qn("w:t"))).strip()
        lower = blob.lower()
        if child.tag.endswith("tbl") and "disclaimer" in lower:
            root.remove(child)
            continue
        if child.tag.endswith("p") and lower.startswith("disclaimer"):
            root.remove(child)
def _is_uploaded_formula_layout_table(table) -> bool:
    """True for an observation block copied from an admin-uploaded Word file."""
    tbl_pr = table._tbl.tblPr
    if tbl_pr is None:
        return False
    desc = tbl_pr.find(qn("w:tblDescription"))
    if desc is None:
        return False
    return (desc.get(qn("w:val")) or "") == "sls-formula-layout"
def _is_worksheet_table(table) -> bool:
    if not table.rows:
        return False
    if _is_summary_table(table):
        return False
    hdr_parts = " ".join(
        (cell.text or "") for cell in table.rows[0].cells[:4]
    ).lower()
    return (
        "description" in hdr_parts
        or "sr. no" in hdr_parts
        or "sr no" in hdr_parts
        or "sr.no" in hdr_parts
        or "parameter" in hdr_parts
    )
def _is_result_only_worksheet_table(table) -> bool:
    """Jaggery result-only blocks (e.g. Added Color) — 2-row, Result header, inline title."""
    if len(table.rows) != 2:
        return False
    if not _is_worksheet_table(table):
        return False
    hdr_cells = table.rows[0].cells
    if len(hdr_cells) < 2:
        return False
    hdr1 = (hdr_cells[1].text or "").strip().lower()
    if "result" in hdr1:
        return True
    label = (_cell_text(table.rows[1].cells[0]) or "").strip().lower().rstrip(":")
    known_labels = {v.lower() for v in RESULT_ONLY_ROW_LABELS.values()}
    known_titles = {
        p.lower().rstrip(":")
        for patterns in RESULT_ONLY_TITLE_PATTERNS.values()
        for p in patterns
    }
    return label in known_labels or label in known_titles
RESULT_ONLY_ROW_LABELS: dict[str, str] = {
    "added_color": "Added Color",
}
RESULT_ONLY_TITLE_PATTERNS: dict[str, list[str]] = {
    "added_color": ["ADDED COLOR"],
}
def _result_only_test_key_for_table(table, conducted: set[str]) -> str | None:
    if not _is_result_only_worksheet_table(table):
        return None
    label = (_cell_text(table.rows[1].cells[0]) or "").strip().upper().rstrip(":")
    for test_key in WORKSHEET_RESULT_CELLS:
        if test_key not in conducted:
            continue
        patterns = RESULT_ONLY_TITLE_PATTERNS.get(
            test_key, [test_key.replace("_", " ").upper()]
        )
        row_label = RESULT_ONLY_ROW_LABELS.get(
            test_key, test_key.replace("_", " ").title()
        ).upper()
        if label == row_label or any(p.rstrip(":") in label for p in patterns):
            return test_key
    return None
def _promote_inline_worksheet_section_titles(
    doc: Document,
    conducted: set[str],
) -> None:
    """Move inline section titles (e.g. ADDED COLOR:) to body paragraphs above the table."""
    for table in list(doc.tables):
        test_key = _result_only_test_key_for_table(table, conducted)
        if not test_key:
            continue
        row_label_cell = table.rows[1].cells[0]
        title_text = (_cell_text(row_label_cell) or "").strip()
        if not title_text:
            continue
        if not title_text.endswith(":"):
            title_text = f"{title_text}:"
        _insert_paragraph_before(doc, table._tbl, title_text)
        row_label = RESULT_ONLY_ROW_LABELS.get(
            test_key, test_key.replace("_", " ").title()
        )
        _set_cell(row_label_cell, row_label)
_WORKSHEET_SECTION_TITLES: dict[str, str] = {
    "total_ash": "Total ash:",
    "invert_sugar": "Sugar:",
    "reducing_sugar": "Sugar:",
    "sucrose": "Sugar:",
    "sulphated_ash": "Sulphated ash:",
    "sulphur_dioxide": "Sulphur dioxide:",
}
def _worksheet_section_title_for_keys(keys: list[str]) -> str | None:
    for key in keys:
        title = _WORKSHEET_SECTION_TITLES.get(key)
        if title:
            return title
    return None
def _ensure_missing_worksheet_section_titles(
    doc: Document,
    conducted: set[str],
) -> None:
    """Add a heading above conducted worksheets the template left untitled.

    Call before worksheet prune, while FOOD_PRUNE_BLOCKS indexes still match
    the template. Added Color is promoted separately from its result cell.
    """
    tables = list(doc.tables)
    for indices, keys, title_patterns in FOOD_PRUNE_BLOCKS:
        if not conducted.intersection(keys):
            continue
        if "added_color" in keys:
            continue
        title = _worksheet_section_title_for_keys(keys)
        if not title or not indices:
            continue
        idx = indices[-1]
        if idx >= len(tables):
            continue
        table = tables[idx]
        if _section_title_paragraph_before_table(doc, table, title_patterns):
            continue
        if _section_title_paragraph_for_table(doc, table) is not None:
            continue
        _insert_paragraph_before(doc, table._tbl, title)
def _is_repeat_protocol_header_table(table) -> bool:
    if len(table.rows) != 1:
        return False
    first = (table.rows[0].cells[0].text or "").strip()
    return first.startswith("Protocol No")
def _paragraph_before_table(doc: Document, table) -> Paragraph | None:
    prev = table._tbl.getprevious()
    while prev is not None:
        if prev.tag.endswith("p"):
            return Paragraph(prev, doc)
        if prev.tag.endswith("tbl"):
            break
        prev = prev.getprevious()
    return None
def _section_title_paragraph_before_table(
    doc: Document,
    table,
    title_patterns: list[str],
) -> Paragraph | None:
    """Walk back past blank spacer paragraphs to find the section title."""
    prev = table._tbl.getprevious()
    while prev is not None:
        if prev.tag.endswith("tbl"):
            break
        if prev.tag.endswith("p"):
            para = Paragraph(prev, doc)
            text = (para.text or "").strip()
            if text and _title_matches(text, title_patterns):
                return para
        prev = prev.getprevious()
    return None
def _delete_paragraph(paragraph: Paragraph) -> None:
    el = paragraph._element
    parent = el.getparent()
    if parent is not None:
        parent.remove(el)
def _title_matches(text: str, patterns: list[str]) -> bool:
    upper = text.upper()
    return any(p.upper() in upper for p in patterns)
def _suffix_unit(value: str, unit: str) -> str:
    """Append a unit suffix when the worked value does not already include it."""
    val = (value or "").strip()
    u = (unit or "").strip()
    if not val:
        return val
    if not u:
        return val
    if val.endswith(u) or val.endswith(f" {u}"):
        return val
    return f"{val} {u}"
def _formula_readings_text(
    worked_line: str,
    answer: str,
    unit: str,
    *,
    is_final_row: bool,
    is_dual_first_row: bool,
) -> str:
    """Build Readings column: worked calculation + answer with unit."""
    del is_dual_first_row  # wet-row result is already on worked_line after "="
    parts: list[str] = []
    if worked_line:
        parts.append(_format_worksheet_reading_line(worked_line))
    if is_final_row and answer:
        tail = (
            worked_line.rsplit("=", 1)[-1].strip()
            if worked_line and "=" in worked_line
            else ""
        )
        ans_val = answer.split()[0] if answer else ""
        if ans_val and tail.replace("%", "").strip() != ans_val:
            parts.append(_format_worksheet_reading_line(answer))
        elif not worked_line:
            parts.append(_format_worksheet_reading_line(answer))
    return "\n".join(parts)
def _fill_sugar_formula_row(
    row,
    by_key: dict[str, TestResultRow],
    ctx: dict[str, float],
) -> None:
    """Jaggery sugar table row: symbolic then calculations (merged or split cells)."""
    if not row.cells:
        return

    merged = (
        len(row.cells) >= 3
        and row.cells[0]._tc is row.cells[2]._tc
    )
    symbolic_parts: list[str] = []
    reading_parts: list[str] = []

    if "invert_sugar" in by_key:
        res = by_key["invert_sugar"]
        inputs = res.inputs or {}
        symbolic_parts.append(
            "Total Invert sugar(On dry basis)% =\n"
            "Concentration of sugar in g X 250 X 100\n"
            "Wt. of sample taken in g X B.R. of Fehling solution"
        )
        for line in worked_formula_lines(
            "invert_sugar", inputs, ctx, res.result_value or ""
        ):
            reading_parts.append(line)
        ans = _answer_text(res)
        if ans:
            reading_parts.append(ans)

    if "reducing_sugar" in by_key:
        res = by_key["reducing_sugar"]
        inputs = res.inputs or {}
        symbolic_parts.append(
            "Total reducing sugar % =\n"
            "Concentration of sugar in g X 250 X 10\n"
            "Wt. of sample taken in g X B.R. of Fehling solution"
        )
        for line in worked_formula_lines(
            "reducing_sugar", inputs, ctx, res.result_value or ""
        ):
            reading_parts.append(line)
        ans = _answer_text(res)
        if ans:
            reading_parts.append(ans)

    sucrose_res = by_key.get("sucrose")
    if sucrose_res or (
        "invert_sugar" in by_key and "reducing_sugar" in by_key
    ):
        inputs = (sucrose_res.inputs if sucrose_res else {}) or {}
        result_value = sucrose_res.result_value if sucrose_res else ""
        if not result_value and "invert_sugar" in ctx and "reducing_sugar" in ctx:
            derived = (ctx["invert_sugar"] - ctx["reducing_sugar"]) * 0.95
            result_value = _fmt_num(derived, 2)
        symbolic_parts.append(
            "Sucrose(On dry basis)% =\nInvert sugar - Reducing sugar X 0.95"
        )
        for line in worked_formula_lines("sucrose", inputs, ctx, result_value):
            reading_parts.append(line)
        if sucrose_res:
            ans = _answer_text(sucrose_res)
            if ans:
                reading_parts.append(ans)
        elif result_value:
            reading_parts.append(f"{result_value} %")

    if merged:
        merged_text = "\n\n".join(symbolic_parts)
        if reading_parts:
            merged_text += "\n\n" + "\n\n".join(reading_parts)
        _set_cell(row.cells[0], merged_text)
        return

    if len(row.cells) < 3:
        _fill_sugar_formula_cell(row.cells[0], by_key, ctx)
        return

    if symbolic_parts:
        _set_cell(row.cells[0], "\n\n".join(symbolic_parts))
    if reading_parts:
        _set_cell(row.cells[2], "\n\n".join(reading_parts))
def _fill_sugar_formula_cell(cell, by_key: dict[str, TestResultRow], ctx: dict[str, float]) -> None:
    """
    Fill Invert / Reducing / Sucrose into the separate paragraph slots of
    table-12 formula row (matches Jaggery Protocol LLP.docx layout).

    Template cell paragraphs (approx):
      P0–P1  Invert symbolic formula (×100)
      P2     Invert worked line / answer
      P7–P8  Reducing symbolic formula (×10)
      P9     Reducing worked line / answer
      P14    Sucrose symbolic formula (×0.95)
      P15    Sucrose worked line / answer
      P19    Concentration-of-sugar note (leave as-is)
    """
    paras = cell.paragraphs
    if len(paras) < 15:
        # Fallback: single-block fill if template shape differs
        blocks: list[str] = []
        for k, label in (
            ("invert_sugar", "Invert"),
            ("reducing_sugar", "Reducing"),
            ("sucrose", "Sucrose"),
        ):
            if k not in by_key and k != "sucrose":
                continue
            if k == "sucrose" and k not in by_key and not (
                "invert_sugar" in by_key and "reducing_sugar" in by_key
            ):
                continue
            test = TEST_CATALOG.get(k)
            res = by_key.get(k)
            if not test:
                continue
            inputs = (res.inputs if res else {}) or {}
            result_value = res.result_value if res else ""
            blocks.append(f"{label}: {test.formula_display}")
            for worked in worked_formula_lines(k, inputs, ctx, result_value or ""):
                blocks.append(worked)
            if res and (res.result_value or "").strip():
                blocks.append(f"{label} answer: {_answer_text(res)}")
        if blocks:
            _set_cell(cell, "\n".join(blocks))
        return

    # Invert
    if "invert_sugar" in by_key:
        res = by_key["invert_sugar"]
        inputs = res.inputs or {}
        _set_paragraph_text(
            paras[0],
            "Total Invert sugar(On dry basis)% =\t"
            "Concentration of sugar in g X 250 X 100",
        )
        _set_paragraph_text(
            paras[1],
            "Wt. of sample taken in g X B.R. of Fehling solution",
        )
        worked = worked_formula_lines(
            "invert_sugar", inputs, ctx, res.result_value or ""
        )
        ans = _answer_text(res)
        line = "\n".join(worked) if worked else ""
        if ans:
            line = f"{line}\nInvert answer: {ans}".strip()
        if len(paras) > 2:
            _set_paragraph_text(paras[2], line)

    # Reducing
    if "reducing_sugar" in by_key:
        res = by_key["reducing_sugar"]
        inputs = res.inputs or {}
        _set_paragraph_text(
            paras[7],
            "Total reducing sugar % =\t"
            "Concentration of sugar in g X 250 X 10",
        )
        if len(paras) > 8:
            _set_paragraph_text(
                paras[8],
                "Wt. of sample taken in g X B.R. of Fehling solution",
            )
        worked = worked_formula_lines(
            "reducing_sugar", inputs, ctx, res.result_value or ""
        )
        ans = _answer_text(res)
        line = "\n".join(worked) if worked else ""
        if ans:
            line = f"{line}\nReducing answer: {ans}".strip()
        if len(paras) > 9:
            _set_paragraph_text(paras[9], line)

    # Sucrose — fill when sucrose saved, or both parent sugars present
    sucrose_res = by_key.get("sucrose")
    if sucrose_res or (
        "invert_sugar" in by_key and "reducing_sugar" in by_key
    ):
        inputs = (sucrose_res.inputs if sucrose_res else {}) or {}
        result_value = sucrose_res.result_value if sucrose_res else ""
        if not result_value and "invert_sugar" in ctx and "reducing_sugar" in ctx:
            # Derive display if only parents were saved
            derived = (ctx["invert_sugar"] - ctx["reducing_sugar"]) * 0.95
            result_value = _fmt_num(derived, 2)
        _set_paragraph_text(
            paras[14],
            "Sucrose(On dry basis)% =\t"
            "Invert sugar - Reducing sugar X 0.95",
        )
        worked = worked_formula_lines("sucrose", inputs, ctx, result_value)
        ans = ""
        if sucrose_res:
            ans = _answer_text(sucrose_res)
        elif result_value:
            ans = f"{result_value} %"
        line = "\n".join(worked) if worked else ""
        if ans:
            line = f"{line}\nSucrose answer: {ans}".strip()
        if len(paras) > 15:
            _set_paragraph_text(paras[15], line)
def _formula_lines(formula_display: str) -> list[str]:
    """Split dual formulas on ';' into one line per worksheet row."""
    parts = [p.strip() for p in (formula_display or "").split(";")]
    return [_format_worksheet_formula_description(p) for p in parts if p]
