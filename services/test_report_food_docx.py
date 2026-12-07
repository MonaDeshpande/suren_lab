"""
services/test_report_food_docx.py
---------------------------------
Fill reference food final report Word templates (values only; table geometry preserved).

Primary template: reference/Food_Final_Report_Template.docx (with-logo + no-logo pages).
Legacy fallback: Test Report Format.docx / (no logo).docx when unified file is missing.
"""

from __future__ import annotations

import io
import logging
from copy import deepcopy
from dataclasses import dataclass
from datetime import date
from typing import Optional

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches

from services.document_templates import (
    FOOD_FINAL_REPORT_TEMPLATE_PATH,
    FOOD_REPORT_TEMPLATE_PATH,
    food_final_report_template_path,
    final_report_template_path,
)
from services.docx_layout import (
    delete_table_rows_range,
    fill_report_signature_block,
    finalize_docx_document,
    insert_table_row_before,
    load_template,
    read_table_grid_column_widths,
    replace_table_grid_columns,
    set_cell_text,
    set_paragraph_by_marker,
    set_food_final_report_footers,
    try_apply_unified_final_report_header_footer,
    set_date_report_no_line,
    set_paragraph_text,
    set_table_tbl_w,
)
from services.samples import (
    SampleRecord,
    default_report_with_logo,
    logo_test_keys,
    no_logo_test_keys,
    report_keys_for_sample,
    restrict_report_keys,
    normalize_report_format,
)
from services.docx_to_pdf import try_convert_docx_to_pdf
from services.protocol_store import ProtocolHeader, TestResultRow
from services.test_report_pdf import (
    TestReportData,
    build_test_report_data,
    suggest_test_report_filename,
)

logger = logging.getLogger(__name__)

HEADER_ROW_COUNT = 2
FIRST_DATA_ROW = 2


@dataclass(frozen=True)
class _FoodReportBlock:
    meta_index: int
    results_index: int
    header_row_count: int
    first_data_row: int
    with_logo_section: bool


_BLOCK_WITH_LOGO = _FoodReportBlock(0, 1, 2, 2, True)
_BLOCK_NO_LOGO = _FoodReportBlock(2, 3, 1, 1, False)


def _uses_unified_food_template(path) -> bool:
    try:
        return path.resolve().samefile(FOOD_FINAL_REPORT_TEMPLATE_PATH.resolve())
    except (OSError, ValueError):
        return path == FOOD_FINAL_REPORT_TEMPLATE_PATH


def _metadata_table(doc) -> object | None:
    return doc.tables[0] if doc.tables else None


def _results_table(doc) -> object | None:
    return doc.tables[1] if len(doc.tables) > 1 else None


def _lock_table_grid(table, ref_widths: list[int]) -> None:
    if not ref_widths:
        return
    replace_table_grid_columns(table, ref_widths)
    set_table_tbl_w(table, sum(ref_widths))


def _fill_metadata_table(table, data: TestReportData) -> None:
    if len(table.rows) < 9:
        return
    rows = [
        ("Customer Name & Address", data.customer_name_address, "", ""),
        ("Customer Sample ID", data.customer_sample_id, "Batch No.", data.batch_no),
        ("Lab Code ", data.lab_code, "Date of Sample Receipt", data.date_of_sample_receipt),
        ("Sample Name", data.sample_name, "Sample Drawn By", data.sample_drawn_by),
        (
            "Condition Of Sample",
            data.condition_of_sample,
            "Test Performance Date",
            data.test_performance_date,
        ),
        ("Tests processed", data.tests_processed, "Sample quantity", data.sample_quantity),
        ("Appearance", data.appearance, "", ""),
        (
            "Date of Sampling",
            data.date_of_sampling,
            "Sampling Done by",
            data.sampling_done_by,
        ),
        (
            "Location of sampling",
            data.location_of_sampling,
            "Sampling Method",
            data.sampling_method,
        ),
    ]
    for i, (l1, v1, l2, v2) in enumerate(rows):
        row = table.rows[i]
        set_cell_text(row.cells[0], l1)
        if i in (0, 6):
            master = row.cells[1]
            for col in range(2, len(row.cells)):
                if row.cells[col]._tc is not master._tc:
                    try:
                        master.merge(row.cells[col])
                    except ValueError:
                        pass
            set_cell_text(master, v1)
        else:
            set_cell_text(row.cells[1], v1)
            if l2:
                set_cell_text(row.cells[2], l2)
                set_cell_text(row.cells[3], v2)
            else:
                set_cell_text(row.cells[2], "")
                set_cell_text(row.cells[3], "")


