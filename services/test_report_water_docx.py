"""
services/test_report_water_docx.py
----------------------------------
Fill reference/Water test report Blank_final_ref.docx for every water final report.

The reference page, tables, and column widths stay as drawn. This module
writes only the lab's values into those cells and lines. PDF conversion
reuses docx2pdf when available.
"""

from __future__ import annotations

import io
import json
import logging
import time
from copy import deepcopy
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path
from typing import Optional

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Length

from services.document_templates import (
    WATER_FINAL_REPORT_TEMPLATE_PATH,
    WATER_REPORT_TEMPLATE_PATH,
    water_final_report_template_path,
)
from services.docx_layout import (
    combine_docx_bytes,
    finalize_docx_document,
    insert_label_row_before,
    load_template,
    set_cell_text,
    set_paragraph_text,
)
from services.docx_to_pdf import try_convert_docx_to_pdf
from services.protocol_store import ProtocolHeader, TestResultRow
from services.samples import (
    REPORT_FORMAT_BOTH,
    SampleRecord,
    default_report_with_logo,
    default_test_report_no,
    logo_test_keys,
    no_logo_test_keys,
    restrict_report_keys,
    normalize_report_format,
    report_page_label,
    water_report_keys,
)
from services.water_report_catalog import (
    DEFAULT_TESTING_CONDUCTED_AT,
    WATER_MICRO_PLACEHOLDERS,
    WATER_MICRO_PROTOCOL_KEY_MAP,
    WATER_REPORT_CHEMICAL_TABLE_ROWS,
    WATER_REPORT_ELEMENTAL_TABLE_ROWS,
    WATER_REPORT_LIMITS,
    WATER_REPORT_METHOD_LABELS,
    WATER_REPORT_PHYSICAL_TABLE_ROWS,
    WATER_REPORT_REMARK_CHEMICAL,
    WATER_REPORT_REMARK_MICRO,
    WaterReportLimits,
    limits_for_key,
    method_for_key,
)

logger = logging.getLogger(__name__)

DEFAULT_CUSTOMER_SAMPLE_ID = "Drinking Water"
BLANK_FIELD = "---"
_DEBUG_LOG_PATH = Path(__file__).resolve().parent.parent / "debug-3467ee.log"


def _debug_log(*, hypothesis_id: str, location: str, message: str, data: dict) -> None:
    # region agent log
    try:
        payload = {
            "sessionId": "3467ee",
            "hypothesisId": hypothesis_id,
            "location": location,
            "message": message,
            "data": data,
            "timestamp": int(time.time() * 1000),
        }
        with _DEBUG_LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(payload) + "\n")
    except OSError:
        pass
    # endregion


def _length_twips(length: Length | int) -> str:
    """OOXML pgMar attributes use twips, not EMU."""
    if isinstance(length, Length):
        return str(int(length.twips))
    return str(int(length))


@dataclass
class WaterReportFillOptions:
    """Reviewer-editable fields for water final report."""

    ulr_no: str = ""
    report_no_chemical: str = ""
    report_no_micro: str = ""
    report_date: Optional[date] = None
    condition_of_sample: str = ""
    customer_sample_id: str = ""
    date_of_sampling: str = BLANK_FIELD
    location_of_sampling: str = BLANK_FIELD
    sampling_method: str = BLANK_FIELD
    sampling_done_by: str = BLANK_FIELD
    sample_appearance: str = ""
    testing_conducted_at: str = DEFAULT_TESTING_CONDUCTED_AT
    tests_processed: str = ""
    customer_request: str = ""
    test_performance_date: str = ""
    limit_overrides: dict[str, WaterReportLimits] = field(default_factory=dict)
    generated_by: str = ""
    generated_at: str = ""
    authorized_signatory: str = ""
    checked_by: str = ""
    authorized_signatory_role: str = ""
    checked_by_role: str = ""


def _fmt_date(d: Optional[date]) -> str:
    if d is None:
        return ""
    return d.strftime("%d/%m/%Y")


_XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"


def _paragraph_run_elements(paragraph) -> list:
    return [child for child in paragraph._element if child.tag == qn("w:r")]


def _run_element_text(run_el) -> str:
    return "".join((node.text or "") for node in run_el.findall(qn("w:t")))


def _collapse_paragraph_runs(paragraph, start: int, end: int, new_text: str) -> None:
    """Replace runs[start:end] with one run, keeping the first run's font."""
    runs = _paragraph_run_elements(paragraph)
    if start < 0 or start >= end or start >= len(runs):
        return
    end = min(end, len(runs))
    rpr = runs[start].find(qn("w:rPr"))
    rpr_copy = deepcopy(rpr) if rpr is not None else None
    for el in runs[start:end]:
        paragraph._element.remove(el)
    new_run = OxmlElement("w:r")
    if rpr_copy is not None:
        new_run.append(rpr_copy)
    text_node = OxmlElement("w:t")
    if new_text[:1].isspace() or (new_text and new_text[-1].isspace()):
        text_node.set(_XML_SPACE, "preserve")
    text_node.text = new_text
    new_run.append(text_node)
    remaining = _paragraph_run_elements(paragraph)
    if start == 0 or not remaining:
        p_pr = paragraph._element.find(qn("w:pPr"))
        if p_pr is not None:
            p_pr.addnext(new_run)
        else:
            paragraph._element.insert(0, new_run)
    else:
        remaining[start - 1].addnext(new_run)


def _first_tab_run_index(runs: list) -> int | None:
    for index, run_el in enumerate(runs):
        if run_el.find(qn("w:tab")) is not None:
            return index
    return None


