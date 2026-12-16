"""
services/test_report_micro_docx.py
----------------------------------
Fill the micro final report from reference/Micro reference customised.docx.

Only yellow-highlighted runs are replaced. Labels, signatures, disclaimer,
header, and footer stay as they are in that Word file.
"""

from __future__ import annotations

import io
import logging
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Optional

from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from services.document_templates import (
    MICRO_FINAL_REPORT_TEMPLATE_PATH,
    final_report_template_path,
)
from services.docx_layout import (
    combine_docx_bytes,
    compact_single_page_document,
    delete_table_rows_range,
    duplicate_table_row,
    fill_report_signature_block,
    finalize_docx_document,
    load_template,
    read_table_grid_column_widths,
    replace_table_grid_columns,
    set_cell_text,
    FinalReportFooterSpec,
    set_report_footer,
    set_table_tbl_w,
    try_apply_unified_final_report_header_footer,
)
from services.docx_to_pdf import try_convert_docx_to_pdf
from services.micro_report_catalog import (
    MICRO_DISCLAIMER_LINES,
    micro_report_key_for_name,
    micro_report_keys_ordered,
    spec_for_key,
)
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
)

logger = logging.getLogger(__name__)

BLANK_FIELD = "--"
_YELLOW = "yellow"
_META_FIELDS = {
    "customer name & address": "customer_name_address",
    "customer sample id": "customer_sample_id",
    "batch no": "batch_no",
    "lab code": "lab_code",
    "date of sample receipt": "date_of_receipt",
    "sample name": "sample_name",
    "sample drawn by": "sample_drawn_by",
    "condition of sample": "condition",
    "test performance date": "performance_date",
    "tests processed": "tests_processed",
    "sample quantity": "quantity",
    "appearance": "appearance",
    "date of sampling": "date_of_sampling",
    "sampling done by": "sampling_done_by",
    "sampling method": "sampling_method",
}


@dataclass
class MicroReportFillOptions:
    """Reviewer-editable fields for micro final report."""

    report_no: str = ""
    report_date: Optional[date] = None
    condition_of_sample: str = ""
    customer_sample_id: str = ""
    date_of_sampling: str = BLANK_FIELD
    location_of_sampling: str = BLANK_FIELD
    sampling_method: str = BLANK_FIELD
    sample_appearance: str = ""
    test_performance_date: str = ""
    tests_processed: str = ""
    customer_request: str = ""
    generated_by: str = ""
    generated_at: str = ""
    authorized_signatory: str = ""
    checked_by: str = ""
    authorized_signatory_role: str = ""
    checked_by_role: str = ""
    limits_by_test_key: dict[str, str] = field(default_factory=dict)
    method_by_test_key: dict[str, str] = field(default_factory=dict)


def _uses_unified_micro_template(template_path) -> bool:
    try:
        return (
            template_path.resolve()
            == MICRO_FINAL_REPORT_TEMPLATE_PATH.resolve()
        )
    except OSError:
        return str(template_path) == str(MICRO_FINAL_REPORT_TEMPLATE_PATH)


def _fmt_date(d: Optional[date]) -> str:
    if d is None:
        return ""
    return d.strftime("%d/%m/%Y")


def _sampling_done_by_lab(sample: SampleRecord) -> str:
    from services.sampling_labels import report_sampling_done_by

    return report_sampling_done_by(sample.sampling_by_lab)


def _sample_drawn_by(sample: SampleRecord) -> str:
    from services.sampling_labels import report_sample_drawn_by

    return report_sample_drawn_by(
        getattr(sample, "sample_drawn_by", ""),
        sample.sampling_by_lab,
    )


def _default_report_no(sample: SampleRecord, *, with_logo: bool | None = None) -> str:
    logo_flag = default_report_with_logo(sample) if with_logo is None else with_logo
    return default_test_report_no(sample, with_logo=logo_flag)


def _lock_table_grid(table, ref_widths: list[int]) -> None:
    if not ref_widths:
        return
    replace_table_grid_columns(table, ref_widths)
    set_table_tbl_w(table, sum(ref_widths))


def _set_labeled_cell_value(cell, prefix: str, value: str) -> None:
    """Update a label: value cell while keeping a single paragraph style."""
    prefix = (prefix or "").strip()
    val = (value or "").strip()
    if prefix.endswith(":"):
        set_cell_text(cell, f"{prefix} {val}".strip())
    else:
        set_cell_text(cell, f"{prefix}: {val}".strip())