def _fill_results_table(
    table,
    data: TestReportData,
    *,
    header_row_count: int = HEADER_ROW_COUNT,
    first_data_row: int = FIRST_DATA_ROW,
    grid_ref: list[int] | None = None,
) -> None:
    if len(table.rows) < header_row_count + 2:
        return
    specs_text = (
        "Specifications\n"
        + (data.specs_header or "").replace("Specifications ", "").replace(
            "Specifications", ""
        ).strip()
    )
    if not specs_text.strip() or specs_text.strip() == "Specifications":
        specs_text = (
            "Specifications\n"
            "FSSAI 2006, Rules & Regulations, Latest Amendments Up to 12/08/2025"
        )
    for hi in range(header_row_count):
        if len(table.rows[hi].cells) >= 4:
            set_cell_text(table.rows[hi].cells[3], specs_text)

    remark_row_index = len(table.rows) - 1
    first_data = first_data_row
    available = remark_row_index - first_data
    n = len(data.rows)
    if n > available:
        for _ in range(n - available):
            insert_table_row_before(table, remark_row_index, first_data)
        remark_row_index = len(table.rows) - 1

    for i, row in enumerate(data.rows):
        tr = table.rows[first_data + i]
        set_cell_text(tr.cells[0], str(row.sr_no))
        set_cell_text(tr.cells[1], row.test_name)
        set_cell_text(tr.cells[2], row.result)
        set_cell_text(tr.cells[3], row.specification)
        set_cell_text(tr.cells[4], row.method)

    delete_table_rows_range(table, first_data + n, len(table.rows) - 1)
    remark_row_index = len(table.rows) - 1

    remark_body = (data.remark_text or "").strip()
    if remark_body.lower().startswith("remark:"):
        remark_body = remark_body[7:].lstrip()
    remark_row = table.rows[remark_row_index]
    remark_text = f"Remark: {remark_body}"
    if len(remark_row.cells) >= 5:
        master = remark_row.cells[0]
        for col in range(1, 5):
            if remark_row.cells[col]._tc is not master._tc:
                try:
                    master.merge(remark_row.cells[col])
                except ValueError:
                    pass
        set_cell_text(master, remark_text)
    else:
        set_cell_text(remark_row.cells[min(1, len(remark_row.cells) - 1)], remark_text)

    if grid_ref:
        _lock_table_grid(table, grid_ref)


def _fill_identity_paragraphs(
    doc, data: TestReportData, *, with_logo: bool
) -> None:
    if with_logo:
        set_paragraph_by_marker(doc, "ULR No", f"ULR No: {data.ulr_no}")
    else:
        set_paragraph_by_marker(doc, "ULR No", "")
        for para in doc.paragraphs:
            if (para.text or "").strip().startswith("ULR No"):
                set_paragraph_text(para, "")
                break
    date_lines = 0
    for para in doc.paragraphs:
        text = para.text or ""
        if text.startswith("Date:") and "Report No:" in text:
            set_date_report_no_line(
                para,
                str(data.report_date or "--/--/----"),
                str(data.report_no or "---/26/---/--/--"),
            )
            date_lines += 1
            if with_logo and date_lines >= 1:
                break
            if not with_logo and date_lines >= 1:
                break


def _fill_block_date_only(doc, data: TestReportData, *, block: _FoodReportBlock) -> None:
    if block.with_logo_section:
        set_paragraph_by_marker(doc, "ULR No", f"ULR No: {data.ulr_no}")
        for para in doc.paragraphs:
            text = para.text or ""
            if text.startswith("Date:") and "Report No:" in text:
                set_date_report_no_line(
                    para,
                    str(data.report_date or "--/--/----"),
                    str(data.report_no or "---/26/---/--/--"),
                )
                return
    if len(doc.tables) < 4:
        for para in doc.paragraphs:
            if (para.text or "").strip().startswith("ULR No"):
                set_paragraph_text(para, "")
    want_date_line = 2 if len(doc.tables) >= 4 else 1
    date_index = 0
    for para in doc.paragraphs:
        text = para.text or ""
        if text.startswith("Date:") and "Report No:" in text:
            date_index += 1
            if date_index == want_date_line:
                set_date_report_no_line(
                    para,
                    str(data.report_date or "--/--/----"),
                    str(data.report_no or "---/26/---/--/--"),
                )
                return