def _fill_reference_body_lines(
    doc: Document,
    opts: WaterReportFillOptions,
    *,
    with_logo: bool,
) -> None:
    """Replace ULR, dates, report numbers, and the two authorized-name lines."""
    report_date = _fmt_date(opts.report_date) if opts.report_date else ""
    ulr = (opts.ulr_no or "").strip()
    chem_report = (opts.report_no_chemical or "").strip()
    micro_report = (opts.report_no_micro or "").strip()
    authorized = (opts.authorized_signatory or "").strip()
    report_seen = False

    for para in doc.paragraphs:
        text = para.text or ""
        strip = text.strip()
        runs = _paragraph_run_elements(para)
        if not runs:
            continue
        if strip.startswith("ULR No"):
            qsf_at = next(
                (i for i, run_el in enumerate(runs) if "QSF" in _run_element_text(run_el)),
                None,
            )
            end = qsf_at if qsf_at is not None else len(runs)
            while end > 0 and not _run_element_text(runs[end - 1]).strip():
                end -= 1
            if not with_logo:
                label = ""
            elif ulr:
                label = f"ULR No: {ulr}"
            else:
                label = "ULR No:"
            _collapse_paragraph_runs(para, 0, end, label)
            continue
        if strip.startswith("Date:"):
            tab_at = _first_tab_run_index(runs)
            date_end = tab_at if tab_at is not None else len(runs)
            date_label = f"Date: {report_date}" if report_date else "Date:"
            _collapse_paragraph_runs(para, 0, date_end, date_label)
            if "Report No" in text:
                runs = _paragraph_run_elements(para)
                report_at = next(
                    (
                        i
                        for i, run_el in enumerate(runs)
                        if "Report No" in _run_element_text(run_el)
                    ),
                    None,
                )
                if report_at is not None:
                    label = (
                        f"Report No:  {micro_report}" if micro_report else "Report No:"
                    )
                    _collapse_paragraph_runs(para, report_at, len(runs), label)
                    report_seen = True
            continue
        if "Report No" in strip and not report_seen:
            report_at = next(
                (
                    i
                    for i, run_el in enumerate(runs)
                    if "Report No" in _run_element_text(run_el)
                ),
                None,
            )
            if report_at is None:
                continue
            label = f"Report No:  {chem_report}" if chem_report else "Report No:"
            _collapse_paragraph_runs(para, report_at, len(runs), label)
            report_seen = True
            continue
        if strip.startswith("Mrs."):
            tab_at = _first_tab_run_index(runs)
            name_end = tab_at if tab_at is not None else len(runs)
            _collapse_paragraph_runs(para, 0, name_end, authorized)
            continue
        if "page 1 of 1" in strip.lower():
            for index, run_el in enumerate(runs):
                run_text = _run_element_text(run_el).lower()
                if "page" in run_text and "of" in run_text:
                    _collapse_paragraph_runs(para, index, index + 1, "1 of 1")
                    break

    end_paras = [
        para
        for para in doc.paragraphs
        if (para.text or "").strip().lower().startswith("end of report")
    ]
    page_paras = [para for para in doc.paragraphs if "1 of 1" in (para.text or "")]
    if len(end_paras) >= 2 and page_paras:
        _insert_page_label_after(end_paras[-1], "1 of 1", page_paras[0])


def _insert_page_label_after(paragraph, label: str, source_paragraph) -> None:
    """Right-aligned page line copied from the reference page-1 paragraph."""
    new_p = OxmlElement("w:p")
    src_ppr = source_paragraph._element.find(qn("w:pPr"))
    if src_ppr is not None:
        new_p.append(deepcopy(src_ppr))
    else:
        p_pr = OxmlElement("w:pPr")
        jc = OxmlElement("w:jc")
        jc.set(qn("w:val"), "right")
        p_pr.append(jc)
        new_p.append(p_pr)
    run = OxmlElement("w:r")
    copied = new_p.find(qn("w:pPr"))
    rpr = copied.find(qn("w:rPr")) if copied is not None else None
    if rpr is not None:
        run.append(deepcopy(rpr))
    text_node = OxmlElement("w:t")
    text_node.text = label
    run.append(text_node)
    new_p.append(run)
    paragraph._element.addnext(new_p)


def _cell_run_properties(cell):
    for para in cell.paragraphs:
        for run_el in _paragraph_run_elements(para):
            rpr = run_el.find(qn("w:rPr"))
            if rpr is not None:
                return deepcopy(rpr)
    return None


def _table_donor_run_properties(table):
    for row in table.rows:
        for cell in row.cells:
            rpr = _cell_run_properties(cell)
            if rpr is not None:
                return rpr
    return None


def _write_cell_keeping_font(cell, text: str, donor_rpr) -> None:
    """Write one paragraph of text using the cell's 10 pt run, or a donor run."""
    text = text or ""
    if not cell.paragraphs:
        cell.text = text
        return
    paragraph = cell.paragraphs[0]
    rpr = None
    runs = _paragraph_run_elements(paragraph)
    if runs:
        found = runs[0].find(qn("w:rPr"))
        if found is not None:
            rpr = deepcopy(found)
    if rpr is None and donor_rpr is not None:
        rpr = deepcopy(donor_rpr)
    for extra in cell.paragraphs:
        for run_el in _paragraph_run_elements(extra):
            extra._element.remove(run_el)
    new_run = OxmlElement("w:r")
    if rpr is not None:
        new_run.append(rpr)
    text_node = OxmlElement("w:t")
    if text[:1].isspace() or (text and text[-1].isspace()):
        text_node.set(_XML_SPACE, "preserve")
    text_node.text = text
    new_run.append(text_node)
    paragraph._element.append(new_run)
    _fit_value_paragraph(paragraph, cell)


def _fit_value_paragraph(paragraph, cell) -> None:
    """Single-line spacing and wrap so the value stays inside the cell."""
    p_pr = paragraph._element.get_or_add_pPr()
    spacing = p_pr.find(qn("w:spacing"))
    if spacing is None:
        spacing = OxmlElement("w:spacing")
        p_pr.append(spacing)
    spacing.set(qn("w:before"), "0")
    spacing.set(qn("w:after"), "0")
    spacing.set(qn("w:line"), "240")
    spacing.set(qn("w:lineRule"), "auto")
    tc_pr = cell._tc.find(qn("w:tcPr"))
    if tc_pr is not None:
        no_wrap = tc_pr.find(qn("w:noWrap"))
        if no_wrap is not None:
            tc_pr.remove(no_wrap)


def _lock_reference_row_heights(table) -> None:
    """Reference height is a minimum so a wrapped line stays inside the border."""
    for row in table.rows:
        tr_pr = row._tr.find(qn("w:trPr"))
        if tr_pr is None:
            continue
        height = tr_pr.find(qn("w:trHeight"))
        if height is None or not (height.get(qn("w:val")) or height.get(qn("w:h"))):
            continue
        height.set(qn("w:hRule"), "atLeast")


def _uses_unified_water_template(template_path) -> bool:
    try:
        return (
            template_path.resolve()
            == WATER_FINAL_REPORT_TEMPLATE_PATH.resolve()
        )
    except OSError:
        return str(template_path) == str(WATER_FINAL_REPORT_TEMPLATE_PATH)


