"""
services/review_request_docx.py
--------------------------------
Fill reference/Review of Request_formatted.docx from a reception request.

Yellow cells take sample data. Red header placeholders are left blank.
The department table has one data row per test. The Remark column takes the
optional remark reception typed for that sample and test, or stays blank.
"""

from __future__ import annotations

import io
import logging
from copy import deepcopy
from datetime import date
from typing import Optional

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt
from docx.table import Table, _Cell

from services.ctr_verification import _ctr_display_name, _logo_list_keys_for_sample
from services.document_templates import REVIEW_REQUEST_FORM_PATH
from services.docx_layout import delete_table_rows_range, ensure_table_rows
from services.docx_to_pdf import convert_docx_bytes_to_pdf
from services.protocols.test_catalog import (
    CATEGORY_FOOD,
    CATEGORY_MICRO,
    CATEGORY_WATER,
    TEST_CATALOG,
    default_test_keys_for_category,
    filter_keys_for_category,
    normalize_category,
)
from services.requests import (
    SampleRow,
    TestRequestData,
    effective_sample_request_details,
)

logger = logging.getLogger(__name__)

_CHECK_ON = "\u2611"
_CHECK_OFF = "\u2610"

# Question text (normalized) -> sample flag. Conformity is not on this form.
_CHECKLIST_FLAGS = (
    ("checked for the sample quantity", "verify_qty_checked"),
    ("checked for availability of chemical & reagents", "verify_chemical_available"),
    ("checked for the availability of methods", "verify_methods_available"),
    ("informed the testing methods to the customer", "verify_methods_informed"),
    ("informed turnaround time to customer", "verify_tat_informed"),
    ("the sample is ready for issuing", "verify_ready_to_issue"),
)


def _fmt_date(value: Optional[date]) -> str:
    if value is None:
        return ""
    return value.strftime("%d-%m-%Y")


def _norm_label(text: str) -> str:
    cleaned = (text or "").replace(".", " ").replace("&", " and ")
    words = cleaned.split()
    if words and words[0].isdigit():
        words = words[1:]
    return " ".join(words).lower()


def _yes_no_word(value: Optional[bool]) -> str:
    if value is True:
        return "Yes"
    if value is False:
        return "No"
    return ""


def yes_no_checkbox_line(value: Optional[bool]) -> str:
    """Template marks: checked box follows the reception Yes/No answer."""
    yes = _CHECK_ON if value is True else _CHECK_OFF
    no = _CHECK_ON if value is False else _CHECK_OFF
    return f"{yes} Yes {no} No"


def _set_cell_text(cell: _Cell, text: str) -> None:
    """Replace cell text. A new run drops template yellow/red highlight."""
    paragraphs = cell.paragraphs
    if not paragraphs:
        cell.text = text or ""
        return
    paragraphs[0].text = text or ""
    for paragraph in paragraphs[1:]:
        paragraph.text = ""


def _unique_row_cells(row) -> list[_Cell]:
    cells: list[_Cell] = []
    seen: set[int] = set()
    for cell in row.cells:
        key = id(cell._tc)
        if key in seen:
            continue
        seen.add(key)
        cells.append(cell)
    return cells


def _catalog_method(test_key: str) -> str:
    if test_key in TEST_CATALOG:
        return (TEST_CATALOG[test_key].method or "").strip()
    try:
        from services.protocols.test_catalog import get_test

        return (get_test(test_key).method or "").strip()
    except Exception:  # noqa: BLE001
        return ""