def _remove_food_template_block1(doc: Document) -> None:
    """Drop with-logo page (page 1) — keep no-logo block only."""
    if len(doc.tables) < 4:
        return
    block2_meta = doc.tables[2]._element
    body = doc.element.body
    to_remove = []
    for child in body:
        if child is block2_meta:
            break
        if not child.tag.endswith("sectPr"):
            to_remove.append(child)
    for el in to_remove:
        body.remove(el)


def _length_twips(length) -> str:
    return str(int(length.twips))


def _find_food_no_logo_block_start_paragraph_index(doc: Document) -> int | None:
    """Index of the second block Date line (start of no-logo page content)."""
    date_index = 0
    for i, para in enumerate(doc.paragraphs):
        text = para.text or ""
        if text.startswith("Date:") and "Report No:" in text:
            date_index += 1
            if date_index == 2:
                return i
    return None


def _insert_food_both_format_section_break(doc: Document, break_before_index: int) -> None:
    """End section 1 and start section 2 on a new page (independent footers)."""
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
    pg_mar.set(qn("w:top"), _length_twips(first_section.top_margin))
    pg_mar.set(qn("w:right"), _length_twips(first_section.right_margin))
    pg_mar.set(qn("w:bottom"), _length_twips(first_section.bottom_margin))
    pg_mar.set(qn("w:left"), _length_twips(first_section.left_margin))
    pg_mar.set(qn("w:header"), _length_twips(Inches(0.35)))
    pg_mar.set(qn("w:footer"), _length_twips(Inches(0.35)))
    sect_pr.append(pg_mar)

    pg_num = OxmlElement("w:pgNumType")
    pg_num.set(qn("w:start"), "1")
    sect_pr.append(pg_num)

    header_ref = first_section._sectPr.find(qn("w:headerReference"))
    if header_ref is not None:
        sect_pr.append(deepcopy(header_ref))
    # Do not copy footerReference — section 2 needs its own footer (signatures + page label).

    p_pr.append(sect_pr)

    if len(doc.sections) > 1:
        doc.sections[1].footer.is_linked_to_previous = False


def _strip_trailing_empty_body_paragraphs(doc: Document) -> None:
    body = doc.element.body
    for child in reversed(list(body)):
        if child.tag.endswith("sectPr"):
            continue
        if child.tag.endswith("tbl"):
            break
        if child.tag.endswith("p"):
            text = "".join(
                (t.text or "") for t in child.findall(".//" + qn("w:t"))
            ).strip()
            if text:
                break
            body.remove(child)
        else:
            break


def _food_footer_spec(
    data: TestReportData,
    *,
    with_logo: bool,
    disclaimer_text: str,
) -> dict:
    return dict(
        with_logo=with_logo,
        authorized_name=data.authorized_signatory,
        authorized_role=data.authorized_signatory_role,
        checked_name=data.checked_by,
        checked_role=data.checked_by_role,
        generated_by=data.generated_by,
        generated_at=data.generated_at,
        disclaimer_text=disclaimer_text,
        match_reference_footer=True,
    )


def _remove_food_template_block2(doc: Document) -> None:
    """Drop no-logo page (page 2) — keep with-logo block only."""
    if len(doc.tables) < 2:
        return
    first_results = doc.tables[1]._element
    body = doc.element.body
    remove = False
    to_remove = []
    for child in body:
        if child is first_results:
            remove = True
            continue
        if remove and not child.tag.endswith("sectPr"):
            to_remove.append(child)
    for el in to_remove:
        body.remove(el)


def _fill_food_block(
    doc: Document,
    block: _FoodReportBlock,
    data: TestReportData,
    *,
    meta_grid: list[int],
    results_grid: list[int],
) -> None:
    if block.meta_index >= len(doc.tables) or block.results_index >= len(doc.tables):
        return
    meta = doc.tables[block.meta_index]
    results = doc.tables[block.results_index]
    _fill_block_date_only(doc, data, block=block)
    _fill_metadata_table(meta, data)
    if meta_grid:
        _lock_table_grid(meta, meta_grid)
    _fill_results_table(
        results,
        data,
        header_row_count=block.header_row_count,
        first_data_row=block.first_data_row,
        grid_ref=results_grid,
    )


