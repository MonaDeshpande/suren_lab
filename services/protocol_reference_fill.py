"""
Fill calculated values into a Word file the analyst supplies.

The file's layout is left alone. Only text inside yellow highlight is replaced.
A test heading selects the test. The row label selects the input. A yellow
formula line keeps its operators and units, and the numbers are updated.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from docx import Document
from docx.oxml.ns import qn
from docx.table import Table, _Cell
from docx.text.paragraph import Paragraph

from services.document_templates import read_standards_reference
from services.protocol_store import TestResultRow
from services.protocols.test_catalog import TEST_CATALOG

_NUMBER_PREFIX = re.compile(r"[+-]?(?:\d+(?:\.\d+)?)")
_NUMBER = re.compile(r"\d+(?:\.\d+)?")
_EXPRESSION = re.compile(r"\d\s*[=×xX*/÷+\-−]\s*\d")
_PAREN_VAR = re.compile(r"\(([A-Za-z][A-Za-z0-9]{0,5})\)\s*$")
_SR_NO = re.compile(r"\d+")
_YELLOW_FILLS = frozenset({"YELLOW", "FFFF00", "FFFF66", "FFFF99", "FFFF33"})


@dataclass
class ReferenceFillResult:
    docx_bytes: bytes
    filled: int = 0
    unmatched: list[str] = field(default_factory=list)


@dataclass
class ReferenceSource:
    data: bytes
    filename: str
    is_new: bool


@dataclass
class _BoundTest:
    row: TestResultRow
    lab: object | None

    def names(self) -> list[str]:
        found: list[str] = []
        lab_name = getattr(self.lab, "name", "") or ""
        if lab_name.strip():
            found.append(lab_name.strip())
        saved = (self.row.test_name or "").strip()
        if saved and saved not in found:
            found.append(saved)
        return found

    def inputs(self) -> list:
        return list(getattr(self.lab, "inputs", None) or [])


@dataclass
class _FillState:
    bounds: list[_BoundTest]
    appearance: str
    fields: dict[str, str] = field(default_factory=dict)
    current: _BoundTest | None = None
    filled: int = 0
    unmatched: list[str] = field(default_factory=list)
    worked_lines: list[str] = field(default_factory=list)


_SKIP_WORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "for",
        "from",
        "g",
        "gm",
        "gms",
        "gram",
        "grams",
        "in",
        "mg",
        "ml",
        "of",
        "on",
        "the",
        "to",
    }
)
_RESULT_ONLY = re.compile(r"^=?\s*\d+(?:\.\d+)?(?:\s*%)?\s*$")


def load_reference_docx(
    *,
    upload_name: str = "",
    upload_bytes: bytes | None = None,
    path: str = "",
    stored_name: str = "",
    stored_bytes: bytes | None = None,
) -> ReferenceSource:
    """Choose the Word file: a path, then an upload, then the file saved on the sample."""
    raw_path = (path or "").strip().strip('"')
    if raw_path:
        file_path = Path(raw_path)
        if file_path.suffix.lower() != ".docx":
            raise ValueError("The reference file must be a Word .docx file.")
        if not file_path.is_file():
            raise FileNotFoundError(f"Reference file not found: {file_path}")
        return ReferenceSource(
            data=file_path.read_bytes(),
            filename=file_path.name,
            is_new=True,
        )

    if upload_bytes:
        name = (upload_name or "reference.docx").strip() or "reference.docx"
        if not name.lower().endswith(".docx"):
            raise ValueError("The reference file must be a Word .docx file.")
        return ReferenceSource(data=upload_bytes, filename=Path(name).name, is_new=True)

    standards = read_standards_reference(stored_name) if (stored_name or "").strip() else None
    if standards is not None:
        return ReferenceSource(
            data=standards,
            filename=Path(stored_name).name,
            is_new=False,
        )

    if stored_bytes:
        name = (stored_name or "reference.docx").strip() or "reference.docx"
        return ReferenceSource(data=stored_bytes, filename=name, is_new=False)

    raise ValueError(
        "Enter the path of the reference Word file, or choose the file. "
        r"Example: E:\reference_format.docx"
    )


def fill_known_test_yellow(
    doc: Document,
    row: TestResultRow,
    ctx: dict | None = None,
    worked_lines: list[str] | None = None,
) -> _FillState:
    """Replace yellow example text in one uploaded test block."""
    bound = _BoundTest(row=row, lab=_lab_test_for(row))
    fields: dict[str, str] = {}
    moisture = _moisture_text(row, ctx or {})
    if moisture:
        fields["Moisture %"] = moisture
    state = _FillState(
        bounds=[bound],
        appearance="",
        fields=fields,
        current=bound,
        worked_lines=list(worked_lines or []),
    )
    _walk_body(doc, state)
    return state


def _moisture_text(row: TestResultRow, ctx: dict) -> str:
    raw = (row.inputs or {}).get("moisture_pct")
    if raw is not None and str(raw).strip():
        return str(raw).strip()
    value = ctx.get("moisture")
    if value is None:
        return ""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value).strip()
    text = f"{number:.4f}".rstrip("0").rstrip(".")
    return text


def fill_reference_protocol_bytes(
    docx_bytes: bytes,
    results: list[TestResultRow],
    appearance_text: str = "",
    field_values: dict[str, str] | None = None,
) -> ReferenceFillResult:
    """Write saved calculations into yellow text. Leave every other run alone."""
    doc = Document(io.BytesIO(docx_bytes))
    state = _FillState(
        bounds=_bind_results(results),
        appearance=_appearance_value(appearance_text, results),
        fields={
            str(label): str(value).strip()
            for label, value in (field_values or {}).items()
            if str(value or "").strip()
        },
    )
    _walk_body(doc, state)
    out = io.BytesIO()
    doc.save(out)
    return ReferenceFillResult(
        docx_bytes=out.getvalue(),
        filled=state.filled,
        unmatched=state.unmatched,
    )


def _bind_results(results: list[TestResultRow]) -> list[_BoundTest]:
    bound: list[_BoundTest] = []
    for row in results:
        bound.append(_BoundTest(row=row, lab=_lab_test_for(row)))
    return bound


def _lab_test_for(row: TestResultRow):
    if row.formula_id:
        try:
            from services.custom_formulas import resolve_lab_test

            return resolve_lab_test(row.test_key, row.formula_id)
        except Exception:  # noqa: BLE001
            pass
    catalog = TEST_CATALOG.get((row.test_key or "").strip())
    if catalog is not None:
        return catalog
    try:
        from services.protocols.test_catalog import get_test

        return get_test(row.test_key)
    except Exception:  # noqa: BLE001
        return None


def _appearance_value(header_text: str, results: list[TestResultRow]) -> str:
    for row in results:
        if row.test_key == "appearance" and (row.result_value or "").strip():
            return row.result_value.strip()
    return (header_text or "").strip()


def _walk_body(doc: Document, state: _FillState) -> None:
    body = doc.element.body
    for child in body.iterchildren():
        if child.tag == qn("w:p"):
            _fill_paragraph(Paragraph(child, doc), state, row_label="")
        elif child.tag == qn("w:tbl"):
            _fill_table(Table(child, doc), state)


def _cells_in_row(table: Table, row) -> list:
    """Cells actually stored in this row.

    ``row.cells`` repeats horizontally spanned cells and can hand back a
    recycled element object, so identity across rows is not reliable.
    """
    cells = []
    seen: list = []
    for tc in row._tr.tc_lst:
        if tc.vMerge == "continue":
            continue
        if any(tc is previous for previous in seen):
            continue
        seen.append(tc)
        cells.append(_Cell(tc, table))
    return cells


def _fill_blank_reading_cell(cells: list, label: str, state: _FillState) -> None:
    """Write a saved input into a blank Reading cell.

    Uploaded sugar layouts leave "Concentration of Sugar in mg (From Chart)"
    empty, with no yellow example for the usual replacement to edit.
    """
    if not label or _looks_like_formula(label):
        return
    blanks = [cell for cell in cells if not (cell.text or "").strip()]
    if len(blanks) != 1:
        return
    value = ""
    if state.current is not None:
        field_item = _match_input(state.current, label)
        if field_item is not None:
            value = _input_text(state.current, field_item)
    if not value:
        hit = _match_input_global(state.bounds, label)
        if hit is not None:
            bound, field_item = hit
            value = _input_text(bound, field_item)
    if not value:
        return
    paragraph = blanks[0].paragraphs[0] if blanks[0].paragraphs else blanks[0].add_paragraph()
    if paragraph.runs:
        paragraph.runs[0].text = value
        for run in paragraph.runs[1:]:
            run.text = ""
    else:
        paragraph.add_run(value)
    state.filled += 1


def _fill_table(table: Table, state: _FillState) -> None:
    for row in table.rows:
        cells = _cells_in_row(table, row)
        label_parts: list[str] = []
        yellow_cells = []
        nested: list[Table] = []
        for cell in cells:
            groups = _yellow_groups(cell)
            if groups:
                yellow_cells.append((cell, groups))
            else:
                text = (cell.text or "").strip()
                if text and not _SR_NO.fullmatch(text):
                    label_parts.append(text)
            nested.extend(cell.tables)
        label = " ".join(label_parts).strip()
        if yellow_cells:
            for cell, groups in yellow_cells:
                cell_label = " ".join(
                    part
                    for part in (label, _cell_plain_text(cell))
                    if part
                ).strip()
                _fill_groups(groups, cell_label or label, state)
        else:
            found = _find_test(label, state.bounds)
            if found is not None:
                state.current = found
        _fill_blank_reading_cell(cells, label, state)
        for child in nested:
            _fill_table(child, state)


def _fill_paragraph(paragraph: Paragraph, state: _FillState, row_label: str) -> None:
    label = row_label or _non_yellow_text(paragraph).strip() or (paragraph.text or "").strip()
    found = _find_test(label, state.bounds)
    if found is not None:
        state.current = found
    groups = _paragraph_yellow_groups(paragraph)
    if groups:
        _fill_groups(groups, label, state)


def _fill_groups(groups: list[list], label: str, state: _FillState) -> None:
    for group in groups:
        _fill_one_group(group, label, state)


def _fill_one_group(group: list, label: str, state: _FillState) -> None:
    old = "".join((run.text or "") for run in group)
    if not old.strip():
        return
    updated = _replacement_text(old, label, state)
    if updated is None or updated == old:
        if updated is None:
            state.unmatched.append(_unmatched_label(label, old))
        return
    group[0].text = updated
    for run in group:
        _clear_yellow_mark(run)
    for run in group[1:]:
        run.text = ""
    state.filled += 1


def _clear_yellow_mark(run) -> None:
    """Drop the template highlight once the yellow text has been replaced."""
    r_pr = run._element.find(qn("w:rPr"))
    if r_pr is None:
        return
    highlight = r_pr.find(qn("w:highlight"))
    if highlight is not None:
        val = (highlight.get(qn("w:val")) or highlight.get("val") or "").lower()
        if val == "yellow":
            r_pr.remove(highlight)
    shading = r_pr.find(qn("w:shd"))
    if shading is not None:
        fill = (shading.get(qn("w:fill")) or shading.get("fill") or "").upper()
        if fill in _YELLOW_FILLS:
            r_pr.remove(shading)


def _replacement_text(old: str, label: str, state: _FillState) -> Optional[str]:
    if _is_expression(old):
        target = _find_test(label, state.bounds) or state.current
        if target is None:
            return None
        updated = _substitute_expression(label, old, target, state.appearance)
        if updated is not None:
            return updated
        return _take_worked_line(state)

    if _is_appearance_label(label):
        value = state.appearance
        if not value:
            return None
        return _apply_value_keeping_unit(old, value)

    if _moisture_only_label(label):
        moisture = state.fields.get("Moisture %", "")
        if moisture:
            return _apply_value_keeping_unit(old, moisture)

    labeled = _match_labeled_value(label, state.fields)
    if labeled:
        return _apply_value_keeping_unit(old, labeled)

    if state.current is not None:
        field = _match_input(state.current, label)
        if field is not None:
            value = _input_text(state.current, field)
            if value:
                return _apply_value_keeping_unit(old, value)

    named = _find_test(label, state.bounds)
    if named is not None:
        value = _result_text(named, state.appearance)
        if value:
            return _apply_value_keeping_unit(old, value)

    global_hit = _match_input_global(state.bounds, label)
    if global_hit is not None:
        bound, item = global_hit
        value = _input_text(bound, item)
        if value:
            return _apply_value_keeping_unit(old, value)

    if state.current is not None and _norm(label) in {
        "result",
        "reading",
        "readings",
        "observation",
    }:
        value = _result_text(state.current, state.appearance)
        if value:
            return _apply_value_keeping_unit(old, value)

    if (
        state.worked_lines
        and _is_result_only(old)
        and _looks_like_formula(label)
    ):
        return _take_worked_line(state)
    return None


def _take_worked_line(state: _FillState) -> Optional[str]:
    if not state.worked_lines:
        return None
    return state.worked_lines.pop(0)


def _is_result_only(text: str) -> bool:
    return _RESULT_ONLY.match((text or "").strip()) is not None


def _moisture_only_label(label: str) -> bool:
    words = _significant_words(label)
    allowed = {"moisture", "percent", "percentage", "pct"}
    return bool(words) and all(word in allowed for word in words)


def _looks_like_formula(label: str) -> bool:
    lower = (label or "").lower()
    return any(token in lower for token in ("×", " x ", "/", "=", "−"))


def _substitute_expression(
    description: str,
    yellow: str,
    bound: _BoundTest,
    appearance: str,
) -> Optional[str]:
    variables = _variables(bound)
    slots = _description_slots(description, list(variables))
    numbers = list(_NUMBER.finditer(yellow))
    if not numbers:
        return None
    result = _result_text(bound, appearance)
    result_at: Optional[int] = None
    if slots and len(numbers) == len(slots) + 1:
        result_at = len(numbers) - 1
    elif slots and len(numbers) == len(slots):
        result_at = None
    else:
        return None

    spans: list[tuple[int, int, str]] = []
    for index, match in enumerate(numbers):
        if index == result_at:
            if result:
                spans.append((match.start(), match.end(), result))
            continue
        kind, token = slots[index]
        if kind == "var" and token in variables:
            spans.append((match.start(), match.end(), variables[token]))
    if not spans:
        return None
    return _replace_spans(yellow, spans)


def _description_slots(description: str, tokens: list[str]) -> list[tuple[str, str]]:
    pattern = _slot_pattern(tokens)
    slots: list[tuple[str, str]] = []
    for match in pattern.finditer(description or ""):
        raw = match.group(0)
        if _NUMBER.fullmatch(raw):
            slots.append(("const", raw))
        else:
            slots.append(("var", raw.upper()))
    return slots


def _slot_pattern(tokens: list[str]) -> re.Pattern[str]:
    parts = [re.escape(token) for token in sorted(set(tokens), key=len, reverse=True)]
    number = r"\d+(?:\.\d+)?"
    body = "|".join([*parts, number]) if parts else number
    return re.compile(rf"(?<![A-Za-z0-9])(?:{body})(?![A-Za-z0-9])", re.IGNORECASE)


def _variables(bound: _BoundTest) -> dict[str, str]:
    found: dict[str, str] = {}
    inputs = bound.row.inputs or {}
    for item in bound.inputs():
        match = _PAREN_VAR.search(getattr(item, "label", "") or "")
        if not match:
            continue
        raw = inputs.get(item.key)
        if raw is None or str(raw).strip() == "":
            continue
        found[match.group(1).upper()] = str(raw).strip()
    return found


def _apply_value_keeping_unit(old: str, new: str) -> str:
    """Replace the value and keep a unit that was already typed in the yellow text."""
    new = (new or "").strip()
    if not new:
        return old
    stripped = (old or "").strip()
    match = _NUMBER_PREFIX.match(stripped)
    if not match:
        return new
    suffix = stripped[match.end() :]
    if not suffix.strip():
        return new
    unit = suffix.strip()
    if new.endswith(unit):
        return new
    return new + suffix


def _replace_spans(text: str, spans: list[tuple[int, int, str]]) -> str:
    parts: list[str] = []
    cursor = 0
    for start, end, new in spans:
        parts.append(text[cursor:start])
        parts.append(new)
        cursor = end
    parts.append(text[cursor:])
    return "".join(parts)


def _result_text(bound: _BoundTest, appearance: str) -> str:
    if bound.row.test_key == "appearance":
        return appearance or (bound.row.result_value or "").strip()
    return (bound.row.result_value or "").strip()


def _input_text(bound: _BoundTest, item) -> str:
    raw = (bound.row.inputs or {}).get(item.key)
    if raw is None:
        return ""
    return str(raw).strip()


def _is_expression(text: str) -> bool:
    return _EXPRESSION.search(text or "") is not None


def _match_labeled_value(label: str, fields: dict[str, str]) -> str:
    """Longest report-field label contained in the row text."""
    hay = _norm(label)
    if not hay or not fields:
        return ""
    best = ""
    best_len = 0
    for name, value in fields.items():
        needle = _norm(name)
        if len(needle) < 4 or not value:
            continue
        if set(_significant_words(name)) <= {"moisture", "percent", "percentage", "pct"}:
            if not _moisture_only_label(label):
                continue
        if hay == needle or contains_phrase(hay, needle):
            if len(needle) > best_len:
                best = value
                best_len = len(needle)
    return best


def _is_appearance_label(text: str) -> bool:
    return contains_phrase(_norm(text), "appearance")


def _find_test(text: str, bounds: list[_BoundTest]) -> Optional[_BoundTest]:
    hay = _norm(text)
    if not hay:
        return None
    best: Optional[_BoundTest] = None
    best_len = 0
    for bound in bounds:
        for name in bound.names():
            needle = _norm(name)
            if len(needle) < 4 or not contains_phrase(hay, needle):
                continue
            if len(needle) > best_len:
                best = bound
                best_len = len(needle)
    return best


def _match_input(bound: _BoundTest, label: str):
    hay = _norm(label)
    if not hay:
        return None
    best = None
    best_len = 0
    for item in bound.inputs():
        needle = _norm(getattr(item, "label", "") or "")
        if not needle:
            continue
        same = hay == needle
        contained = len(needle) >= 8 and (
            contains_phrase(hay, needle) or contains_phrase(needle, hay)
        )
        words = _label_words_match(hay, needle)
        if (same or contained or words) and len(needle) > best_len:
            best = item
            best_len = len(needle)
    return best


def _match_input_global(bounds: list[_BoundTest], label: str):
    hits = []
    for bound in bounds:
        item = _match_input(bound, label)
        if item is not None:
            hits.append((bound, item))
    if len(hits) == 1:
        return hits[0]
    return None


def _unmatched_label(label: str, old: str) -> str:
    where = (label or "yellow field").strip()
    snippet = " ".join(old.split())
    if len(snippet) > 80:
        snippet = snippet[:77] + "..."
    return f"{where}: {snippet}"


def _norm(text: str) -> str:
    value = (text or "").lower()
    value = value.replace("°", " ").replace("º", " ")
    value = value.replace("odour", "odor")
    value = value.replace("µ", "u").replace("μ", "u")
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return " ".join(value.split())


def _significant_words(text: str) -> list[str]:
    words = []
    for word in _norm(text).split():
        if len(word) <= 2 or word in _SKIP_WORDS:
            continue
        words.append(word)
    return words


def _label_words_match(hay: str, needle: str) -> bool:
    """True when every meaningful word of the catalog label is in the row."""
    needed = _significant_words(needle)
    if len(needed) < 2:
        return False
    hay_words = set(_norm(hay).split())
    return all(word in hay_words for word in needed)


def _cell_plain_text(cell) -> str:
    parts = [_non_yellow_text(paragraph) for paragraph in cell.paragraphs]
    return " ".join(part.strip() for part in parts if part.strip())


def contains_phrase(hay: str, needle: str) -> bool:
    if not hay or not needle:
        return False
    return f" {needle} " in f" {hay} "


def _yellow_groups(cell) -> list[list]:
    groups: list[list] = []
    for paragraph in cell.paragraphs:
        groups.extend(_paragraph_yellow_groups(paragraph))
    if groups:
        return groups
    if _cell_is_yellow(cell):
        runs = [run for paragraph in cell.paragraphs for run in paragraph.runs]
        if runs:
            return [runs]
    return []


def _paragraph_yellow_groups(paragraph: Paragraph) -> list[list]:
    groups: list[list] = []
    current: list = []
    for run in paragraph.runs:
        if _run_is_yellow(run):
            current.append(run)
        elif current:
            groups.append(current)
            current = []
    if current:
        groups.append(current)
    return groups


def _non_yellow_text(paragraph: Paragraph) -> str:
    return "".join(
        (run.text or "") for run in paragraph.runs if not _run_is_yellow(run)
    )


def _run_is_yellow(run) -> bool:
    r_pr = run._element.find(qn("w:rPr"))
    if r_pr is None:
        return False
    highlight = r_pr.find(qn("w:highlight"))
    if highlight is not None:
        val = (highlight.get(qn("w:val")) or highlight.get("val") or "").lower()
        if val == "yellow":
            return True
    shading = r_pr.find(qn("w:shd"))
    if shading is not None:
        fill = (shading.get(qn("w:fill")) or shading.get("fill") or "").upper()
        if fill in _YELLOW_FILLS:
            return True
    return False


def _cell_is_yellow(cell) -> bool:
    tc_pr = cell._tc.find(qn("w:tcPr"))
    if tc_pr is None:
        return False
    shading = tc_pr.find(qn("w:shd"))
    if shading is None:
        return False
    fill = (shading.get(qn("w:fill")) or shading.get("fill") or "").upper()
    return fill in _YELLOW_FILLS