def review_test_rows(sample: SampleRow) -> list[tuple[str, str, str]]:
    """Test name, method, and optional remark for each test, in CTR order."""
    cat = normalize_category(sample.category)
    keys = [k for k in (sample.test_keys or []) if k]
    if not keys and cat == CATEGORY_FOOD:
        keys = _logo_list_keys_for_sample(sample)
    if not keys and cat in (CATEGORY_WATER, CATEGORY_MICRO):
        keys = default_test_keys_for_category(cat)
    else:
        allowed = set(filter_keys_for_category(keys, cat))
        keys = [k for k in keys if k in allowed or k not in TEST_CATALOG]

    chosen = getattr(sample, "chosen_methods", None) or {}
    remarks = getattr(sample, "chosen_remarks", None) or {}
    rows: list[tuple[str, str, str]] = []
    seen: set[str] = set()
    for key in keys:
        if key in seen:
            continue
        seen.add(key)
        name = _ctr_display_name(key)
        if not name:
            continue
        method = str(chosen.get(key) or "").strip() or _catalog_method(key)
        remark = str(remarks.get(key) or "").strip()
        rows.append((name, method, remark))

    named_seen: set[str] = set()
    for item in getattr(sample, "named_pending_tests", None) or []:
        name = str((item or {}).get("name") or "").strip()
        if not name or name.lower() in named_seen:
            continue
        named_seen.add(name.lower())
        method = str((item or {}).get("method") or "").strip()
        remark = str((item or {}).get("remark") or "").strip()
        rows.append((name, method, remark))

    if rows:
        return rows
    if cat == CATEGORY_FOOD:
        return []
    param = (sample.parameters or "").strip()
    if param:
        return [(part.strip(), "", "") for part in param.split(",") if part.strip()]
    return []


def _sample_field_map(data: TestRequestData, sample: SampleRow) -> dict[str, str]:
    details = effective_sample_request_details(sample, data)
    lab_code = (data.lab_code or sample.verify_lab_code or "").strip()
    sampling_by_lab = details.get("sampling_by_lab")
    sampling_flag = sampling_by_lab if isinstance(sampling_by_lab, bool) else None
    client_sampled = sampling_flag is False
    dash = "--"
    return {
        "sample name": sample.sample_name or "",
        "lab code": lab_code,
        "sample received date": _fmt_date(data.request_date),
        "batch no": sample.batch_code or "",
        "customer name": (data.customer.customer_name or "").strip(),
        "customer address": (data.customer.address or "").strip(),
        "sample condition": (sample.verify_sample_condition or "").strip(),
        "review date": _fmt_date(sample.verify_review_date),
        "sample quantity": sample.quantity or "",
        "sample drawn by": sample.sample_drawn_by or "",
        "date of manufacture": _fmt_date(sample.mfg_date),
        "best before": _fmt_date(sample.best_before),
        "appearance": sample.appearance or "",
        "date sampling": dash if client_sampled else _fmt_date(sample.sampling_date),
        "sampling done by laboratory": _yes_no_word(sampling_flag),
        "location of sampling": dash if client_sampled else (sample.sampling_location or ""),
        "sampling method": dash if client_sampled else (sample.sampling_method or ""),
        "---": "",
    }


def _fill_labelled_pairs(table: Table, values: dict[str, str]) -> None:
    for row in table.rows:
        cells = _unique_row_cells(row)
        index = 0
        while index + 1 < len(cells):
            label = _norm_label(cells[index].text)
            if label in values:
                _set_cell_text(cells[index + 1], values[label])
            index += 2


def _clear_red_header_placeholders(table: Table) -> None:
    for row in table.rows:
        for cell in _unique_row_cells(row):
            if cell.text.strip().lower() == "jj":
                _set_cell_text(cell, "")


def _fill_test_table(table: Table, rows: list[tuple[str, str, str]]) -> None:
    header_idx = None
    for index, row in enumerate(table.rows):
        if _norm_label(row.cells[0].text) in {"sr no", "sr"}:
            header_idx = index
            break
    if header_idx is None:
        raise ValueError("Review of Request test table has no Sr. No. header")
    first = header_idx + 1
    needed = len(rows)
    current = len(table.rows) - first
    if needed > current:
        ensure_table_rows(table, first_data_row=first, needed_data_rows=needed)
    elif needed < current:
        delete_table_rows_range(table, first + needed, len(table.rows))
    for offset, (parameter, method, remark) in enumerate(rows):
        cells = _unique_row_cells(table.rows[first + offset])
        _set_cell_text(cells[0], str(offset + 1))
        if len(cells) > 1:
            _set_cell_text(cells[1], parameter)
        if len(cells) > 2:
            _set_cell_text(cells[2], method)
        if len(cells) > 3:
            _set_cell_text(cells[3], remark)
    for offset in range(needed):
        _set_single_line_test_row(table.rows[first + offset])