def _common_build_kwargs(
    sample: SampleRecord,
    header: ProtocolHeader,
    results: list[TestResultRow],
    **kwargs,
) -> dict:
    return dict(
        sample=sample,
        header=header,
        results=results,
        report_date=kwargs.get("report_date"),
        generated_by=kwargs.get("generated_by") or "",
        generated_at=kwargs.get("generated_at") or "",
        condition_of_sample=kwargs.get("condition_of_sample"),
        tests_processed=kwargs.get("tests_processed"),
        specification_by_test_name=kwargs.get("specification_by_test_name"),
        ulr_no=kwargs.get("ulr_no"),
        location_of_sampling=kwargs.get("location_of_sampling"),
        sampling_method=kwargs.get("sampling_method"),
        authorized_signatory=kwargs.get("authorized_signatory"),
        checked_by=kwargs.get("checked_by"),
        remark_text=kwargs.get("remark_text"),
        disclaimer_bullets=kwargs.get("disclaimer_bullets"),
        customer_name_address=kwargs.get("customer_name_address"),
        customer_sample_id=kwargs.get("customer_sample_id"),
        batch_no=kwargs.get("batch_no"),
        lab_code=kwargs.get("lab_code"),
    )


def _fill_unified_food_test_report_docx_bytes(
    sample: SampleRecord,
    header: ProtocolHeader,
    results: list[TestResultRow],
    **kwargs,
) -> bytes:
    template_path = food_final_report_template_path()
    if not template_path.exists():
        raise FileNotFoundError(
            f"Food final report template missing: {template_path}"
        )

    logo_keys = logo_test_keys(sample)
    no_logo_keys = no_logo_test_keys(sample)
    if not logo_keys and not no_logo_keys:
        logo_keys = set(sample.selected_test_keys())
    included_test_keys = kwargs.get("included_test_keys")
    if included_test_keys is not None:
        logo_keys = restrict_report_keys(logo_keys, included_test_keys)
        no_logo_keys = restrict_report_keys(no_logo_keys, included_test_keys)

    include_with = bool(logo_keys)
    include_no = bool(no_logo_keys)
    build_kw = _common_build_kwargs(sample, header, results, **kwargs)

    ref_doc = load_template(template_path)
    meta_grids = {
        b.meta_index: read_table_grid_column_widths(ref_doc.tables[b.meta_index])
        for b in (_BLOCK_WITH_LOGO, _BLOCK_NO_LOGO)
        if b.meta_index < len(ref_doc.tables)
    }
    results_grids = {
        b.results_index: read_table_grid_column_widths(ref_doc.tables[b.results_index])
        for b in (_BLOCK_WITH_LOGO, _BLOCK_NO_LOGO)
        if b.results_index < len(ref_doc.tables)
    }

    doc = load_template(template_path)
    last_data: TestReportData | None = None
    data_with: TestReportData | None = None
    data_no: TestReportData | None = None

    if include_no and not include_with:
        _remove_food_template_block1(doc)
        trimmed_no_logo = _FoodReportBlock(0, 1, 1, 1, False)
        data = build_test_report_data(
            **build_kw,
            row_filter=no_logo_keys,
            with_logo=False,
        )
        data_no = data
        last_data = data
        _fill_food_block(
            doc,
            trimmed_no_logo,
            data,
            meta_grid=meta_grids.get(_BLOCK_NO_LOGO.meta_index, []),
            results_grid=results_grids.get(_BLOCK_NO_LOGO.results_index, []),
        )
    else:
        if include_with:
            data = build_test_report_data(
                **build_kw,
                row_filter=logo_keys,
                with_logo=True,
            )
            data_with = data
            last_data = data
            _fill_food_block(
                doc,
                _BLOCK_WITH_LOGO,
                data,
                meta_grid=meta_grids.get(_BLOCK_WITH_LOGO.meta_index, []),
                results_grid=results_grids.get(_BLOCK_WITH_LOGO.results_index, []),
            )

        if include_with and include_no:
            page2_start = _find_food_no_logo_block_start_paragraph_index(doc)
            if page2_start is not None:
                _insert_food_both_format_section_break(doc, page2_start)

        if include_no:
            data = build_test_report_data(
                **build_kw,
                row_filter=no_logo_keys,
                with_logo=False,
            )
            data_no = data
            last_data = data
            _fill_food_block(
                doc,
                _BLOCK_NO_LOGO,
                data,
                meta_grid=meta_grids.get(_BLOCK_NO_LOGO.meta_index, []),
                results_grid=results_grids.get(_BLOCK_NO_LOGO.results_index, []),
            )

        if include_with and not include_no:
            _remove_food_template_block2(doc)

    if last_data is None:
        last_data = build_test_report_data(**build_kw)

    _strip_trailing_empty_body_paragraphs(doc)

    from services.test_report_pdf import format_disclaimer_footer_text

    disclaimer_text = format_disclaimer_footer_text(last_data.disclaimer_bullets)
    footer_specs: list[dict] = []
    if include_with and include_no and data_with is not None and data_no is not None:
        footer_specs.append(
            _food_footer_spec(data_with, with_logo=True, disclaimer_text=disclaimer_text)
        )
        footer_specs.append(
            _food_footer_spec(data_no, with_logo=False, disclaimer_text=disclaimer_text)
        )
    elif include_no and not include_with and data_no is not None:
        footer_specs.append(
            _food_footer_spec(data_no, with_logo=False, disclaimer_text=disclaimer_text)
        )
    else:
        use_data = data_with or last_data
        footer_specs.append(
            _food_footer_spec(
                use_data,
                with_logo=True,
                disclaimer_text=disclaimer_text,
            )
        )

    if try_apply_unified_final_report_header_footer(doc, footer_specs):
        _strip_body_disclaimer_block(doc)
    else:
        _fill_disclaimer(doc, last_data)
        set_food_final_report_footers(doc, footer_specs)

    finalize_docx_document(doc, set_qsf=True)

    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def _fill_signature_block(doc, data: TestReportData) -> None:
    fill_report_signature_block(
        doc,
        authorized_name=data.authorized_signatory,
        authorized_role=data.authorized_signatory_role,
        checked_name=data.checked_by,
        checked_role=data.checked_by_role,
    )