def _result_display(res: TestResultRow) -> str:
    from services.number_format import format_report_number

    val = (res.result_value or "").strip()
    if not val:
        return ""
    formatted = format_report_number(val)
    unit = (res.unit or "").strip()
    if unit and unit not in formatted and unit != "—":
        return f"{formatted} {unit}"
    return formatted


def _default_report_numbers(
    sample: SampleRecord, *, with_logo: bool | None = None
) -> tuple[str, str]:
    logo_flag = default_report_with_logo(sample) if with_logo is None else with_logo
    number = default_test_report_no(sample, with_logo=logo_flag)
    return number, number


def _fill_customer_info_table(
    table,
    sample: SampleRecord,
    header: ProtocolHeader,
    opts: WaterReportFillOptions,
) -> None:
    if len(table.rows) < 9:
        return

    name_addr_parts = [sample.customer_name or ""]
    if (sample.customer_address or "").strip():
        name_addr_parts.append(sample.customer_address.strip())
    name_address = ", ".join(p for p in name_addr_parts if p)

    customer_sample_id = (
        opts.customer_sample_id
        or (sample.parameters or "").strip()
        or DEFAULT_CUSTOMER_SAMPLE_ID
    )
    appearance = opts.sample_appearance or (header.appearance_text or "").strip()
    perf_date = opts.test_performance_date or _fmt_date(header.date_of_analysis)
    testing_at = opts.testing_conducted_at or DEFAULT_TESTING_CONDUCTED_AT

    donor = _table_donor_run_properties(table)
    _write_cell_keeping_font(table.rows[0].cells[1], name_address, donor)
    _write_cell_keeping_font(table.rows[1].cells[1], customer_sample_id, donor)
    _write_cell_keeping_font(
        table.rows[1].cells[3], sample.batch_code or BLANK_FIELD, donor
    )
    _write_cell_keeping_font(
        table.rows[2].cells[1], sample.lab_code or sample.sample_code or "", donor
    )
    from services.samples import coalesce_report_field

    _write_cell_keeping_font(
        table.rows[2].cells[3],
        coalesce_report_field(
            opts.date_of_sampling,
            _fmt_date(getattr(sample, "sampling_date", None)),
            blank=BLANK_FIELD,
        ),
        donor,
    )
    _write_cell_keeping_font(
        table.rows[3].cells[1], _fmt_date(header.sample_received_on), donor
    )
    _write_cell_keeping_font(
        table.rows[3].cells[3],
        coalesce_report_field(
            opts.location_of_sampling,
            getattr(sample, "sampling_location", ""),
            blank=BLANK_FIELD,
        ),
        donor,
    )
    _write_cell_keeping_font(table.rows[4].cells[1], sample.sample_name or "", donor)
    _write_cell_keeping_font(
        table.rows[5].cells[1],
        coalesce_report_field(
            opts.sampling_method,
            getattr(sample, "sampling_method", ""),
            blank=BLANK_FIELD,
        ),
        donor,
    )
    _write_cell_keeping_font(
        table.rows[5].cells[3], opts.sampling_done_by or BLANK_FIELD, donor
    )
    _write_cell_keeping_font(
        table.rows[6].cells[1],
        coalesce_report_field(
            opts.condition_of_sample,
            getattr(sample, "verify_sample_condition", ""),
            blank="",
        ),
        donor,
    )
    _write_cell_keeping_font(table.rows[6].cells[3], perf_date, donor)
    _write_cell_keeping_font(table.rows[7].cells[1], appearance, donor)
    _write_cell_keeping_font(table.rows[7].cells[3], sample.quantity or "", donor)
    _write_cell_keeping_font(table.rows[8].cells[1], testing_at, donor)


def _fill_result_row_template_first(
    table,
    row_idx: int,
    test_key: str,
    by_key: dict[str, TestResultRow],
    limit_overrides: dict[str, WaterReportLimits],
) -> None:
    """Write result + reviewer limit overrides only; preserve name/method cells."""
    if row_idx >= len(table.rows):
        return
    row = table.rows[row_idx]
    if len(row.cells) < 5:
        return
    res = by_key.get(test_key)
    result_text = _result_display(res) if res else ""
    donor = _table_donor_run_properties(table)
    _write_cell_keeping_font(row.cells[2], result_text, donor)
    override = limit_overrides.get(test_key)
    if override:
        if (override.desirable or "").strip():
            _write_cell_keeping_font(row.cells[3], override.desirable.strip(), donor)
        if (override.permissible or "").strip():
            _write_cell_keeping_font(row.cells[4], override.permissible.strip(), donor)


def _fill_result_row(
    table,
    row_idx: int,
    test_key: str,
    by_key: dict[str, TestResultRow],
    limit_overrides: dict[str, WaterReportLimits],
) -> None:
    if row_idx >= len(table.rows):
        return
    row = table.rows[row_idx]
    if len(row.cells) < 6:
        return
    limits = limits_for_key(test_key, limit_overrides)
    res = by_key.get(test_key)
    result_text = _result_display(res) if res else ""
    set_cell_text(row.cells[2], result_text)
    if limits.desirable:
        set_cell_text(row.cells[3], limits.desirable)
    if limits.permissible:
        set_cell_text(row.cells[4], limits.permissible)
    method = method_for_key(test_key)
    if method:
        set_cell_text(row.cells[5], method)


def _fill_chemical_elemental_table_template_first(
    table,
    by_key: dict[str, TestResultRow],
    limit_overrides: dict[str, WaterReportLimits],
) -> None:
    for row_idx, test_key in WATER_REPORT_CHEMICAL_TABLE_ROWS.items():
        _fill_result_row_template_first(
            table, row_idx, test_key, by_key, limit_overrides
        )
    for row_idx, test_key in WATER_REPORT_ELEMENTAL_TABLE_ROWS.items():
        _fill_result_row_template_first(
            table, row_idx, test_key, by_key, limit_overrides
        )


def _fill_chemical_elemental_table(
    table,
    by_key: dict[str, TestResultRow],
    limit_overrides: dict[str, WaterReportLimits],
) -> None:
    for row_idx, test_key in WATER_REPORT_CHEMICAL_TABLE_ROWS.items():
        _fill_result_row(table, row_idx, test_key, by_key, limit_overrides)
    for row_idx, test_key in WATER_REPORT_ELEMENTAL_TABLE_ROWS.items():
        _fill_result_row(table, row_idx, test_key, by_key, limit_overrides)
    if len(table.rows) > 12:
        set_cell_text(table.rows[12].cells[0], WATER_REPORT_REMARK_CHEMICAL)


