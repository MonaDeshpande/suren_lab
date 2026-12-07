"""DOCX inspection helpers for protocol flow unit tests."""

from __future__ import annotations

import re

from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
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

def _footer_part_text(footer) -> str:
    text = ""
    for table in footer.tables:
        for row in table.rows:
            for cell in row.cells:
                text += "\n" + _cell_text(cell)
    for para in footer.paragraphs:
        text += "\n" + (para.text or "")
    return text

def _footer_text(doc: Document) -> str:
    text = ""
    for section in doc.sections:
        text += _footer_part_text(section.footer)
        if section.different_first_page_header_footer:
            text += _footer_part_text(section.first_page_footer)
    return text

def _header_text(doc: Document) -> str:
    text = ""
    for section in doc.sections:
        for table in section.header.tables:
            for row in table.rows:
                for cell in row.cells:
                    text += "\n" + _cell_text(cell)
        for para in section.header.paragraphs:
            text += "\n" + (para.text or "")
    return text

def _header_has_logo(doc: Document) -> bool:
    """True when the cloned protocol letterhead is present (logo image or reference table)."""
    for section in doc.sections:
        if section.header._element.findall(".//" + qn("w:drawing")):
            return True
    return "SURENDRA" in _header_text(doc).upper()

def _last_worksheet_table_index(doc: Document) -> int | None:
    last_idx = None
    siblings = list(doc.element.body)
    for idx, child in enumerate(siblings):
        if not child.tag.endswith("tbl"):
            continue
        from docx.table import Table

        table = Table(child, doc)
        hdr = " ".join((c.text or "").strip() for c in table.rows[0].cells).lower()
        is_worksheet = (
            "description" in hdr
            or "sr. no" in hdr
            or "sr no" in hdr
            or "parameter" in hdr
        )
        is_appearance = len(table.rows) == 1 and len(table.rows[0].cells) == 1
        if is_worksheet or (
            is_appearance and "appearance" in (table.rows[0].cells[0].text or "").lower()
        ):
            last_idx = idx
    return last_idx

def _empty_paragraphs_after_element(doc: Document, element) -> int:
    count = 0
    next_el = element.getnext()
    while next_el is not None and next_el.tag.endswith("p"):
        para = Paragraph(next_el, doc)
        if (para.text or "").strip():
            break
        count += 1
        next_el = next_el.getnext()
    return count

def _technical_manager_paragraph(doc: Document) -> Paragraph | None:
    for paragraph in doc.paragraphs:
        if "Technical Manager" in (paragraph.text or ""):
            return paragraph
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    if "Technical Manager" in (paragraph.text or ""):
                        return paragraph
    return None

def _is_protocol_end_signature_table(table) -> bool:
    if not table.rows or len(table.rows[0].cells) < 2:
        return False
    left = (_cell_text(table.rows[0].cells[0]) or "").strip().lower()
    right = (_cell_text(table.rows[0].cells[1]) or "").strip().lower()
    return (
        left.startswith("analysed by") or left.startswith("analyzed by")
    ) and right.startswith("checked by")

def _protocol_end_signature_table(doc: Document):
    for table in doc.tables:
        if _is_protocol_end_signature_table(table):
            return table
    return None

def _paragraph_spacing_attrs(paragraph: Paragraph) -> dict[str, str]:
    p_pr = paragraph._element.find(qn("w:pPr"))
    if p_pr is None:
        return {}
    spacing = p_pr.find(qn("w:spacing"))
    if spacing is None:
        return {}
    return {
        key: spacing.get(qn(f"w:{key}")) or ""
        for key in ("before", "after", "line", "lineRule")
    }

def _disclaimer_body_paragraphs(doc: Document) -> list[Paragraph]:
    found = False
    paragraphs: list[Paragraph] = []
    for paragraph in doc.paragraphs:
        text = (paragraph.text or "").strip()
        if text.lower().startswith("disclaimer"):
            found = True
        if found and text:
            paragraphs.append(paragraph)
    return paragraphs

def _is_protocol_disclaimer_paragraph(text: str) -> bool:
    t = (text or "").strip()
    if not t:
        return True
    lower = t.lower()
    if lower.startswith("disclaimer"):
        return True
    if re.match(r"^\d+\.\s", t):
        return True
    return False