def _fill_disclaimer(doc, data: TestReportData) -> None:
    bullets = data.disclaimer_bullets or []
    if not bullets:
        return
    disc_started = False
    bullet_idx = 0
    for para in doc.paragraphs:
        text = (para.text or "").strip()
        if text == "Disclaimer" or text.startswith("Disclaimer"):
            disc_started = True
            set_paragraph_text(para, "Disclaimer")
            continue
        if not disc_started:
            continue
        if text == "End of Report":
            break
        if bullet_idx < len(bullets):
            set_paragraph_text(para, bullets[bullet_idx])
            bullet_idx += 1


def _strip_body_disclaimer_block(doc: Document) -> None:
    """Remove body Disclaimer…End of Report; footer reference template owns that block."""
    body = doc.element.body
    remove = False
    to_remove = []
    for child in list(body):
        tag = child.tag.split("}")[-1] if "}" in child.tag else child.tag
        if tag == "sectPr":
            continue
        text = "".join(
            (t.text or "") for t in child.findall(".//" + qn("w:t"))
        ).strip()
        if text == "Disclaimer" or text.startswith("Disclaimer"):
            remove = True
        if remove:
            to_remove.append(child)
        if remove and text == "End of Report":
            break
    for child in to_remove:
        parent = child.getparent()
        if parent is not None:
            parent.remove(child)