def _metadata_value_rows(
    sample: SampleRecord,
    header: ProtocolHeader,
    opts: MicroReportFillOptions,
) -> list[tuple[str, str] | tuple[str, str, str, str]]:
    name_addr_parts = [sample.customer_name or ""]
    if (sample.customer_address or "").strip():
        name_addr_parts.append(sample.customer_address.strip())
    name_address = "\n".join(p for p in name_addr_parts if p) or "----"

    from services.reviewer_report_defaults import default_customer_sample_id_for_report
    from services.test_report_pdf import DEFAULT_TESTS_PROCESSED

    customer_sample_id = (
        (opts.customer_sample_id or "").strip()
        or default_customer_sample_id_for_report(sample)
        or BLANK_FIELD
    )
    from services.samples import coalesce_report_field

    appearance = opts.sample_appearance or (header.appearance_text or "").strip()
    perf_date = opts.test_performance_date
    if not perf_date:
        recv = _fmt_date(header.sample_received_on)
        analysis = _fmt_date(header.date_of_analysis)
        if recv and analysis and recv != analysis:
            perf_date = f"{recv} – {analysis}"
        else:
            perf_date = analysis or recv

    return [
        ("Customer Name & Address", name_address),
        ("Customer Sample ID", customer_sample_id),
        (
            "Lab Code",
            sample.lab_code or sample.sample_code or "",
            "Date of Sample Receipt",
            _fmt_date(header.sample_received_on),
        ),
        ("Sample Name", sample.sample_name or "", "Sample Drawn By", _sample_drawn_by(sample)),
        (
            "Condition of Sample",
            coalesce_report_field(
                opts.condition_of_sample,
                getattr(sample, "verify_sample_condition", ""),
                blank="",
            ),
            "Test Performance Date",
            perf_date,
        ),
        (
            "Tests processed",
            (opts.tests_processed or "").strip() or DEFAULT_TESTS_PROCESSED,
            "",
            "",
        ),
        ("Appearance", appearance, "Sample Quantity", sample.quantity or ""),
        (
            "Date of Sampling",
            coalesce_report_field(
                opts.date_of_sampling,
                _fmt_date(getattr(sample, "sampling_date", None)),
                blank=BLANK_FIELD,
            ),
            "Sampling Done by Laboratory",
            _sampling_done_by_lab(sample),
        ),
        (
            "Location of Sampling",
            coalesce_report_field(
                opts.location_of_sampling,
                getattr(sample, "sampling_location", ""),
                blank=BLANK_FIELD,
            ),
            "Sampling Method",
            coalesce_report_field(
                opts.sampling_method,
                getattr(sample, "sampling_method", ""),
                blank=BLANK_FIELD,
            ),
        ),
    ]


def _fill_metadata_table_value_only(
    table,
    sample: SampleRecord,
    header: ProtocolHeader,
    opts: MicroReportFillOptions,
) -> None:
    """Write metadata values only; template keeps label cells and merges."""
    rows_data = _metadata_value_rows(sample, header, opts)
    for i, row_data in enumerate(rows_data):
        if i >= len(table.rows):
            break
        row = table.rows[i]
        if len(row_data) == 2:
            _label, value = row_data
            if len(row.cells) > 1:
                set_cell_text(row.cells[1], value)
        elif len(row.cells) >= 4:
            _l1, v1, l2, v2 = row_data
            set_cell_text(row.cells[1], v1)
            if l2:
                set_cell_text(row.cells[3], v2)


def _fill_date_report_row_value_only(table0, opts: MicroReportFillOptions) -> None:
    row = table0.rows[0]
    if len(row.cells) >= 1:
        _set_labeled_cell_value(row.cells[0], "Date:", _fmt_date(opts.report_date))
    if len(row.cells) >= 2:
        _set_labeled_cell_value(row.cells[1], "Report No:", opts.report_no or "")


def _result_display(res: Optional[TestResultRow]) -> str:
    from services.number_format import format_report_number
    from services.protocols.test_catalog import normalize_micro_result_text

    if res is None:
        return ""
    val = normalize_micro_result_text((res.result_value or "").strip())
    if not val:
        return ""
    formatted = format_report_number(val)
    unit = (res.unit or "").strip()
    if unit and unit.lower() not in formatted.lower():
        return f"{formatted} {unit}".strip()
    return formatted