def _fill_physical_table_template_first(
    table,
    by_key: dict[str, TestResultRow],
    limit_overrides: dict[str, WaterReportLimits],
) -> None:
    for row_idx, test_key in WATER_REPORT_PHYSICAL_TABLE_ROWS.items():
        _fill_result_row_template_first(
            table, row_idx, test_key, by_key, limit_overrides
        )


def _fill_physical_table(
    table,
    by_key: dict[str, TestResultRow],
    limit_overrides: dict[str, WaterReportLimits],
) -> None:
    for row_idx, test_key in WATER_REPORT_PHYSICAL_TABLE_ROWS.items():
        _fill_result_row(table, row_idx, test_key, by_key, limit_overrides)


def _micro_result_display(res: TestResultRow | None) -> str:
    """Present/Absent from water micro protocol observation."""
    if res is None:
        return ""
    val = (res.result_value or "").strip()
    if not val:
        val = str((res.inputs or {}).get("result_obs") or "").strip()
    if not val:
        return ""
    lower = val.lower()
    if lower == "present":
        return "Present"
    if lower == "absent":
        return "Absent"
    return val


def _find_page2_start_index(doc: Document) -> int | None:
    for i, para in enumerate(doc.paragraphs):
        text = (para.text or "").strip().upper()
        if "7.8" in text and ("QSF" in text or "QSP" in text):
            return i
    return None


def _clear_blank_paragraphs(doc: Document, indices: set[int]) -> None:
    for i in indices:
        if i < len(doc.paragraphs):
            set_paragraph_text(doc.paragraphs[i], "")


def _insert_page2_section_break(doc: Document, break_before_index: int) -> None:
    """End section 1 and start section 2 with page numbering restarted at 1."""
    if break_before_index <= 0 or break_before_index >= len(doc.paragraphs):
        return
    break_para = doc.paragraphs[break_before_index - 1]
    p_pr = break_para._element.get_or_add_pPr()
    for existing in list(p_pr.findall(qn("w:sectPr"))):
        p_pr.remove(existing)

    first_section = doc.sections[0]
    sect_pr = OxmlElement("w:sectPr")
    sect_type = OxmlElement("w:type")
    sect_type.set(qn("w:val"), "nextPage")
    sect_pr.append(sect_type)

    pg_sz = first_section._sectPr.find(qn("w:pgSz"))
    if pg_sz is not None:
        sect_pr.append(deepcopy(pg_sz))

    pg_mar = OxmlElement("w:pgMar")
    pg_mar.set(qn("w:top"), _length_twips(Inches(0.15)))
    pg_mar.set(qn("w:right"), _length_twips(first_section.right_margin))
    pg_mar.set(qn("w:bottom"), _length_twips(first_section.bottom_margin))
    pg_mar.set(qn("w:left"), _length_twips(first_section.left_margin))
    pg_mar.set(qn("w:header"), _length_twips(Inches(0.35)))
    pg_mar.set(qn("w:footer"), _length_twips(Inches(0.35)))
    sect_pr.append(pg_mar)

    _debug_log(
        hypothesis_id="A",
        location="test_report_water_docx.py:_insert_page2_section_break",
        message="inline sectPr pgMar twips",
        data={
            "top": pg_mar.get(qn("w:top")),
            "right": pg_mar.get(qn("w:right")),
            "header": pg_mar.get(qn("w:header")),
            "footer": pg_mar.get(qn("w:footer")),
        },
    )

    pg_num = OxmlElement("w:pgNumType")
    pg_num.set(qn("w:start"), "1")
    sect_pr.append(pg_num)

    header_ref = first_section._sectPr.find(qn("w:headerReference"))
    if header_ref is not None:
        sect_pr.append(deepcopy(header_ref))
    footer_ref = first_section._sectPr.find(qn("w:footerReference"))
    if footer_ref is not None:
        sect_pr.append(deepcopy(footer_ref))

    p_pr.append(sect_pr)

    if len(doc.sections) > 1:
        doc.sections[1].footer.is_linked_to_previous = False


def _configure_water_report_sections(doc: Document) -> None:
    """Split into two single-page sections; tighten page-2 header spacing."""
    page2_start = _find_page2_start_index(doc)
    if page2_start is None:
        return

    spacer_indices = {
        page2_start + 1,
        page2_start + 4,
        page2_start + 5,
        page2_start + 9,
        page2_start + 10,
    }
    _clear_blank_paragraphs(doc, spacer_indices)
    _insert_page2_section_break(doc, page2_start)


def _fill_micro_table_template_first(
    table, by_key: dict[str, TestResultRow]
) -> None:
    """Fill micro result column only; template keeps names/limits/method."""
    if len(table.rows) < 4:
        return
    for i, placeholder in enumerate(WATER_MICRO_PLACEHOLDERS):
        row_idx = 2 + i
        if row_idx >= len(table.rows):
            break
        row = table.rows[row_idx]
        if len(row.cells) < 3:
            continue
        protocol_key = WATER_MICRO_PROTOCOL_KEY_MAP.get(
            placeholder.key, placeholder.key
        )
        res = by_key.get(protocol_key)
        donor = _table_donor_run_properties(table)
        _write_cell_keeping_font(row.cells[2], _micro_result_display(res), donor)


def _fill_micro_table(table, by_key: dict[str, TestResultRow]) -> None:
    """Fill microbiological rows from water protocol observation results."""
    if len(table.rows) < 4:
        return
    for i, placeholder in enumerate(WATER_MICRO_PLACEHOLDERS):
        row_idx = 2 + i
        if row_idx >= len(table.rows):
            break
        row = table.rows[row_idx]
        if len(row.cells) < 6:
            continue
        protocol_key = WATER_MICRO_PROTOCOL_KEY_MAP.get(placeholder.key, placeholder.key)
        res = by_key.get(protocol_key)
        set_cell_text(row.cells[0], placeholder.sr_no)
        set_cell_text(row.cells[1], placeholder.name)
        set_cell_text(row.cells[2], _micro_result_display(res))
        set_cell_text(row.cells[3], placeholder.desirable)
        if placeholder.permissible:
            set_cell_text(row.cells[4], placeholder.permissible)
        set_cell_text(row.cells[5], placeholder.method)
    if len(table.rows) > 4:
        set_cell_text(table.rows[4].cells[0], WATER_REPORT_REMARK_MICRO)


