"""
services/formula_layout_fill.py
--------------------------------
Insert an admin-uploaded Word observation block into a protocol.

The block keeps the column widths from the uploaded file. Placeholders such as
{{W}} and {{RESULT}} are replaced with the readings and the calculated result.
The block is put where that test's observation section was, which is after the
previous test. Tests with no uploaded file keep the template section.
"""

from __future__ import annotations

import io
import logging
import re
from copy import deepcopy
from typing import Any, Optional

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

from services.formula_eval import _fmt_num
from services.input_store import inputs_for_calculation

logger = logging.getLogger(__name__)

LAYOUT_TABLE_MARK = "sls-formula-layout"
_PLACEHOLDER_RE = re.compile(r"\{\{\s*([A-Za-z0-9_]+)\s*\}\}")
_LETTERHEAD_MARKERS = (
    "SURENDRA LABORATORIES",
    "PROTOCOL DOCUMENT NO",
    "TEST PROTOCOLS",
)


def _proto():
    import services.protocol_docx as proto

    return proto


def _display_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, float):
        return _fmt_num(value, 4)
    text = str(value).strip()
    if not text:
        return ""
    try:
        number = float(text)
    except ValueError:
        return text
    if "." in text:
        return _fmt_num(number, 4)
    return text


def _num(inputs: dict[str, Any], key: str) -> Optional[float]:
    raw = inputs.get(key)
    if raw is None or str(raw).strip() == "":
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def placeholder_values(
    test_key: str,
    row,
    ctx: Optional[dict[str, float]] = None,
) -> dict[str, str]:
    """Uppercase placeholder names for one saved result."""
    inputs = inputs_for_calculation(getattr(row, "inputs", None) or {})
    values: dict[str, str] = {}
    for key, raw in inputs.items():
        if key == "recalc":
            continue
        shown = _display_value(raw)
        values[str(key).upper()] = shown
    result = (getattr(row, "result_value", None) or "").strip()
    values["RESULT"] = result
    values["RESULT_VALUE"] = result
    values["UNIT"] = (getattr(row, "unit", None) or "").strip()
    values["TEST_NAME"] = (getattr(row, "test_name", None) or "").strip()
    values["METHOD"] = (getattr(row, "method", None) or "").strip()
    if test_key == "protein":
        _add_protein_nitrogen(inputs, values)
    worked = _worked_lines(test_key, inputs, ctx or {}, result, getattr(row, "formula_id", None))
    if worked:
        values["WORKED"] = "\n".join(worked)
    return values


def _add_protein_nitrogen(inputs: dict[str, Any], values: dict[str, str]) -> None:
    try:
        from services.protocols.test_catalog import (
            protein_burette_difference,
            protein_method_from,
            protein_normality_key,
            protein_titrant_from,
        )
    except Exception:  # noqa: BLE001
        return
    titrant = protein_titrant_from(inputs)
    method = protein_method_from(inputs)
    weight = _num(inputs, "w")
    normality = _num(inputs, protein_normality_key(titrant))
    blank = _num(inputs, "br_blank")
    sample = _num(inputs, "br_sample")
    if None in (weight, normality, blank, sample) or weight == 0:
        return
    burette = protein_burette_difference(blank, sample, method)
    nitrogen = 0.014 * normality * burette * 100.0 / weight
    values["NITROGEN"] = _fmt_num(nitrogen, 2)


def _worked_lines(
    test_key: str,
    inputs: dict[str, Any],
    ctx: dict[str, float],
    result: str,
    formula_id: Optional[int],
) -> list[str]:
    try:
        lines = _proto().worked_formula_lines(
            test_key,
            inputs,
            ctx,
            result,
            formula_id=formula_id,
        )
    except Exception:  # noqa: BLE001
        logger.exception("Worked formula line skipped for %s", test_key)
        return []
    return [line for line in lines if line]


def _replace_paragraph_placeholders(paragraph_el, values: dict[str, str]) -> None:
    texts = [node for node in paragraph_el.iter(qn("w:t"))]
    if not texts:
        return
    full = "".join(node.text or "" for node in texts)
    if "{{" not in full:
        return

    def _sub(match: re.Match) -> str:
        key = match.group(1).upper()
        if key in values:
            return values[key]
        return match.group(0)

    updated = _PLACEHOLDER_RE.sub(_sub, full)
    if updated == full:
        return
    texts[0].text = updated
    if updated[:1].isspace() or updated[-1:].isspace():
        texts[0].set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    for node in texts[1:]:
        node.text = ""


def _element_text(element) -> str:
    return "".join(node.text or "" for node in element.iter(qn("w:t"))).strip()


def _is_letterhead_text(text: str) -> bool:
    upper = (text or "").upper()
    return any(marker in upper for marker in _LETTERHEAD_MARKERS)