def _trailing_body_is_signature_block(doc: Document) -> bool:
    siblings = [c for c in doc.element.body if not c.tag.endswith("sectPr")]
    for child in reversed(siblings):
        if child.tag.endswith("tbl"):
            return _is_protocol_end_signature_table(Table(child, doc))
        if not child.tag.endswith("p"):
            continue
        text = (Paragraph(child, doc).text or "").strip()
        if not text or _is_protocol_disclaimer_paragraph(text):
            continue
        lower = text.lower()
        return (
            "technical manager" in lower
            or "dated signature" in lower
            or "analysed by" in lower
            or "analyzed by" in lower
        )
    return False

def _full_document_text(doc: Document) -> str:
    text = "\n".join(p.text for p in doc.paragraphs)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                text += "\n" + _cell_text(cell)
    text += _footer_text(doc)
    return text

def _document_has_page_break(doc: Document) -> bool:
    for child in doc.element.body:
        if not child.tag.endswith("p"):
            continue
        for br in child.findall(".//" + qn("w:br")):
            if br.get(qn("w:type")) == "page":
                return True
    return False

def _observation_heading_index(doc: Document) -> int | None:
    for idx, paragraph in enumerate(doc.paragraphs):
        if "observation table" in (paragraph.text or "").lower():
            return idx
    return None

def _page_break_before_observation(doc: Document) -> bool:
    obs_idx = _observation_heading_index(doc)
    if obs_idx is None or obs_idx == 0:
        return False
    prev = doc.paragraphs[obs_idx - 1]._element
    for br in prev.findall(".//" + qn("w:br")):
        if br.get(qn("w:type")) == "page":
            return True
    return False

def _body_index_after_summary(doc: Document) -> int | None:
    summary_idx = _summary_table_index(doc)
    if summary_idx is None:
        return None
    summary_tbl = doc.tables[summary_idx]._tbl
    siblings = list(doc.element.body)
    try:
        return siblings.index(summary_tbl) + 1
    except ValueError:
        return None

def _first_worksheet_body_index(doc: Document) -> int | None:
    start = _body_index_after_summary(doc)
    if start is None:
        return None
    siblings = list(doc.element.body)
    for idx in range(start, len(siblings)):
        child = siblings[idx]
        if not child.tag.endswith(("p", "tbl")):
            continue
        if child.tag.endswith("p"):
            text = next(
                (p.text or "").strip() for p in doc.paragraphs if p._element is child
            )
            if not text or text == "Result Table:":
                continue
            if OBSERVATION_TABLE_HEADING.lower() in text.lower():
                continue
            if text.endswith(":"):
                return idx
        elif child.tag.endswith("tbl"):
            table = next(t for t in doc.tables if t._tbl is child)
            hdr = (table.rows[0].cells[0].text or "").lower()
            if "description" in hdr or "appearance" in hdr:
                return idx
    return None

def _table_grid_col_inches(table) -> list[float]:
    return [tw / 1440 for tw in _table_grid_col_twips(table)]

def _water_reference_document() -> Document:
    return Document(str(WATER_TEMPLATE_PATH))


def _assert_table_grid_matches_water_reference(doc: Document, table_idx: int) -> None:
    ref = _water_reference_document()
    assert table_idx < len(doc.tables)
    assert table_idx < len(ref.tables)
    assert _table_grid_col_twips(doc.tables[table_idx]) == _table_grid_col_twips(
        ref.tables[table_idx]
    )


def _assert_all_water_body_table_grids_match_reference(doc: Document) -> None:
    ref = _water_reference_document()
    assert len(doc.tables) == len(ref.tables)
    for idx in range(len(ref.tables)):
        _assert_table_grid_matches_water_reference(doc, idx)


def _table_grid_col_twips(table) -> list[int]:
    from docx.oxml.ns import qn

    grid = table._tbl.find(qn("w:tblGrid"))
    if grid is None:
        return []
    return [int(col.get(qn("w:w"))) for col in grid.findall(qn("w:gridCol"))]

def _usable_page_width_inches(section) -> float:
    return section.page_width.inches - section.left_margin.inches - section.right_margin.inches