def _fill_metadata_table(
    table,
    sample: SampleRecord,
    header: ProtocolHeader,
    opts: MicroReportFillOptions,
) -> None:
    rows_data = _metadata_value_rows(sample, header, opts)
    while len(table.rows) < len(rows_data):
        duplicate_table_row(table, max(0, len(table.rows) - 1))
    for i, row_data in enumerate(rows_data):
        row = table.rows[i]
        if len(row_data) == 2:
            set_cell_text(row.cells[0], row_data[0])
            set_cell_text(row.cells[1], row_data[1])
            set_cell_text(row.cells[2], "")
            set_cell_text(row.cells[3], "")
        else:
            set_cell_text(row.cells[0], row_data[0])
            set_cell_text(row.cells[1], row_data[1])
            set_cell_text(row.cells[2], row_data[2])
            set_cell_text(row.cells[3], row_data[3])


def _fill_results_table_legacy(
    results_table,
    *,
    keys: list[str],
    by_key: dict[str, TestResultRow],
    opts: MicroReportFillOptions,
) -> None:
    n_keys = len(keys)
    for idx, key in enumerate(keys):
        row_idx = idx + 2
        if row_idx >= len(results_table.rows):
            break
        spec = spec_for_key(key)
        row = results_table.rows[row_idx]
        set_cell_text(row.cells[0], spec.sr_no or str(idx + 1))
        set_cell_text(row.cells[1], spec.name)
        set_cell_text(row.cells[2], _result_display(by_key.get(key)))
        limits = opts.limits_by_test_key.get(key)
        method = opts.method_by_test_key.get(key)
        set_cell_text(row.cells[3], limits if limits is not None else spec.limits)
        set_cell_text(row.cells[4], method if method is not None else spec.method)

    delete_table_rows_range(results_table, 2 + n_keys, len(results_table.rows))


def _is_micro_results_banner_row(row) -> bool:
    if len(row.cells) < 2:
        return False
    name = (row.cells[1].text or "").strip().lower()
    return "microbiological test" in name and micro_report_key_for_name(name) is None


def _fill_results_table_template_first(
    results_table,
    *,
    keys_to_keep: set[str],
    by_key: dict[str, TestResultRow],
    opts: MicroReportFillOptions,
) -> None:
    """Fill Result + reviewer Limits/Method; drop rows the analyst skipped."""
    from services.protocol_store import result_is_skipped

    if len(results_table.rows) < 3:
        return

    to_drop = []
    for row_idx in range(2, len(results_table.rows)):
        row = results_table.rows[row_idx]
        if len(row.cells) < 5:
            continue
        if _is_micro_results_banner_row(row):
            continue
        name = (row.cells[1].text or "").strip()
        test_key = micro_report_key_for_name(name)
        if test_key is None:
            continue

        saved = by_key.get(test_key)
        if result_is_skipped(saved):
            to_drop.append(row._tr)
            continue
        if test_key in keys_to_keep:
            set_cell_text(row.cells[2], _result_display(saved))
        limits = opts.limits_by_test_key.get(test_key)
        if limits is not None and str(limits).strip():
            set_cell_text(row.cells[3], str(limits).strip())
        method = opts.method_by_test_key.get(test_key)
        if method is not None and str(method).strip():
            set_cell_text(row.cells[4], str(method).strip())
    for tr in to_drop:
        parent = tr.getparent()
        if parent is not None:
            parent.remove(tr)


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
    return val == _YELLOW


def _clear_yellow_mark(run) -> None:
    r_pr = run._element.find(qn("w:rPr"))
    if r_pr is None:
        return
    highlight = r_pr.find(qn("w:highlight"))
    if highlight is None:
        return
    val = (highlight.get(qn("w:val")) or highlight.get("val") or "").lower()
    if val == _YELLOW:
        r_pr.remove(highlight)


def _set_run_text(run, text: str) -> None:
    text = text or ""
    run_el = run._element
    for child in list(run_el):
        if child.tag != qn("w:rPr"):
            run_el.remove(child)
    lines = text.split("\n")
    for index, line in enumerate(lines):
        if index:
            run_el.append(OxmlElement("w:br"))
        node = OxmlElement("w:t")
        if line[:1].isspace() or (line and line[-1].isspace()):
            node.set(qn("xml:space"), "preserve")
        node.text = line
        run_el.append(node)
    _clear_yellow_mark(run)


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
    for run in group[1:]:
        _set_run_text(run, "")