def _fill_checkboxes(table: Table, sample: SampleRow) -> None:
    flags = {_norm_label(label): attr for label, attr in _CHECKLIST_FLAGS}
    for row in table.rows:
        cells = _unique_row_cells(row)
        if len(cells) < 2:
            continue
        question = _norm_label(cells[0].text)
        attr = flags.get(question)
        if attr is None:
            continue
        _set_cell_text(cells[1], yes_no_checkbox_line(getattr(sample, attr, None)))


def _set_review_title(doc: Document, sample_name: str) -> None:
    """Keep the reference title run: bold, 13 pt, sample name in capitals."""
    title = f"REVIEW FOR {(sample_name or '').strip().upper()}".strip()
    for paragraph in doc.paragraphs:
        if not paragraph.text.strip().upper().startswith("REVIEW FOR"):
            continue
        runs = paragraph.runs
        if not runs:
            paragraph.add_run(title)
            runs = paragraph.runs
        runs[0].text = title
        for extra in runs[1:]:
            extra.text = ""
        run = runs[0]
        if run.bold is not True:
            run.bold = True
        if run.font.size is None:
            run.font.size = Pt(13)
        return


def _find_table(doc: Document, needle: str) -> Table:
    wanted = _norm_label(needle)
    for table in doc.tables:
        blob = _norm_label(" ".join(cell.text for row in table.rows for cell in row.cells))
        if wanted in blob:
            return table
    raise ValueError(f"Review of Request template is missing the '{needle}' table")


def _fill_one(data: TestRequestData, sample: SampleRow) -> Document:
    if not REVIEW_REQUEST_FORM_PATH.is_file():
        raise FileNotFoundError(
            f"Review of Request template not found at: {REVIEW_REQUEST_FORM_PATH}"
        )
    doc = Document(str(REVIEW_REQUEST_FORM_PATH))
    _set_review_title(doc, sample.sample_name or "")
    _clear_red_header_placeholders(_find_table(doc, "Document No"))
    _fill_labelled_pairs(_find_table(doc, "Sample Name"), _sample_field_map(data, sample))
    _fill_test_table(_find_table(doc, "Department Name"), review_test_rows(sample))
    _fill_checkboxes(_find_table(doc, "Checked for the sample quantity"), sample)
    return doc


# One line of the test name and method, with a little room for the cell border.
_TEST_ROW_HEIGHT_TWIPS = "320"


def _set_single_line_test_row(row) -> None:
    """Keep a test row to one line so 13 water tests stay on the first page."""
    tr = row._tr
    tr_pr = tr.find(qn("w:trPr"))
    if tr_pr is None:
        tr_pr = OxmlElement("w:trPr")
        tr.insert(0, tr_pr)
    height = tr_pr.find(qn("w:trHeight"))
    if height is None:
        height = OxmlElement("w:trHeight")
        tr_pr.append(height)
    height.set(qn("w:val"), _TEST_ROW_HEIGHT_TWIPS)
    height.set(qn("w:hRule"), "exact")
    for cell in _unique_row_cells(row):
        tc_pr = cell._tc.get_or_add_tcPr()
        margins = tc_pr.find(qn("w:tcMar"))
        if margins is None:
            margins = OxmlElement("w:tcMar")
            tc_pr.append(margins)
        for edge in ("top", "bottom"):
            side = margins.find(qn(f"w:{edge}"))
            if side is None:
                side = OxmlElement(f"w:{edge}")
                margins.append(side)
            side.set(qn("w:w"), "40")
            side.set(qn("w:type"), "dxa")
        for paragraph in cell.paragraphs:
            properties = paragraph._element.get_or_add_pPr()
            spacing = properties.find(qn("w:spacing"))
            if spacing is None:
                spacing = OxmlElement("w:spacing")
                properties.append(spacing)
            spacing.set(qn("w:before"), "0")
            spacing.set(qn("w:after"), "0")
            spacing.set(qn("w:line"), "240")
            spacing.set(qn("w:lineRule"), "auto")