def _fill_header_paragraphs_template_first(
    doc: Document, opts: WaterReportFillOptions, *, with_logo: bool
) -> None:
    report_date = _fmt_date(opts.report_date) if opts.report_date else ""
    ulr = (opts.ulr_no or "").strip()
    chem_report = (opts.report_no_chemical or "").strip()
    micro_report = (opts.report_no_micro or "").strip()
    page1_date_done = False
    page1_report_done = False

    for para in doc.paragraphs:
        text = para.text or ""
        strip = text.strip()
        if strip.startswith("ULR No"):
            if with_logo and ulr:
                set_paragraph_text(para, f"ULR No: {ulr}")
            elif not with_logo:
                set_paragraph_text(para, "")
            continue
        if "page 1 of 1" in strip.lower():
            set_paragraph_text(para, report_page_label(with_logo=with_logo))
            continue
        if "Date:" in strip and "Report No" in strip:
            date_part = f"Date: {report_date}" if report_date else "Date:"
            report_part = (
                f"Report No: {micro_report}" if micro_report else "Report No:"
            )
            set_paragraph_text(
                para,
                f"{date_part}\t\t\t\t                       {report_part}",
            )
            continue
        if strip.startswith("Date:") and not page1_date_done:
            set_paragraph_text(
                para, f"Date: {report_date}" if report_date else "Date:"
            )
            page1_date_done = True
            continue
        if "Report No" in strip and not page1_report_done:
            set_paragraph_text(
                para,
                f"Report No:  {chem_report}" if chem_report else "Report No:",
            )
            page1_report_done = True


def _fill_header_paragraphs(
    doc: Document, opts: WaterReportFillOptions, *, with_logo: bool
) -> None:
    report_date = _fmt_date(opts.report_date) if opts.report_date else ""
    ulr = (opts.ulr_no or "").strip()
    chem_report = (opts.report_no_chemical or "").strip()
    micro_report = (opts.report_no_micro or "").strip()

    for i, para in enumerate(doc.paragraphs):
        text = (para.text or "").strip()
        if i == 0 and text.startswith("ULR No:"):
            if with_logo:
                set_paragraph_text(
                    para, f"ULR No: {ulr}" if ulr else "ULR No:"
                )
            else:
                set_paragraph_text(para, "")
        elif "Page 1 of 1" in text or "page 1 of 1" in text.lower():
            set_paragraph_text(para, report_page_label(with_logo=with_logo))
        elif i == 2 and text.startswith("Date:"):
            set_paragraph_text(para, f"Date: {report_date}" if report_date else "Date:")
        elif i == 3 and "Report No:" in text:
            set_paragraph_text(
                para,
                f"Report No:  {chem_report}" if chem_report else "Report No:",
            )
        elif i == 29 and "Report No:" in text:
            date_part = f"Date: {report_date}" if report_date else "Date:"
            report_part = f"Report No: {micro_report}" if micro_report else "Report No:"
            set_paragraph_text(para, f"{date_part}\t\t\t\t                       {report_part}")


_CUSTOMER_LABELS = {
    "customer name & address": "name_address",
    "customer sample id": "customer_sample_id",
    "batch no": "batch_no",
    "lab code": "lab_code",
    "date of sample receipt": "date_of_receipt",
    "sample name": "sample_name",
    "sample drawn by": "sample_drawn_by",
    "condition of sample": "condition",
    "test performance date": "performance_date",
    "tests processed": "tests_processed",
    "sample appearance": "appearance",
    "sample quantity": "quantity",
    "date of sampling": "date_of_sampling",
    "sampling done lab": "sampling_done_lab",
    "location of sampling": "location",
    "sampling method": "sampling_method",
    "testing conducted at": "testing_at",
}

_MICRO_RESULT_KEYS = frozenset({"water_total_coliform", "water_e_coli"})


def _norm_label(text: str) -> str:
    return " ".join((text or "").replace("\n", " ").split()).casefold().rstrip(".")


def _run_is_yellow(run) -> bool:
    r_pr = run._element.find(qn("w:rPr"))
    if r_pr is None:
        return False
    highlight = r_pr.find(qn("w:highlight"))
    if highlight is None:
        return False
    val = (highlight.get(qn("w:val")) or highlight.get("val") or "").lower()
    return val == "yellow"


def _clear_highlight_container(container) -> None:
    if container is None:
        return
    highlight = container.find(qn("w:highlight"))
    if highlight is None:
        return
    val = (highlight.get(qn("w:val")) or highlight.get("val") or "").lower()
    if val == "yellow":
        container.remove(highlight)


def _clear_yellow_mark(run) -> None:
    _clear_highlight_container(run._element.find(qn("w:rPr")))


def _clear_paragraph_yellow(paragraph) -> None:
    """Drop yellow from the paragraph mark and from each run."""
    p_pr = paragraph._element.find(qn("w:pPr"))
    if p_pr is not None:
        _clear_highlight_container(p_pr)
        _clear_highlight_container(p_pr.find(qn("w:rPr")))
    for run in paragraph.runs:
        _clear_yellow_mark(run)


def _clear_run_content(run) -> None:
    run_el = run._element
    for child in list(run_el):
        if child.tag != qn("w:rPr"):
            run_el.remove(child)


def _set_run_text(run, text: str) -> None:
    text = text or ""
    _clear_run_content(run)
    text_node = OxmlElement("w:t")
    if text[:1].isspace() or (text and text[-1].isspace()):
        text_node.set(_XML_SPACE, "preserve")
    text_node.text = text
    run._element.append(text_node)


def _set_run_tab(run) -> None:
    _clear_run_content(run)
    run._element.append(OxmlElement("w:tab"))


def _yellow_groups(paragraph) -> list[list]:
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


def _replace_yellow_group(group: list, value: str) -> None:
    if not group:
        return
    _set_run_text(group[0], value)
    _clear_yellow_mark(group[0])
    for run in group[1:]:
        _set_run_text(run, "")
        _clear_yellow_mark(run)


def _cell_yellow_groups(cell) -> list[list]:
    groups: list[list] = []
    for paragraph in cell.paragraphs:
        groups.extend(_yellow_groups(paragraph))
    return groups


