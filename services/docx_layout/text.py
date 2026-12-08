"""
services/docx_layout.py
-----------------------
Shared helpers for filling Word templates while preserving reference layout
(fonts, paragraph alignment, row heights, section margins).
"""
from __future__ import annotations
import io
from copy import deepcopy
from pathlib import Path
from typing import TypedDict
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.oxml.table import CT_Row
from docx.table import Table, _Row
from docx.text.paragraph import Paragraph
from docx.shared import Inches, Pt
from services.samples import format_report_footer_metadata, report_page_label
REPORT_QSF_LABEL = "QSF No -7.8.2"
AUTHORIZED_SIGNATORY_MARKER = "{{AUTHORIZED_SIGNATORY}}"
CHECKED_BY_MARKER = "{{CHECKED_BY}}"
LAB_SHORT_NAME = "SLS"
_SUBSCRIPT_CHARS = "₀₁₂₃₄₅₆₇₈₉"
_SUPERSCRIPT_CHARS = "⁰¹²³⁴⁵⁶⁷⁸⁹"
_EXTRA_SUPERSCRIPT = {"²": "2", "³": "3"}
_SUBSCRIPT_MAP = str.maketrans(_SUBSCRIPT_CHARS, "0123456789")
_SUPERSCRIPT_MAP = str.maketrans(_SUPERSCRIPT_CHARS, "0123456789")
_SCRIPT_CHAR_SET = frozenset(_SUBSCRIPT_CHARS + _SUPERSCRIPT_CHARS + "²³")
def load_template(path: Path) -> Document:
    """Open a reference .docx template (bytes copy — safe to mutate)."""
    if not path.exists():
        raise FileNotFoundError(f"Template missing: {path}")
    return Document(io.BytesIO(path.read_bytes()))
def set_paragraph_text(paragraph, text: str) -> None:
    """Replace paragraph text, preserving first-run font properties."""
    text = text or ""
    if not paragraph.runs:
        paragraph.text = text
        return
    paragraph.runs[0].text = text
    for run in paragraph.runs[1:]:
        run.text = ""
def set_cell_text(cell, text: str) -> None:
    """Replace cell text in-place, preserving template paragraph formatting."""
    text = text or ""
    if not cell.paragraphs:
        cell.text = text
        return
    set_paragraph_text(cell.paragraphs[0], text)
    for para in cell.paragraphs[1:]:
        set_paragraph_text(para, "")
def find_paragraph(doc: Document, contains: str) -> int | None:
    """Return paragraph index whose text contains *contains*, else None."""
    needle = (contains or "").strip().lower()
    for i, para in enumerate(doc.paragraphs):
        if needle in (para.text or "").lower():
            return i
    return None
def set_date_report_no_line(
    paragraph: Paragraph,
    date_str: str,
    report_no_str: str,
    *,
    right_tab_twips: int | None = None,
) -> None:
    """One line: Date left, Report No right-aligned via tab stop."""
    if right_tab_twips is None:
        right_tab_twips = int(Inches(6.5).twips)
    date_part = (date_str or "").strip() or "--/--/----"
    report_part = (report_no_str or "").strip() or "---/26/---/--/--"
    p_el = paragraph._element
    p_pr = p_el.find(qn("w:pPr"))
    if p_pr is None:
        p_pr = OxmlElement("w:pPr")
        p_el.insert(0, p_pr)
    for old_tabs in p_pr.findall(qn("w:tabs")):
        p_pr.remove(old_tabs)
    tabs = OxmlElement("w:tabs")
    tab = OxmlElement("w:tab")
    tab.set(qn("w:val"), "right")
    tab.set(qn("w:leader"), "none")
    tab.set(qn("w:pos"), str(right_tab_twips))
    tabs.append(tab)
    p_pr.append(tabs)
    for run_el in list(p_el.findall(qn("w:r"))):
        p_el.remove(run_el)
    run = OxmlElement("w:r")
    text_el = OxmlElement("w:t")
    text_el.set(qn("xml:space"), "preserve")
    text_el.text = f"Date: {date_part}\tReport No: {report_part}"
    run.append(text_el)
    p_el.append(run)


def set_paragraph_by_marker(doc: Document, marker: str, new_text: str) -> bool:
    """Replace entire paragraph text when it contains *marker*."""
    idx = find_paragraph(doc, marker)
    if idx is None:
        return False
    set_paragraph_text(doc.paragraphs[idx], new_text)
    return True