def _mark_layout_table(tbl_el) -> None:
    tbl_pr = tbl_el.find(qn("w:tblPr"))
    if tbl_pr is None:
        tbl_pr = OxmlElement("w:tblPr")
        tbl_el.insert(0, tbl_pr)
    desc = tbl_pr.find(qn("w:tblDescription"))
    if desc is None:
        desc = OxmlElement("w:tblDescription")
        tbl_pr.append(desc)
    desc.set(qn("w:val"), LAYOUT_TABLE_MARK)
    layout = tbl_pr.find(qn("w:tblLayout"))
    if layout is None:
        layout = OxmlElement("w:tblLayout")
        tbl_pr.append(layout)
    layout.set(qn("w:type"), "fixed")
    for tr in tbl_el.findall(qn("w:tr")):
        tr_pr = tr.find(qn("w:trPr"))
        if tr_pr is None:
            tr_pr = OxmlElement("w:trPr")
            tr.insert(0, tr_pr)
        if tr_pr.find(qn("w:cantSplit")) is None:
            tr_pr.append(OxmlElement("w:cantSplit"))


def _strip_paragraph_section(paragraph_el) -> None:
    p_pr = paragraph_el.find(qn("w:pPr"))
    if p_pr is None:
        return
    sect = p_pr.find(qn("w:sectPr"))
    if sect is not None:
        p_pr.remove(sect)


def layout_body_elements(docx_bytes: bytes, values: dict[str, str]) -> list:
    """Body paragraphs and tables from the upload, with placeholders filled."""
    src = Document(io.BytesIO(docx_bytes))
    for paragraph in src.element.body.iter(qn("w:p")):
        _replace_paragraph_placeholders(paragraph, values)

    elements = []
    for child in list(src.element.body):
        if child.tag == qn("w:sectPr"):
            continue
        if child.tag == qn("w:p"):
            _strip_paragraph_section(child)
            text = _element_text(child)
            if _is_letterhead_text(text):
                continue
            if text.lower().startswith("disclaimer"):
                continue
            elements.append(deepcopy(child))
        elif child.tag == qn("w:tbl"):
            blob = _element_text(child)
            if _is_letterhead_text(blob):
                continue
            _mark_layout_table(child)
            elements.append(deepcopy(child))
    while elements and elements[0].tag == qn("w:p") and not _element_text(elements[0]):
        elements.pop(0)
    while elements and elements[-1].tag == qn("w:p") and not _element_text(elements[-1]):
        elements.pop()
    return elements


# Printed heading words. The catalog name "Calories (Energy)" is not in "Energy =".
_PARAGRAPH_HEADING_PATTERNS = {
    "calories": ["ENERGY", "CALORIES"],
    "carbohydrate": ["CARBOHYDRATE"],
}


def _patterns_for_test(test_key: str, test_name: str) -> list[str]:
    proto = _proto()
    patterns: list[str] = []
    for _indices, keys, title_patterns in proto.FOOD_PRUNE_BLOCKS:
        if test_key in keys:
            patterns.extend(title_patterns)
    if not patterns:
        patterns.extend(_PARAGRAPH_HEADING_PATTERNS.get(test_key, []))
    if not patterns:
        name = (test_name or "").strip().upper()
        if len(name) >= 4:
            patterns.append(name)
    return patterns


def _is_our_heading(text: str, patterns: list[str]) -> bool:
    first = (text or "").split("\n", 1)[0].strip()
    if not first or not patterns:
        return False
    upper = first.upper()
    if not any(pat in upper for pat in patterns):
        return False
    proto = _proto()
    if proto._is_body_signature_paragraph(first):
        return False
    if proto._is_observation_section_title_line(first):
        return True
    if proto._is_nutrition_paragraph_formula_heading(first):
        return True
    return first.endswith(":") and len(first) <= 80


def _is_other_heading(text: str, patterns: list[str]) -> bool:
    first = (text or "").split("\n", 1)[0].strip()
    if not first:
        return False
    proto = _proto()
    if proto._is_body_signature_paragraph(first) or first.lower().startswith("disclaimer"):
        return True
    upper = first.upper()
    if any(pat in upper for pat in patterns):
        return False
    if proto._is_observation_section_title_line(first):
        return True
    if proto._is_nutrition_paragraph_formula_heading(first):
        return True
    return False


def _observation_started(doc: Document, child) -> bool:
    if not child.tag.endswith("p"):
        return False
    text = (Paragraph(child, doc).text or "").strip()
    return _proto()._is_observation_heading(text)


def _find_section_start(doc: Document, patterns: list[str]):
    seen = False
    for child in doc.element.body:
        if _observation_started(doc, child):
            seen = True
            continue
        if not seen or not child.tag.endswith("p"):
            continue
        text = (Paragraph(child, doc).text or "").strip()
        if _is_our_heading(text, patterns):
            return child
    return None