def _replace_cell_yellow(cell, value: str) -> bool:
    groups = _cell_yellow_groups(cell)
    if not groups:
        return False
    _replace_yellow_group(groups[0], value)
    for group in groups[1:]:
        _replace_yellow_group(group, "")
    _clear_cell_yellow(cell)
    return True


def _clear_cell_yellow(cell) -> None:
    for paragraph in cell.paragraphs:
        _clear_paragraph_yellow(paragraph)


def _non_yellow_text(paragraph) -> str:
    return "".join((run.text or "") for run in paragraph.runs if not _run_is_yellow(run))


def _blank_paragraph_runs(paragraph) -> None:
    for run in paragraph.runs:
        if run.text:
            _set_run_text(run, "")
        _clear_yellow_mark(run)


def _report_number_text(group: list, number: str) -> str:
    existing = "".join(run.text or "" for run in group)
    number = (number or "").strip()
    if not number:
        return ""
    if existing.lstrip().startswith(":"):
        return f":  {number}"
    return number


def _content_width_twips(doc: Document) -> int:
    section = doc.sections[0]
    return (
        int(section.page_width.twips)
        - int(section.left_margin.twips)
        - int(section.right_margin.twips)
    )


def _set_right_tab(paragraph, pos_twips: int) -> None:
    p_pr = paragraph._element.get_or_add_pPr()
    tabs = p_pr.find(qn("w:tabs"))
    if tabs is None:
        tabs = OxmlElement("w:tabs")
        p_pr.append(tabs)
    else:
        for child in list(tabs):
            tabs.remove(child)
    tab = OxmlElement("w:tab")
    tab.set(qn("w:val"), "right")
    tab.set(qn("w:pos"), str(max(pos_twips, 0)))
    tabs.append(tab)


def _pin_report_no_on_date_line(paragraph, doc: Document) -> None:
    """Keep Report No on the date line when the number is longer than the placeholder."""
    runs = list(paragraph.runs)
    date_idx = None
    label_idx = None
    for index, run in enumerate(runs):
        text = run.text or ""
        if date_idx is None and "Date:" in text:
            date_idx = index
        if "Report No" in text:
            label_idx = index
            break
    if date_idx is None or label_idx is None or label_idx <= date_idx:
        return
    value_idx = date_idx
    if (runs[date_idx].text or "").strip() in {"Date:", "Date"} and date_idx + 1 < label_idx:
        value_idx = date_idx + 1
    spacer_start = value_idx + 1
    if spacer_start < label_idx:
        _set_run_tab(runs[spacer_start])
        for run in runs[spacer_start + 1 : label_idx]:
            _clear_run_content(run)
    _set_right_tab(paragraph, _content_width_twips(doc))


def _sample_drawn_by(sample: SampleRecord) -> str:
    """Reception Sample Drawn By choice."""
    from services.sampling_labels import report_sample_drawn_by

    return report_sample_drawn_by(
        getattr(sample, "sample_drawn_by", ""),
        sample.sampling_by_lab,
    )


def _sampling_done_by_lab(sample: SampleRecord) -> str:
    from services.sampling_labels import report_sampling_done_by

    return report_sampling_done_by(sample.sampling_by_lab)


def _strip_yellow_highlights(doc: Document) -> None:
    """Drop yellow placeholder highlighting, including the footer disclaimer."""
    roots = [doc.element]
    for section in doc.sections:
        for name in (
            "header",
            "footer",
            "first_page_header",
            "first_page_footer",
            "even_page_header",
            "even_page_footer",
        ):
            part = getattr(section, name, None)
            element = getattr(part, "_element", None)
            if element is not None:
                roots.append(element)
    for root in roots:
        for highlight in list(root.findall(".//" + qn("w:highlight"))):
            val = (highlight.get(qn("w:val")) or highlight.get("val") or "").lower()
            if val != "yellow":
                continue
            parent = highlight.getparent()
            if parent is not None:
                parent.remove(highlight)


_SECTION_BANNER_LABELS = frozenset(
    {"chemical test", "physical test", "microbiological test"}
)


def _test_key_for_name(name: str) -> str | None:
    text = _norm_label(name).replace("°", "")
    if text in _SECTION_BANNER_LABELS:
        return None
    if text == "ph" or text.startswith("ph ") or text.startswith("ph at"):
        return "ph"
    if "dissolved" in text or "(tds)" in text or text.startswith("tds"):
        return "tds"
    if "chloride" in text:
        return "chlorides"
    if "alkalinity" in text:
        return "total_alkalinity"
    if "conductivity" in text:
        return "conductivity"
    if "hardness" in text:
        return "total_hardness"
    if "calcium" in text:
        return "calcium_ca"
    if "magnesium" in text:
        return "magnesium"
    if text.startswith("odor") or text.startswith("odour"):
        return "odor"
    if "turbidity" in text:
        return "turbidity"
    if "coli form" in text or "coliform" in text:
        return "water_total_coliform"
    if "escherichia" in text or "e. coli" in text or "e.coli" in text:
        return "water_e_coli"
    return None


def _fill_blank_header_lines(
    doc: Document,
    opts: WaterReportFillOptions,
    *,
    with_logo: bool,
) -> None:
    """Replace yellow header values. Leave labels, spacing, and Checked by."""
    report_date = _fmt_date(opts.report_date) if opts.report_date else ""
    ulr = (opts.ulr_no or "").strip()
    chem_report = (opts.report_no_chemical or "").strip()
    micro_report = (opts.report_no_micro or "").strip()
    authorized = (opts.authorized_signatory or "").strip()
    role = (opts.authorized_signatory_role or "").strip()
    report_slot = 0

    for paragraph in doc.paragraphs:
        text = paragraph.text or ""
        groups = _yellow_groups(paragraph)
        touched = False
        if text.strip().startswith("ULR No"):
            if not with_logo:
                _blank_paragraph_runs(paragraph)
            elif groups:
                _replace_yellow_group(groups[0], ulr)
                for extra in groups[1:]:
                    _replace_yellow_group(extra, "")
            touched = True
        elif "Date:" in text and groups:
            _replace_yellow_group(groups[0], report_date)
            if "Report No" in text:
                number = chem_report if report_slot == 0 else micro_report
                report_slot += 1
                if len(groups) > 1:
                    _replace_yellow_group(
                        groups[-1], _report_number_text(groups[-1], number)
                    )
                _pin_report_no_on_date_line(paragraph, doc)
            touched = True
        elif "Checked by:" in text and groups:
            _replace_yellow_group(groups[0], authorized)
            for extra in groups[1:]:
                _replace_yellow_group(extra, "")
            touched = True
        elif groups and not _non_yellow_text(paragraph).strip():
            _replace_yellow_group(groups[0], role)
            for extra in groups[1:]:
                _replace_yellow_group(extra, "")
            touched = True
        if touched:
            _clear_paragraph_yellow(paragraph)