def _replace_yellow_value(cell, value: str) -> bool:
    """Write *value* into the first yellow run group and clear the rest."""
    groups: list[list] = []
    for paragraph in cell.paragraphs:
        groups.extend(_yellow_groups(paragraph))
    if not groups:
        return False
    _replace_yellow_group(groups[0], value or "")
    for group in groups[1:]:
        _replace_yellow_group(group, "")
    return True


def _strip_yellow_highlights(doc) -> None:
    """Drop leftover yellow placeholder highlighting from body, header, and footer."""
    for highlight in list(doc.element.findall(".//" + qn("w:highlight"))):
        val = (highlight.get(qn("w:val")) or highlight.get("val") or "").lower()
        if val != _YELLOW:
            continue
        parent = highlight.getparent()
        if parent is not None:
            parent.remove(highlight)


def _sampling_done_by(sample: SampleRecord) -> str:
    return _sampling_done_by_lab(sample)


def _customised_values(
    sample: SampleRecord,
    header: ProtocolHeader,
    opts: MicroReportFillOptions,
) -> dict[str, str]:
    """Application values for the yellow placeholders in the customised template."""
    from services.protocol_store import format_analysis_date_range
    from services.samples import coalesce_report_field
    from services.ulr import generate_ulr_no, lab_code_for_ulr

    name_addr_parts = [sample.customer_name or ""]
    if (sample.customer_address or "").strip():
        name_addr_parts.append(sample.customer_address.strip())
    name_address = "\n".join(part for part in name_addr_parts if part)

    from services.reviewer_report_defaults import default_customer_sample_id_for_report

    customer_sample_id = (
        (opts.customer_sample_id or "").strip()
        or default_customer_sample_id_for_report(sample)
        or BLANK_FIELD
    )
    drawn = _sample_drawn_by(sample)
    performance = (opts.test_performance_date or "").strip()
    if not performance:
        performance = format_analysis_date_range(
            header.date_of_analysis_from,
            header.date_of_analysis_to,
            legacy_single=header.date_of_analysis,
        )
    from services.test_report_pdf import DEFAULT_TESTS_PROCESSED

    tests_processed = (opts.tests_processed or "").strip() or DEFAULT_TESTS_PROCESSED
    ulr = generate_ulr_no(lab_code_for_ulr(sample.lab_code, sample.sample_code))

    return {
        "ulr_no": ulr,
        "report_date": _fmt_date(opts.report_date),
        "report_no": (opts.report_no or "").strip(),
        "customer_name_address": name_address,
        "customer_sample_id": customer_sample_id,
        "batch_no": (sample.batch_code or "").strip() or BLANK_FIELD,
        "lab_code": (sample.lab_code or sample.sample_code or "").strip(),
        "date_of_receipt": _fmt_date(header.sample_received_on),
        "sample_name": sample.sample_name or "",
        "sample_drawn_by": drawn,
        "condition": coalesce_report_field(
            opts.condition_of_sample,
            getattr(sample, "verify_sample_condition", ""),
            blank="",
        ),
        "performance_date": performance,
        "tests_processed": tests_processed,
        "quantity": sample.quantity or "",
        "appearance": (
            (opts.sample_appearance or "").strip()
            or (header.appearance_text or "").strip()
        ),
        "date_of_sampling": coalesce_report_field(
            opts.date_of_sampling,
            _fmt_date(getattr(sample, "sampling_date", None)),
            blank=BLANK_FIELD,
        ),
        "sampling_done_by": _sampling_done_by(sample),
        "sampling_method": coalesce_report_field(
            opts.sampling_method,
            getattr(sample, "sampling_method", ""),
            blank=BLANK_FIELD,
        ),
    }


def _fill_customised_identity(doc, values: dict[str, str]) -> None:
    for paragraph in doc.paragraphs:
        text = paragraph.text or ""
        groups = _yellow_groups(paragraph)
        if not groups:
            continue
        if text.strip().startswith("ULR No"):
            _replace_yellow_group(groups[0], values.get("ulr_no") or "")
            for extra in groups[1:]:
                _replace_yellow_group(extra, "")
        elif text.startswith("Date:") and "Report No" in text:
            _replace_yellow_group(groups[0], values.get("report_date") or "")
            if len(groups) > 1:
                _replace_yellow_group(groups[1], values.get("report_no") or "")
            for extra in groups[2:]:
                _replace_yellow_group(extra, "")