def _existing_header_footer_parts(section):
    """Header and footer parts already stored on the section.

    Reading ``section.header`` creates an empty header when the template has
    none. That steals body space and can add a blank page on PDF export.
    """
    sect = section._sectPr
    parts = []
    if sect.find(qn("w:headerReference")) is not None:
        parts.append(section.header)
        if sect.find(qn("w:titlePg")) is not None:
            parts.append(section.first_page_header)
        if sect.find(qn("w:evenAndOddHeaders")) is not None:
            parts.append(section.even_page_header)
    if sect.find(qn("w:footerReference")) is not None:
        parts.append(section.footer)
        if sect.find(qn("w:titlePg")) is not None:
            parts.append(section.first_page_footer)
        if sect.find(qn("w:evenAndOddHeaders")) is not None:
            parts.append(section.even_page_footer)
    return parts


def _iter_part_paragraphs(part):
    for para in part.paragraphs:
        yield para
    for table in part.tables:
        for row in table.rows:
            for cell in row.cells:
                for para in cell.paragraphs:
                    yield para


def _iter_all_paragraphs(doc: Document):
    """Yield every paragraph in body, tables, headers, and footers."""
    for para in doc.paragraphs:
        yield para
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for para in cell.paragraphs:
                    yield para
    for section in doc.sections:
        for part in _existing_header_footer_parts(section):
            yield from _iter_part_paragraphs(part)
def set_report_qsf_label(doc: Document, label: str = REPORT_QSF_LABEL) -> None:
    """Normalize QSF/QSP header text on customer final reports."""
    for para in _iter_all_paragraphs(doc):
        text = (para.text or "").strip()
        upper = text.upper()
        if "7.8" in text and ("QSF" in upper or "QSP" in upper):
            set_paragraph_text(para, label)
def _split_script_segments(text: str) -> list[tuple[str, str | None]]:
    """Split text into (segment, script) where script is sub/super/None."""
    segments: list[tuple[str, str | None]] = []
    for ch in text:
        if ch in _SUBSCRIPT_CHARS:
            digit = ch.translate(_SUBSCRIPT_MAP)
            if segments and segments[-1][1] == "sub":
                prev, _ = segments[-1]
                segments[-1] = (prev + digit, "sub")
            else:
                segments.append((digit, "sub"))
        elif ch in _SUPERSCRIPT_CHARS:
            digit = ch.translate(_SUPERSCRIPT_MAP)
            if segments and segments[-1][1] == "super":
                prev, _ = segments[-1]
                segments[-1] = (prev + digit, "super")
            else:
                segments.append((digit, "super"))
        elif ch in _EXTRA_SUPERSCRIPT:
            digit = _EXTRA_SUPERSCRIPT[ch]
            if segments and segments[-1][1] == "super":
                prev, _ = segments[-1]
                segments[-1] = (prev + digit, "super")
            else:
                segments.append((digit, "super"))
        else:
            if segments and segments[-1][1] is None:
                prev, _ = segments[-1]
                segments[-1] = (prev + ch, None)
            else:
                segments.append((ch, None))
    return segments
def _rewrite_paragraph_scripts(paragraph) -> None:
    text = paragraph.text or ""
    if not any(ch in _SCRIPT_CHAR_SET for ch in text):
        return

    base = paragraph.runs[0] if paragraph.runs else None
    font_name = base.font.name if base is not None else None
    font_size = base.font.size if base is not None else None
    bold = base.bold if base is not None else None
    italic = base.italic if base is not None else None

    p_element = paragraph._p
    for run_el in list(p_element.findall(qn("w:r"))):
        p_element.remove(run_el)

    for segment_text, script in _split_script_segments(text):
        if not segment_text:
            continue
        run = paragraph.add_run(segment_text)
        if font_name:
            run.font.name = font_name
        if font_size is not None:
            run.font.size = font_size
        if bold is not None:
            run.bold = bold
        if italic is not None:
            run.italic = italic
        if script == "sub":
            run.font.subscript = True
        elif script == "super":
            run.font.superscript = True
def rewrite_unicode_scripts_in_document(doc: Document) -> None:
    """Replace Unicode sub/superscript glyphs with Word vertAlign runs for PDF export."""
    for para in _iter_all_paragraphs(doc):
        _rewrite_paragraph_scripts(para)
def rewrite_unicode_scripts_in_docx_bytes(docx_bytes: bytes) -> bytes:
    """Rewrite Unicode scripts in a .docx blob before PDF conversion."""
    if not docx_bytes or docx_bytes[:2] != b"PK":
        return docx_bytes
    try:
        doc = Document(io.BytesIO(docx_bytes))
    except Exception:
        return docx_bytes
    rewrite_unicode_scripts_in_document(doc)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()
def finalize_docx_document(doc: Document, *, set_qsf: bool = False) -> None:
    """Apply pre-save fixes shared by report/protocol fillers."""
    rewrite_unicode_scripts_in_document(doc)
    if set_qsf:
        set_report_qsf_label(doc)