def _customer_field_values(
    sample: SampleRecord,
    header: ProtocolHeader,
    opts: WaterReportFillOptions,
) -> dict[str, str]:
    from services.samples import coalesce_report_field

    name_addr_parts = [sample.customer_name or ""]
    if (sample.customer_address or "").strip():
        name_addr_parts.append(sample.customer_address.strip())
    customer_sample_id = (
        opts.customer_sample_id
        or (sample.parameters or "").strip()
        or DEFAULT_CUSTOMER_SAMPLE_ID
    )
    appearance = opts.sample_appearance or (header.appearance_text or "").strip()
    perf_date = opts.test_performance_date or _fmt_date(header.date_of_analysis)
    testing_at = opts.testing_conducted_at or DEFAULT_TESTING_CONDUCTED_AT
    from services.test_report_pdf import _default_tests_processed

    tests_processed = (opts.tests_processed or "").strip() or _default_tests_processed(
        sample, is_water=True
    )
    return {
        "name_address": ", ".join(part for part in name_addr_parts if part),
        "customer_sample_id": customer_sample_id,
        "batch_no": sample.batch_code or BLANK_FIELD,
        "lab_code": sample.lab_code or sample.sample_code or "",
        "date_of_receipt": _fmt_date(header.sample_received_on),
        "sample_name": sample.sample_name or "",
        "sample_drawn_by": _sample_drawn_by(sample),
        "condition": coalesce_report_field(
            opts.condition_of_sample,
            getattr(sample, "verify_sample_condition", ""),
            blank="",
        ),
        "performance_date": perf_date,
        "appearance": appearance,
        "quantity": sample.quantity or "",
        "date_of_sampling": coalesce_report_field(
            opts.date_of_sampling,
            _fmt_date(getattr(sample, "sampling_date", None)),
            blank=BLANK_FIELD,
        ),
        "sampling_done_lab": _sampling_done_by_lab(sample),
        "location": coalesce_report_field(
            opts.location_of_sampling,
            getattr(sample, "sampling_location", ""),
            blank=BLANK_FIELD,
        ),
        "sampling_method": coalesce_report_field(
            opts.sampling_method,
            getattr(sample, "sampling_method", ""),
            blank=BLANK_FIELD,
        ),
        "testing_at": testing_at,
        "tests_processed": tests_processed,
    }


def _write_labeled_value(cell, value: str, donor) -> None:
    """Yellow cells are replaced. Empty unmarked cells are filled when a value exists."""
    if _replace_cell_yellow(cell, value or ""):
        return
    if not (cell.text or "").strip() and (value or "").strip():
        _write_cell_keeping_font(cell, value, donor)


def _distinct_cells(row) -> list:
    cells = []
    seen: set[int] = set()
    for cell in row.cells:
        marker = id(cell._tc)
        if marker in seen:
            continue
        seen.add(marker)
        cells.append(cell)
    return cells


def _is_customer_table(table) -> bool:
    for row in table.rows[:2]:
        for cell in _distinct_cells(row):
            if "customer name" in _norm_label(cell.text):
                return True
    return False


def _fill_blank_customer_table(
    table,
    sample: SampleRecord,
    header: ProtocolHeader,
    opts: WaterReportFillOptions,
) -> None:
    values = _customer_field_values(sample, header, opts)
    insert_label_row_before(
        table,
        "Sample Appearance",
        "Tests processed",
        values.get("tests_processed") or "",
    )
    donor = _table_donor_run_properties(table)
    for row in table.rows:
        cells = _distinct_cells(row)
        index = 0
        while index < len(cells) - 1:
            field = _CUSTOMER_LABELS.get(_norm_label(cells[index].text))
            if field is None:
                index += 1
                continue
            _write_labeled_value(cells[index + 1], values.get(field, ""), donor)
            index += 2


def _put_limit_cell(cell, value: str, donor) -> None:
    if not _replace_cell_yellow(cell, value):
        _write_cell_keeping_font(cell, value, donor)


def _fill_blank_result_table(
    table,
    by_key: dict[str, TestResultRow],
    full_by_key: dict[str, TestResultRow],
    limit_overrides: dict[str, WaterReportLimits],
) -> None:
    donor = _table_donor_run_properties(table)
    for row in table.rows:
        cells = row.cells
        if not cells:
            continue
        if _norm_label(cells[0].text).startswith("remark"):
            for cell in _distinct_cells(row):
                _clear_cell_yellow(cell)
            continue
        if len(cells) < 3:
            continue
        if _norm_label(cells[0].text) in _SECTION_BANNER_LABELS:
            continue
        key = _test_key_for_name(cells[1].text)
        if not key:
            continue
        source = full_by_key if key in _MICRO_RESULT_KEYS else by_key
        saved = source.get(key)
        if key in _MICRO_RESULT_KEYS:
            result_text = _micro_result_display(saved)
        else:
            result_text = _result_display(saved) if saved else ""
        if not _replace_cell_yellow(cells[2], result_text):
            _write_cell_keeping_font(cells[2], result_text, donor)
        override = limit_overrides.get(key)
        desirable = (override.desirable or "").strip() if override else ""
        permissible = (override.permissible or "").strip() if override else ""
        limit_cells = []
        if len(cells) > 3:
            limit_cells.append(cells[3])
        if len(cells) > 4 and cells[4]._tc is not cells[3]._tc:
            limit_cells.append(cells[4])
        if len(limit_cells) == 1:
            if desirable or permissible:
                _put_limit_cell(limit_cells[0], desirable or permissible, donor)
            else:
                _clear_cell_yellow(limit_cells[0])
            continue
        if not limit_cells:
            continue
        if desirable:
            _put_limit_cell(limit_cells[0], desirable, donor)
        else:
            _clear_cell_yellow(limit_cells[0])
        if len(limit_cells) > 1:
            if permissible:
                _put_limit_cell(limit_cells[1], permissible, donor)
            else:
                _clear_cell_yellow(limit_cells[1])