def _fill_customised_metadata(table, values: dict[str, str]) -> None:
    """Fill yellow value cells. Compare cells only within the current row.

    Word reuses the same cell element across a horizontal merge, and the
    element object's identity is not stable from one row to the next.
    """
    for row in table.rows:
        cells = row.cells
        pairs = [(0, 1)]
        if len(cells) >= 4:
            pairs.append((2, 3))
        written: list = []
        for label_index, value_index in pairs:
            if value_index >= len(cells):
                continue
            value_cell = cells[value_index]
            label_cell = cells[label_index]
            if value_cell._tc is label_cell._tc:
                continue
            if any(value_cell._tc is previous for previous in written):
                continue
            field_name = _META_FIELDS.get(_norm_label(label_cell.text))
            if not field_name:
                continue
            if _replace_yellow_value(value_cell, values.get(field_name) or ""):
                written.append(value_cell._tc)


def _fill_customised_results(
    table,
    *,
    keys_to_keep: set[str],
    by_key: dict[str, TestResultRow],
    opts: MicroReportFillOptions,
) -> None:
    from services.protocol_store import result_is_skipped

    for row in table.rows:
        if len(row.cells) < 5:
            continue
        name = (row.cells[1].text or "").strip()
        test_key = micro_report_key_for_name(name)
        if test_key is None:
            continue
        spec = spec_for_key(test_key)
        saved = by_key.get(test_key)
        included = test_key in keys_to_keep and not result_is_skipped(saved)
        result = _result_display(saved) if included else ""
        limits = (opts.limits_by_test_key.get(test_key) or "").strip() or spec.limits
        method = (opts.method_by_test_key.get(test_key) or "").strip() or spec.method
        _replace_yellow_value(row.cells[2], result)
        _replace_yellow_value(row.cells[3], limits)
        _replace_yellow_value(row.cells[4], method)


_COMPACT_CELL_MARGIN_TWIPS = 20
_SPACER_LINE_TWIPS = "40"
_ONE_LINE_TWIPS = "240"


def _set_compact_paragraph(
    paragraph,
    *,
    line: str = "240",
    line_rule: str = "auto",
) -> None:
    """Zero space before and after, with the given line spacing."""
    p_pr = paragraph._element.get_or_add_pPr()
    spacing = p_pr.find(qn("w:spacing"))
    if spacing is None:
        spacing = OxmlElement("w:spacing")
        p_pr.append(spacing)
    spacing.set(qn("w:before"), "0")
    spacing.set(qn("w:after"), "0")
    spacing.set(qn("w:line"), line)
    spacing.set(qn("w:lineRule"), line_rule)


def _set_compact_cell_margins(cell, margin_twips: int) -> None:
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


def _paragraph_elements_between_tables(doc, first: int = 0, second: int = 1) -> list:
    """Body paragraph elements that sit strictly between two tables."""
    body = doc.element.body
    between: list = []
    seen_tables = 0
    for child in body:
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "tbl":
            seen_tables += 1
            if seen_tables > second:
                break
            continue
        if tag == "p" and seen_tables == first + 1 and seen_tables <= second:
            between.append(child)
    return between


def _blank_paragraphs_before_signature(doc) -> list:
    """Empty body paragraphs between the results table and the signature line.

    The customised template uses these full blank lines as the signature gap.
    """
    body = doc.element.body
    seen_tables = 0
    collecting = False
    blanks: list = []
    for child in body:
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "tbl":
            seen_tables += 1
            collecting = seen_tables >= 2
            continue
        if not collecting or tag != "p":
            continue
        texts = "".join(node.text or "" for node in child.findall(".//" + qn("w:t")))
        if texts.strip():
            break
        blanks.append(child)
    return blanks