def _section_elements(doc: Document, start, patterns: list[str]) -> list:
    span = [start]
    nxt = start.getnext()
    while nxt is not None:
        if nxt.tag.endswith("p"):
            text = (Paragraph(nxt, doc).text or "").strip()
            if text and _is_other_heading(text, patterns):
                break
            if not text and _proto()._paragraph_is_page_break_only(nxt):
                follower = nxt.getnext()
                follower_text = ""
                if follower is not None and follower.tag.endswith("p"):
                    follower_text = (Paragraph(follower, doc).text or "").strip()
                if follower_text and _is_other_heading(follower_text, patterns):
                    break
        span.append(nxt)
        nxt = nxt.getnext()
    return span


def _last_observation_anchor(doc: Document):
    proto = _proto()
    seen = False
    anchor = None
    for child in doc.element.body:
        if _observation_started(doc, child):
            seen = True
            anchor = child
            continue
        if not seen:
            continue
        if child.tag.endswith("p"):
            text = (Paragraph(child, doc).text or "").strip()
            if text and (
                proto._is_body_signature_paragraph(text)
                or text.lower().startswith("disclaimer")
            ):
                break
        if child.tag.endswith("p") or child.tag.endswith("tbl"):
            anchor = child
    return anchor


def _insert_after(anchor, elements: list):
    current = anchor
    for element in elements:
        current.addnext(element)
        current = element
    return current


def _is_leading_title_paragraph(element, patterns: list[str]) -> bool:
    """A short test title, not a filled result line such as 'Protein -3.52 %'."""
    if not element.tag.endswith("p"):
        return False
    text = _element_text(element)
    if not text or not _is_our_heading(text, patterns):
        return False
    proto = _proto()
    first = text.split("\n", 1)[0].strip()
    base = proto._strip_section_title_number(first).strip().rstrip(":=").strip()
    if not base or any(ch.isdigit() for ch in base):
        return False
    return len(base) <= 40


def _drop_leading_title(elements: list, patterns: list[str]) -> list:
    """Drop a duplicate heading from the upload. The protocol title stays."""
    kept = list(elements)
    while kept and _is_leading_title_paragraph(kept[0], patterns):
        kept.pop(0)
    while kept and kept[0].tag == qn("w:p") and not _element_text(kept[0]):
        kept.pop(0)
    return kept


def _number_inserted_heading(doc: Document, first_el) -> None:
    if first_el is None or not first_el.tag.endswith("p"):
        return
    proto = _proto()
    para = Paragraph(first_el, doc)
    text = (para.text or "").strip()
    if not text:
        return
    lines = text.split("\n")
    first = lines[0].strip()
    if proto.SECTION_TITLE_NUM_RE.match(first):
        return
    if not proto._is_observation_section_title_line(first):
        return
    number = 1
    seen = False
    for child in doc.element.body:
        if child is first_el:
            break
        if _observation_started(doc, child):
            seen = True
            continue
        if not seen or not child.tag.endswith("p"):
            continue
        earlier = (Paragraph(child, doc).text or "").split("\n", 1)[0].strip()
        if earlier and proto._is_observation_section_title_line(earlier):
            number += 1
    base = proto._strip_section_title_number(first)
    if not base.endswith(":") and not base.endswith("="):
        base = f"{base}:"
    lines[0] = f"{number}. {base}"
    proto._set_paragraph_text(para, "\n".join(lines))


def apply_formula_layouts(
    doc: Document,
    ordered_keys: list[str],
    by_key: dict,
    layouts: dict[str, bytes],
    ctx: Optional[dict[str, float]] = None,
) -> None:
    """Replace or append observation blocks for tests that have an uploaded file."""
    if not layouts:
        return
    for test_key in ordered_keys:
        payload = layouts.get(test_key)
        row = by_key.get(test_key)
        if not payload or row is None:
            continue
        values = placeholder_values(test_key, row, ctx)
        elements = layout_body_elements(payload, values)
        if not elements:
            continue
        patterns = _patterns_for_test(test_key, getattr(row, "test_name", "") or "")
        start = _find_section_start(doc, patterns) if patterns else None
        if start is not None:
            elements = _drop_leading_title(elements, patterns)
            if not elements:
                continue
            span = _section_elements(doc, start, patterns)
            for element in span[1:]:
                parent = element.getparent()
                if parent is not None:
                    parent.remove(element)
            _insert_after(start, elements)
            continue
        anchor = _last_observation_anchor(doc)
        if anchor is None:
            logger.warning("No observation anchor for %s; layout skipped", test_key)
            continue
        _insert_after(anchor, elements)
        _number_inserted_heading(doc, elements[0])


def apply_layouts_for_results(doc: Document, sample, by_key: dict, ctx: Optional[dict] = None) -> None:
    """Load stored Word blocks and insert them for this protocol."""
    from services.formula_layouts import layouts_for_results

    layouts = layouts_for_results(by_key)
    if not layouts:
        return
    selected: list[str] = []
    if sample is not None and hasattr(sample, "selected_test_keys"):
        selected = list(sample.selected_test_keys())
    ordered = [key for key in selected if key in layouts and key in by_key]
    for key in by_key:
        if key in layouts and key not in ordered:
            ordered.append(key)
    apply_formula_layouts(doc, ordered, by_key, layouts, ctx)