def _fill_blank_water_report(
    doc: Document,
    sample: SampleRecord,
    header: ProtocolHeader,
    opts: WaterReportFillOptions,
    by_key: dict[str, TestResultRow],
    full_by_key: dict[str, TestResultRow],
    *,
    with_logo: bool,
) -> None:
    _fill_blank_header_lines(doc, opts, with_logo=with_logo)
    for table in doc.tables:
        if _is_customer_table(table):
            _fill_blank_customer_table(table, sample, header, opts)
        else:
            _fill_blank_result_table(
                table, by_key, full_by_key, opts.limit_overrides
            )


def fill_water_test_report_docx_bytes(
    sample: SampleRecord,
    header: ProtocolHeader,
    results: list[TestResultRow],
    opts: Optional[WaterReportFillOptions] = None,
    *,
    test_key_filter: Optional[set[str]] = None,
    with_logo: bool | None = None,
) -> bytes:
    """Produce a filled water test report .docx."""
    fill_opts = opts or WaterReportFillOptions()
    by_key = {r.test_key: r for r in results}
    full_by_key = dict(by_key)
    if test_key_filter is not None:
        by_key = {k: v for k, v in by_key.items() if k in test_key_filter}
    logo_flag = default_report_with_logo(sample) if with_logo is None else with_logo
    template_path = water_final_report_template_path()
    if not template_path.exists():
        raise FileNotFoundError(
            "Water final report reference required: "
            f"{template_path}"
        )

    if not fill_opts.report_no_chemical or not fill_opts.report_no_micro:
        default_chem, default_micro = _default_report_numbers(
            sample, with_logo=logo_flag
        )
        if not fill_opts.report_no_chemical:
            fill_opts.report_no_chemical = default_chem
        if not fill_opts.report_no_micro:
            fill_opts.report_no_micro = default_micro

    if not fill_opts.report_date:
        fill_opts.report_date = header.date_of_analysis or date.today()

    if not fill_opts.sample_appearance:
        fill_opts.sample_appearance = (header.appearance_text or "").strip()

    doc = load_template(template_path)
    _fill_blank_water_report(
        doc,
        sample,
        header,
        fill_opts,
        by_key,
        full_by_key,
        with_logo=logo_flag,
    )

    for table in doc.tables[:5]:
        _lock_reference_row_heights(table)

    finalize_docx_document(doc, set_qsf=False)
    _strip_yellow_highlights(doc)

    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def suggest_water_test_report_filename(
    sample: SampleRecord,
    *,
    extension: str = "docx",
) -> str:
    safe = "".join(
        ch if ch.isalnum() or ch in "-_" else "_"
        for ch in (sample.sample_name or sample.sample_code or "sample")
    )
    ext = extension.lstrip(".")
    return f"TestReport_{safe}_{sample.sample_code}.{ext}"


def generate_water_test_report_pdf_bytes(
    sample: SampleRecord,
    header: ProtocolHeader,
    results: list[TestResultRow],
    opts: Optional[WaterReportFillOptions] = None,
    *,
    included_test_keys: Optional[set[str]] = None,
) -> tuple[bytes, bytes | None]:
    """
    Returns (docx_bytes, pdf_bytes_or_none).
    PDF is None when Word / LibreOffice conversion is unavailable.
    """
    fmt = normalize_report_format(sample.report_format)
    if fmt == REPORT_FORMAT_BOTH:
        parts: list[bytes] = []
        logo_flags: list[bool] = []
        base_opts = opts or WaterReportFillOptions()
        logo_keys = restrict_report_keys(logo_test_keys(sample), included_test_keys)
        no_logo_keys = restrict_report_keys(
            no_logo_test_keys(sample), included_test_keys
        )
        if logo_keys:
            num = (
                (base_opts.report_no_chemical or "").strip()
                or default_test_report_no(sample, with_logo=True)
            )
            logo_opts = replace(
                base_opts, report_no_chemical=num, report_no_micro=num
            )
            parts.append(
                fill_water_test_report_docx_bytes(
                    sample,
                    header,
                    results,
                    opts=logo_opts,
                    test_key_filter=logo_keys,
                    with_logo=True,
                )
            )
            logo_flags.append(True)
        if no_logo_keys:
            num = default_test_report_no(sample, with_logo=False)
            nologo_opts = replace(
                base_opts, report_no_chemical=num, report_no_micro=num
            )
            parts.append(
                fill_water_test_report_docx_bytes(
                    sample,
                    header,
                    results,
                    opts=nologo_opts,
                    test_key_filter=no_logo_keys,
                    with_logo=False,
                )
            )
            logo_flags.append(False)
        if parts:
            docx_bytes = combine_docx_bytes(
                parts,
                with_logo_per_section=logo_flags,
                static_one_of_one=True,
            )
        else:
            empty_filter = set() if included_test_keys is not None else None
            docx_bytes = fill_water_test_report_docx_bytes(
                sample, header, results, opts=opts, test_key_filter=empty_filter
            )
    else:
        single_filter = None
        if included_test_keys is not None:
            single_filter = restrict_report_keys(
                set(water_report_keys(sample)), included_test_keys
            )
        docx_bytes = fill_water_test_report_docx_bytes(
            sample, header, results, opts=opts, test_key_filter=single_filter
        )
    pdf_bytes = try_convert_docx_to_pdf(docx_bytes)
    return docx_bytes, pdf_bytes


def build_water_report_limit_rows(
    sample: SampleRecord,
    results: list[TestResultRow],
    limit_overrides: Optional[dict[str, WaterReportLimits]] = None,
) -> list[dict[str, str]]:
    """Preview rows for Reviewer spec editor (Desirable / Permissible columns)."""
    by_key = {r.test_key: r for r in results}
    overrides = limit_overrides or {}
    rows: list[dict[str, str]] = []
    for key in water_report_keys(sample):
        limits = limits_for_key(key, overrides)
        res = by_key.get(key)
        result_val = _result_display(res) if res else ""
        rows.append(
            {
                "Test": key,
                "Result": result_val,
                "Desirable Limit": limits.desirable,
                "Permissible limit": limits.permissible,
                "Method": method_for_key(key),
            }
        )
    return rows