def _table_tbl_ind(table) -> tuple[str, str] | None:
    tbl_pr = table._tbl.tblPr
    if tbl_pr is None:
        return None
    ind = tbl_pr.find(qn("w:tblInd"))
    if ind is None:
        return None
    return (ind.get(qn("w:w")), ind.get(qn("w:type")))

def _table_grid_sum_twips(table) -> int:
    return sum(_table_grid_col_twips(table))

def _table_tbl_w(table) -> tuple[str | None, str | None]:
    tbl_pr = table._tbl.tblPr
    if tbl_pr is None:
        return (None, None)
    tbl_w = tbl_pr.find(qn("w:tblW"))
    if tbl_w is None:
        return (None, None)
    return (tbl_w.get(qn("w:w")), tbl_w.get(qn("w:type")))

def _table_outer_right_edge_twips(table) -> int:
    ind = _table_tbl_ind(table)
    ind_twips = int(ind[0]) if ind is not None else 0
    return ind_twips + _table_grid_sum_twips(table)

def _canonical_worksheet_outer_frame() -> tuple[int, tuple[str, str]]:
    ref = Document(str(NUTRITION_TEMPLATE_PATH))
    worksheet_ref = ref.tables[3]
    target_width = _table_grid_sum_twips(worksheet_ref)
    target_ind = _table_tbl_ind(worksheet_ref) or ("-162", "dxa")
    return target_width, target_ind

def _empty_paragraphs_between_summary_and_observation(doc: Document) -> int:
    summary_idx = _summary_table_index(doc)
    if summary_idx is None:
        return 0
    summary_tbl = doc.tables[summary_idx]._tbl
    count = 0
    next_el = summary_tbl.getnext()
    while next_el is not None:
        if next_el.tag.endswith("p"):
            para = Paragraph(next_el, doc)
            text = (para.text or "").strip()
            if "observation table" in text.lower():
                break
            if not text:
                count += 1
        elif next_el.tag.endswith("tbl"):
            break
        next_el = next_el.getnext()
    return count

def _row_has_cant_split(row) -> bool:
    tr_pr = row._tr.trPr
    if tr_pr is None:
        return False
    return tr_pr.find(qn("w:cantSplit")) is not None

def _paragraph_has_keep_next(paragraph: Paragraph) -> bool:
    p_pr = paragraph._element.pPr
    if p_pr is None:
        return False
    return p_pr.find(qn("w:keepNext")) is not None

def _paragraph_has_keep_lines(paragraph: Paragraph) -> bool:
    p_pr = paragraph._element.pPr
    if p_pr is None:
        return False
    return p_pr.find(qn("w:keepLines")) is not None

def _paragraph_has_page_break_before(paragraph: Paragraph) -> bool:
    p_pr = paragraph._element.pPr
    if p_pr is None:
        return False
    return p_pr.find(qn("w:pageBreakBefore")) is not None


def _paragraph_element_is_page_break_only(paragraph_el) -> bool:
    """True when a body paragraph has no visible text and contains a page break."""
    if paragraph_el is None or not paragraph_el.tag.endswith("p"):
        return False
    texts = paragraph_el.findall(".//" + qn("w:t"))
    if any((t.text or "").strip() for t in texts):
        return False
    return any(
        br.get(qn("w:type")) == "page"
        for br in paragraph_el.findall(".//" + qn("w:br"))
    )


def _consecutive_page_break_only_pairs(doc: Document) -> int:
    """Count adjacent page-break-only paragraphs (each pair can add a blank PDF page)."""
    children = list(doc.element.body)
    count = 0
    for i in range(len(children) - 1):
        if _paragraph_element_is_page_break_only(
            children[i]
        ) and _paragraph_element_is_page_break_only(children[i + 1]):
            count += 1
    return count


def _water_chemical_worksheet_tables(doc: Document) -> list:
    from services.protocol_docx import _is_summary_table, _is_worksheet_table

    tables = []
    for table in doc.tables:
        if _is_summary_table(table):
            continue
        if table is doc.tables[0]:
            continue
        if _is_worksheet_table(table) and len(table.columns) == 3:
            tables.append(table)
    return tables