def _compact_micro_report_page(doc) -> None:
    """Pull the customised micro report onto one page.

    Content paragraphs stay single-spaced. The blank lines between the
    customer-details table and the results table collapse to one full line.
    Blank lines between the results table and the signature stay one full
    line each, matching the reference gap. Later blank lines (disclaimer)
    stay short so wrapped sample text does not spill onto a second page.
    Header and footer are left unchanged.
    """
    gap_elements = _paragraph_elements_between_tables(doc)
    signature_gap = _blank_paragraphs_before_signature(doc)
    gap_line_assigned = False
    for paragraph in doc.paragraphs:
        if (paragraph.text or "").strip():
            _set_compact_paragraph(paragraph)
            continue
        in_signature_gap = any(
            paragraph._element is element for element in signature_gap
        )
        if in_signature_gap:
            _set_compact_paragraph(
                paragraph,
                line=_ONE_LINE_TWIPS,
                line_rule="auto",
            )
            continue
        in_table_gap = any(paragraph._element is element for element in gap_elements)
        if in_table_gap and not gap_line_assigned:
            _set_compact_paragraph(
                paragraph,
                line=_ONE_LINE_TWIPS,
                line_rule="exact",
            )
            gap_line_assigned = True
        elif in_table_gap:
            _set_compact_paragraph(paragraph, line="0", line_rule="exact")
        else:
            _set_compact_paragraph(
                paragraph,
                line=_SPACER_LINE_TWIPS,
                line_rule="exact",
            )
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                _set_compact_cell_margins(cell, _COMPACT_CELL_MARGIN_TWIPS)
                for paragraph in cell.paragraphs:
                    _set_compact_paragraph(paragraph)


def _fill_customised_micro_docx(
    doc,
    sample: SampleRecord,
    header: ProtocolHeader,
    by_key: dict[str, TestResultRow],
    opts: MicroReportFillOptions,
    keys_to_keep: set[str],
) -> None:
    values = _customised_values(sample, header, opts)
    _fill_customised_identity(doc, values)
    if doc.tables:
        _fill_customised_metadata(doc.tables[0], values)
    if len(doc.tables) > 1:
        _fill_customised_results(
            doc.tables[1],
            keys_to_keep=keys_to_keep,
            by_key=by_key,
            opts=opts,
        )
    _strip_yellow_highlights(doc)
    _compact_micro_report_page(doc)