def _element_text(element) -> str:
    return "".join((node.text or "") for node in element.iter(qn("w:t"))).strip()


def _is_empty_paragraph(element) -> bool:
    return element.tag == qn("w:p") and not _element_text(element)


def _is_trailing_blank(element) -> bool:
    """An empty line, or a line whose only content is a page break."""
    return _is_empty_paragraph(element)


def _remove_trailing_empty_paragraphs(body) -> None:
    """Drop blank lines after the last form so they cannot open the next page."""
    sect = body.find(qn("w:sectPr"))
    element = sect.getprevious() if sect is not None else (body[-1] if len(body) else None)
    while element is not None and _is_trailing_blank(element):
        previous = element.getprevious()
        body.remove(element)
        element = previous


def _page_break_before_paragraph():
    """Start the next form on a new page without a hard break or a blank line.

    A hard break still advances a page when the previous form already ended
    at the bottom of a page. pageBreakBefore does not. Zero spacing keeps
    this paragraph from pushing the next form onto a further page.
    """
    paragraph = OxmlElement("w:p")
    properties = OxmlElement("w:pPr")
    properties.append(OxmlElement("w:pageBreakBefore"))
    spacing = OxmlElement("w:spacing")
    spacing.set(qn("w:before"), "0")
    spacing.set(qn("w:after"), "0")
    spacing.set(qn("w:line"), "20")
    spacing.set(qn("w:lineRule"), "exact")
    properties.append(spacing)
    paragraph.append(properties)
    return paragraph


def _append_document(base: Document, extra: Document) -> None:
    """Start the next sample's form on a new page and copy its body."""
    body = base.element.body
    _remove_trailing_empty_paragraphs(body)
    sect = body.find(qn("w:sectPr"))
    break_p = _page_break_before_paragraph()
    if sect is not None:
        sect.addprevious(break_p)
    else:
        body.append(break_p)
    started = False
    for child in list(extra.element.body):
        if child.tag == qn("w:sectPr"):
            continue
        if not started and _is_empty_paragraph(child):
            continue
        started = True
        cloned = deepcopy(child)
        if sect is not None:
            sect.addprevious(cloned)
        else:
            body.append(cloned)


def _active_samples(data: TestRequestData) -> list[SampleRow]:
    samples = [sample for sample in data.samples if not sample.is_empty()]
    if samples:
        return samples
    return [SampleRow(sr_no=1)]


def fill_review_request_bytes(data: TestRequestData) -> bytes:
    """Return a filled Review of Request .docx. One form per sample."""
    samples = _active_samples(data)
    document = _fill_one(data, samples[0])
    for sample in samples[1:]:
        _append_document(document, _fill_one(data, sample))
    _remove_trailing_empty_paragraphs(document.element.body)
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def suggest_review_request_filename(data: TestRequestData, *, ext: str = "docx") -> str:
    name = (data.customer.customer_name or "customer").strip()
    safe = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in name)
    safe = safe[:40].strip("_") or "customer"
    when = data.request_date.isoformat() if data.request_date else "undated"
    suffix = "pdf" if ext.lower() == "pdf" else "docx"
    return f"ReviewOfRequest_{safe}_{when}.{suffix}"


def generate_review_request_documents(
    data: TestRequestData,
) -> tuple[bytes, bytes | None, str, str, str | None]:
    """
    Returns (docx_bytes, pdf_bytes_or_none, docx_filename, pdf_filename, pdf_error).

    PDF uses the same Word-to-PDF conversion as the CTR. There is no separate layout.
    """
    docx_bytes = fill_review_request_bytes(data)
    docx_name = suggest_review_request_filename(data, ext="docx")
    pdf_name = suggest_review_request_filename(data, ext="pdf")
    pdf_bytes, convert_err = convert_docx_bytes_to_pdf(docx_bytes)
    if pdf_bytes:
        return docx_bytes, pdf_bytes, docx_name, pdf_name, None
    if convert_err:
        logger.warning("Review of Request DOCX to PDF failed: %s", convert_err)
    return docx_bytes, None, docx_name, pdf_name, convert_err