def _appearance_table(doc: Document):
    for table in doc.tables:
        if len(table.rows) == 1 and len(table.rows[0].cells) == 1:
            if "appearance" in _cell_text(table.rows[0].cells[0]).lower():
                return table
    return None

def _cell_run_font(cell) -> tuple[str | None, str | None, bool]:
    """Return (font_name, sz_half_points, bold) from the first run in a cell."""
    for paragraph in cell.paragraphs:
        for run in paragraph.runs:
            r_pr = run._element.rPr
            if r_pr is None:
                continue
            fonts = r_pr.find(qn("w:rFonts"))
            name = fonts.get(qn("w:ascii")) if fonts is not None else None
            sz_el = r_pr.find(qn("w:sz"))
            size = sz_el.get(qn("w:val")) if sz_el is not None else None
            bold = r_pr.find(qn("w:b")) is not None
            return name, size, bold
    return None, None, False

def _paragraph_run_font(paragraph: Paragraph) -> tuple[str | None, str | None, bool]:
    for run in paragraph.runs:
        r_pr = run._element.rPr
        if r_pr is None:
            continue
        fonts = r_pr.find(qn("w:rFonts"))
        name = fonts.get(qn("w:ascii")) if fonts is not None else None
        sz_el = r_pr.find(qn("w:sz"))
        size = sz_el.get(qn("w:val")) if sz_el is not None else None
        bold = r_pr.find(qn("w:b")) is not None
        return name, size, bold
    return None, None, False

def _cell_has_no_wrap(cell) -> bool:
    tc_pr = cell._tc.tcPr
    if tc_pr is None:
        return False
    return tc_pr.find(qn("w:noWrap")) is not None

def _has_blank_line_before_result_table(doc: Document) -> bool:
    if not doc.tables:
        return False
    next_el = doc.tables[0]._tbl.getnext()
    if next_el is None or not next_el.tag.endswith("p"):
        return False
    para = Paragraph(next_el, doc)
    if not (para.text or "").strip():
        following = next_el.getnext()
        if following is not None and following.tag.endswith("p"):
            return (Paragraph(following, doc).text or "").strip() == "Result Table:"
    if (para.text or "").strip() == "Result Table:":
        return False
    return False

def _assert_table_grid_fits_reference(table, ref_table, *, tolerance: int = 40) -> None:
    """Grid matches reference or proportional scale when reference exceeds printable width."""
    from services.protocol_docx.ooxml import TARGET_PRINTABLE_WIDTH_TWIPS

    got = _table_grid_col_twips(table)
    ref = _table_grid_col_twips(ref_table)
    assert len(got) == len(ref)
    ref_total = sum(ref)
    got_total = sum(got)
    assert got_total <= TARGET_PRINTABLE_WIDTH_TWIPS + tolerance
    if ref_total > TARGET_PRINTABLE_WIDTH_TWIPS:
        scale = TARGET_PRINTABLE_WIDTH_TWIPS / ref_total
        for actual, expected in zip(got, ref):
            target = max(1, round(expected * scale))
            assert abs(actual - target) <= tolerance
        drift = TARGET_PRINTABLE_WIDTH_TWIPS - sum(got)
        assert abs(drift) <= tolerance
    else:
        assert got == ref


def _water_section_header_identity(section) -> tuple[str, str, str]:
    """Protocol no, issued-to, issued-by from section header or legacy body row."""
    doc = section.part.document
    for table in reversed(section.header.tables):
        if not table.rows or len(table.columns) < 6:
            continue
        row = table.rows[0]
        blob = " ".join(_cell_text(c).lower() for c in row.cells)
        if "protocol" in blob and "issued" in blob:
            return (
                _cell_text(row.cells[1]) if len(row.cells) > 1 else "",
                _cell_text(row.cells[3]) if len(row.cells) > 3 else "",
                _cell_text(row.cells[5]) if len(row.cells) > 5 else "",
            )
    row = doc.tables[0].rows[0]
    proto = _cell_text(row.cells[1]) if len(row.cells) > 1 else ""
    issued_to = _cell_text(row.cells[3]) if len(row.cells) > 3 else ""
    issued_by = _cell_text(row.cells[5]) if len(row.cells) > 5 else ""
    return proto, issued_to, issued_by