def fill_micro_test_report_docx_bytes(
    sample: SampleRecord,
    header: ProtocolHeader,
    results: list[TestResultRow],
    opts: Optional[MicroReportFillOptions] = None,
    *,
    test_key_filter: Optional[set[str]] = None,
    with_logo: bool | None = None,
) -> bytes:
    """Produce a filled micro test report .docx from the reference template."""
    fill_opts = opts or MicroReportFillOptions()
    by_key = {r.test_key: r for r in results}
    logo_flag = default_report_with_logo(sample) if with_logo is None else with_logo
    template_path = final_report_template_path(sample.category, with_logo=logo_flag)
    if not template_path.exists():
        raise FileNotFoundError(
            f"Micro test report template missing: {template_path}"
        )
    unified = _uses_unified_micro_template(template_path)

    if not fill_opts.report_no:
        fill_opts.report_no = _default_report_no(sample, with_logo=logo_flag)
    if not fill_opts.report_date:
        fill_opts.report_date = header.date_of_analysis or date.today()
    if not fill_opts.sample_appearance:
        fill_opts.sample_appearance = (header.appearance_text or "").strip()

    from services.protocol_store import result_is_skipped

    skipped_keys = {key for key, row in by_key.items() if result_is_skipped(row)}
    selected = set(sample.selected_test_keys()) if sample.tests_json else set(by_key)
    selected -= skipped_keys
    if not selected:
        selected = set(by_key.keys()) - skipped_keys
    if test_key_filter is not None:
        selected &= test_key_filter
    keys = micro_report_keys_ordered(selected)
    if not keys and test_key_filter is not None:
        keys = micro_report_keys_ordered(test_key_filter)
    keys_to_keep = set(keys)

    doc = load_template(template_path)
    if unified:
        _fill_customised_micro_docx(
            doc, sample, header, by_key, fill_opts, keys_to_keep
        )
        finalize_docx_document(doc, set_qsf=False)
        out = io.BytesIO()
        doc.save(out)
        return out.getvalue()

    tables = doc.tables
    if len(tables) < 4:
        raise ValueError("Micro test report template must have 4 tables.")

    set_cell_text(tables[0].rows[0].cells[0], f"Date: {_fmt_date(fill_opts.report_date)}")
    set_cell_text(
        tables[0].rows[0].cells[1],
        f"Report No: {fill_opts.report_no or ''}",
    )
    _fill_metadata_table(tables[1], sample, header, fill_opts)

    ref_grids: dict[int, list[int]] = {}
    results_table = tables[2]
    if unified:
        _fill_results_table_template_first(
            results_table,
            keys_to_keep=keys_to_keep,
            by_key=by_key,
            opts=fill_opts,
        )
    else:
        _fill_results_table_legacy(
            results_table,
            keys=keys,
            by_key=by_key,
            opts=fill_opts,
        )
        disc_text = "Disclaimer:\n" + "\n".join(
            f"{i + 1}.{line}" for i, line in enumerate(MICRO_DISCLAIMER_LINES)
        )
        set_cell_text(tables[3].rows[0].cells[0], disc_text)

    if unified:
        for idx, table in enumerate(tables[:4]):
            widths = ref_grids.get(idx)
            if widths:
                _lock_table_grid(table, widths)

    fill_report_signature_block(
        doc,
        authorized_name=fill_opts.authorized_signatory,
        authorized_role=fill_opts.authorized_signatory_role,
        checked_name=fill_opts.checked_by,
        checked_role=fill_opts.checked_by_role,
    )

    if not unified:
        compact_single_page_document(doc)
    micro_footer = FinalReportFooterSpec(
        with_logo=logo_flag,
        authorized_name=fill_opts.authorized_signatory,
        authorized_role=fill_opts.authorized_signatory_role,
        checked_name=fill_opts.checked_by,
        checked_role=fill_opts.checked_by_role,
        generated_by=fill_opts.generated_by,
        generated_at=fill_opts.generated_at,
    )
    if not try_apply_unified_final_report_header_footer(doc, [micro_footer]):
        set_report_footer(
            doc,
            with_logo=logo_flag,
            static_one_of_one=True,
            generated_by=fill_opts.generated_by,
            generated_at=fill_opts.generated_at,
        )

    finalize_docx_document(doc, set_qsf=True)

    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def suggest_micro_test_report_filename(
    sample: SampleRecord,
    *,
    extension: str = "docx",
) -> str:
    safe = "".join(
        ch if ch.isalnum() or ch in "-_" else "_"
        for ch in (sample.sample_name or sample.sample_code or "sample")
    )
    ext = extension.lstrip(".")
    return f"MicroTestReport_{safe}_{sample.sample_code}.{ext}"


def generate_micro_test_report_pdf_bytes(
    sample: SampleRecord,
    header: ProtocolHeader,
    results: list[TestResultRow],
    opts: Optional[MicroReportFillOptions] = None,
    *,
    included_test_keys: Optional[set[str]] = None,
) -> tuple[bytes, bytes | None]:
    """Returns (docx_bytes, pdf_bytes_or_none)."""
    fmt = normalize_report_format(sample.report_format)
    if fmt == REPORT_FORMAT_BOTH:
        parts: list[bytes] = []
        logo_flags: list[bool] = []
        base_opts = opts or MicroReportFillOptions()
        logo_keys = restrict_report_keys(logo_test_keys(sample), included_test_keys)
        no_logo_keys = restrict_report_keys(
            no_logo_test_keys(sample), included_test_keys
        )
        if logo_keys:
            logo_opts = replace(
                base_opts,
                report_no=base_opts.report_no
                or _default_report_no(sample, with_logo=True),
            )
            parts.append(
                fill_micro_test_report_docx_bytes(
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
            nologo_opts = replace(
                base_opts,
                report_no=_default_report_no(sample, with_logo=False),
            )
            parts.append(
                fill_micro_test_report_docx_bytes(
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
            docx_bytes = fill_micro_test_report_docx_bytes(
                sample, header, results, opts=opts, test_key_filter=empty_filter
            )
    else:
        single_filter = None
        if included_test_keys is not None:
            from services.samples import report_keys_for_sample

            single_filter = restrict_report_keys(
                set(report_keys_for_sample(sample)), included_test_keys
            )
        docx_bytes = fill_micro_test_report_docx_bytes(
            sample, header, results, opts=opts, test_key_filter=single_filter
        )
    pdf_bytes = try_convert_docx_to_pdf(docx_bytes)
    return docx_bytes, pdf_bytes