def fill_food_test_report_docx_bytes(
    sample: SampleRecord,
    header: ProtocolHeader,
    results: list[TestResultRow],
    *,
    report_date: Optional[date] = None,
    generated_by: str = "",
    generated_at: str = "",
    condition_of_sample: str | None = None,
    tests_processed: str | None = None,
    specification_by_test_name: dict[str, str] | None = None,
    row_filter: Optional[set[str]] = None,
    with_logo: bool | None = None,
    ulr_no: str | None = None,
    location_of_sampling: str | None = None,
    sampling_method: str | None = None,
    authorized_signatory: str | None = None,
    checked_by: str | None = None,
    remark_text: str | None = None,
    disclaimer_bullets: list[str] | None = None,
    customer_name_address: str | None = None,
    customer_sample_id: str | None = None,
    batch_no: str | None = None,
    lab_code: str | None = None,
    included_test_keys: Optional[set[str]] = None,
) -> bytes:
    """Produce a filled food test report .docx from the reference template."""
    kwargs = dict(
        report_date=report_date,
        generated_by=generated_by,
        generated_at=generated_at,
        condition_of_sample=condition_of_sample,
        tests_processed=tests_processed,
        specification_by_test_name=specification_by_test_name,
        ulr_no=ulr_no,
        location_of_sampling=location_of_sampling,
        sampling_method=sampling_method,
        authorized_signatory=authorized_signatory,
        checked_by=checked_by,
        remark_text=remark_text,
        disclaimer_bullets=disclaimer_bullets,
        customer_name_address=customer_name_address,
        customer_sample_id=customer_sample_id,
        batch_no=batch_no,
        lab_code=lab_code,
    )

    template_path = food_final_report_template_path()
    if _uses_unified_food_template(template_path):
        return _fill_unified_food_test_report_docx_bytes(
            sample,
            header,
            results,
            included_test_keys=included_test_keys,
            **kwargs,
        )

    logo_flag = default_report_with_logo(sample) if with_logo is None else with_logo
    legacy_path = final_report_template_path(sample.category, with_logo=logo_flag)
    if not legacy_path.exists():
        raise FileNotFoundError(
            f"Food test report template missing: {legacy_path}"
        )
    if included_test_keys is not None:
        base = (
            set(row_filter)
            if row_filter is not None
            else set(report_keys_for_sample(sample))
        )
        row_filter = restrict_report_keys(base, included_test_keys)
    data = build_test_report_data(
        sample,
        header,
        results,
        row_filter=row_filter,
        with_logo=logo_flag,
        **kwargs,
    )

    ref_doc = Document(str(legacy_path))
    doc = load_template(legacy_path)
    ref_meta = read_table_grid_column_widths(ref_doc.tables[0])
    ref_results = (
        read_table_grid_column_widths(ref_doc.tables[1])
        if len(ref_doc.tables) > 1
        else []
    )

    _fill_identity_paragraphs(doc, data, with_logo=logo_flag)

    meta = _metadata_table(doc)
    if meta is not None:
        _fill_metadata_table(meta, data)
        if ref_meta:
            _lock_table_grid(meta, ref_meta)

    results_tbl = _results_table(doc)
    if results_tbl is not None:
        _fill_results_table(results_tbl, data, grid_ref=ref_results)

    _fill_signature_block(doc, data)

    from services.test_report_pdf import format_disclaimer_footer_text

    legacy_footer_specs = [
        _food_footer_spec(
            data,
            with_logo=logo_flag,
            disclaimer_text=format_disclaimer_footer_text(data.disclaimer_bullets),
        )
    ]
    if try_apply_unified_final_report_header_footer(doc, legacy_footer_specs):
        _strip_body_disclaimer_block(doc)
    else:
        _fill_disclaimer(doc, data)
        set_food_final_report_footers(doc, legacy_footer_specs)

    finalize_docx_document(doc, set_qsf=True)

    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def generate_food_test_report_pdf_bytes(
    sample: SampleRecord,
    header: ProtocolHeader,
    results: list[TestResultRow],
    **kwargs,
) -> tuple[bytes, bytes | None]:
    """Returns (docx_bytes, pdf_bytes_or_none)."""
    if _uses_unified_food_template(food_final_report_template_path()):
        docx_bytes = _fill_unified_food_test_report_docx_bytes(
            sample, header, results, **kwargs
        )
    else:
        docx_bytes = fill_food_test_report_docx_bytes(
            sample, header, results, **kwargs
        )
    pdf_bytes = try_convert_docx_to_pdf(docx_bytes)
    return docx_bytes, pdf_bytes


def suggest_food_test_report_docx_filename(sample: SampleRecord) -> str:
    base = suggest_test_report_filename(sample)
    if base.endswith(".pdf"):
        return base[:-4] + ".docx"
    return base + ".docx" if not base.endswith(".docx") else base
