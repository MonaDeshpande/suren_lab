"""
services/test_report_micro_docx.py
----------------------------------
Fill reference micro final report Word templates (values only when using
Micro Test Report_template.docx).

Layout (margins, row heights, fonts) is taken from the reference template.
"""

from __future__ import annotations

import io
import logging
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Optional

from services.document_templates import (
    MICRO_FINAL_REPORT_TEMPLATE_PATH,
    final_report_template_path,
)
from services.docx_layout import (
    combine_docx_bytes,
    compact_single_page_document,
    delete_table_rows_range,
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
    return d.strftime("%d-%m-%Y")


def _sampling_done_by_lab(sample: SampleRecord) -> str:
    if sample.sampling_by_lab is True:
        return "Yes"
    if sample.sampling_by_lab is False:
        return "No"
    return BLANK_FIELD


def _sample_drawn_by(sample: SampleRecord) -> str:
    named = (getattr(sample, "sample_drawn_by", "") or "").strip()
    if named:
        return named
    if sample.sampling_by_lab is True:
        return "Laboratory"
    if sample.sampling_by_lab is False:
        return "Customer"
    return BLANK_FIELD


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

    customer_sample_id = (
        opts.customer_sample_id
        or (sample.parameters or "").strip()
        or (sample.sample_name or "").strip()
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

    if res is None:
        return ""
    val = (res.result_value or "").strip()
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

    ref_grids: dict[int, list[int]] = {}
    if unified:
        ref_doc = load_template(template_path)
        for idx in range(min(4, len(ref_doc.tables))):
            ref_grids[idx] = read_table_grid_column_widths(ref_doc.tables[idx])

    doc = load_template(template_path)
    tables = doc.tables
    if len(tables) < 4:
        raise ValueError("Micro test report template must have 4 tables.")

    if unified:
        _fill_date_report_row_value_only(tables[0], fill_opts)
        _fill_metadata_table_value_only(tables[1], sample, header, fill_opts)
    else:
        set_cell_text(tables[0].rows[0].cells[0], f"Date: {_fmt_date(fill_opts.report_date)}")
        set_cell_text(
            tables[0].rows[0].cells[1],
            f"Report No: {fill_opts.report_no or ''}",
        )
        _fill_metadata_table(tables[1], sample, header, fill_opts)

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
