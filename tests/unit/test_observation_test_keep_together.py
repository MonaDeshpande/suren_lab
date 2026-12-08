"""Each observation test heading stays with its box when the page is short."""

from __future__ import annotations

from docx import Document
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

from services.protocol_docx import (
    _apply_blank_line_after_observation_tests,
    _apply_observation_test_keep_together,
    _prune_food_paragraph_sections,
)


def _has_keep_next(paragraph: Paragraph) -> bool:
    p_pr = paragraph._element.pPr
    return p_pr is not None and p_pr.find(qn("w:keepNext")) is not None


def _has_keep_lines(paragraph: Paragraph) -> bool:
    p_pr = paragraph._element.pPr
    return p_pr is not None and p_pr.find(qn("w:keepLines")) is not None


def _has_page_break_before(paragraph: Paragraph) -> bool:
    p_pr = paragraph._element.pPr
    return p_pr is not None and p_pr.find(qn("w:pageBreakBefore")) is not None


def _row_cant_split(row) -> bool:
    tr_pr = row._tr.trPr
    return tr_pr is not None and tr_pr.find(qn("w:cantSplit")) is not None


def _carb_doc() -> Document:
    doc = Document()
    doc.add_paragraph("OBSERVATION TABLE :")
    doc.add_paragraph("5. Total Protein:")
    protein = doc.add_table(rows=1, cols=2)
    protein.rows[0].cells[0].text = "Protein"
    protein.rows[0].cells[1].text = "3.52 %"
    doc.add_paragraph("6. Carbohydrate =")
    box = doc.add_table(rows=3, cols=2)
    box.rows[0].cells[0].text = "Prepared by"
    box.rows[0].cells[1].text = "Senior analyst"
    box.rows[1].cells[0].text = "Reviewed & Issued by"
    box.rows[1].cells[1].text = "Quality manager"
    box.rows[2].cells[0].text = "Approved by"
    box.rows[2].cells[1].text = "Mr. Surendra Nashikkar"
    doc.add_paragraph("7. Energy =")
    doc.add_paragraph("4 x (protein + carbohydrate) + 9 x fat")
    doc.add_paragraph("Analysed By:")
    return doc


def test_carbohydrate_heading_and_box_stay_together_without_a_forced_break():
    doc = _carb_doc()
    _apply_observation_test_keep_together(doc)

    heading = next(
        p for p in doc.paragraphs if (p.text or "").strip() == "6. Carbohydrate ="
    )
    energy = next(p for p in doc.paragraphs if (p.text or "").strip() == "7. Energy =")
    box = doc.tables[1]

    assert _has_keep_next(heading)
    assert _has_keep_lines(heading)
    assert not _has_page_break_before(heading)
    assert not _has_page_break_before(energy)

    cell_paras = [
        para
        for row in box.rows
        for cell in row.cells
        for para in cell.paragraphs
        if (para.text or "").strip()
    ]
    assert len(cell_paras) == 6
    for row in box.rows:
        assert _row_cant_split(row)
    for para in cell_paras[:-1]:
        assert _has_keep_next(para)
        assert _has_keep_lines(para)
    assert not _has_keep_next(cell_paras[-1])
    assert _has_keep_lines(cell_paras[-1])

    protein_last = doc.tables[0].rows[0].cells[1].paragraphs[0]
    assert not _has_keep_next(protein_last)
    assert _has_keep_next(energy)
    formula = next(
        p
        for p in doc.paragraphs
        if (p.text or "").strip().startswith("4 x (protein")
    )
    assert not _has_keep_next(formula)


def _blank_between(doc: Document, before, after) -> bool:
    """Exactly one empty paragraph sits between these two body elements."""
    nxt = before.getnext()
    if nxt is None or not nxt.tag.endswith("p"):
        return False
    if (Paragraph(nxt, doc).text or "").strip():
        return False
    return nxt.getnext() is after


def test_one_blank_line_after_each_test_box():
    doc = _carb_doc()
    _apply_observation_test_keep_together(doc)
    _apply_blank_line_after_observation_tests(doc)

    protein = doc.tables[0]._tbl
    carb_heading = next(
        p._element
        for p in doc.paragraphs
        if (p.text or "").strip() == "6. Carbohydrate ="
    )
    carb_box = doc.tables[1]._tbl
    energy = next(
        p._element for p in doc.paragraphs if (p.text or "").strip() == "7. Energy ="
    )
    assert _blank_between(doc, protein, carb_heading)
    assert carb_heading.getnext() is carb_box
    assert _blank_between(doc, carb_box, energy)
    assert not _has_keep_next(Paragraph(carb_box.getnext(), doc))


def test_unselected_crude_fiber_heading_and_box_are_removed():
    doc = Document()
    doc.add_paragraph("OBSERVATION TABLE :")
    doc.add_paragraph("6. Carbohydrate =")
    doc.add_paragraph("100 - (Moisture + Ash + Fat + Protein) = 72.00")
    doc.add_paragraph("9. Crude Fiber:")
    fibre = doc.add_table(rows=1, cols=2)
    fibre.rows[0].cells[0].text = "W1"
    fibre.rows[0].cells[1].text = "1.0"
    doc.add_paragraph("weight of residue")
    doc.add_paragraph("10. Added Sugar:")
    doc.add_paragraph("sugar stays")

    _prune_food_paragraph_sections(doc, {"carbohydrate", "added_sugar"})

    blob = []
    for child in doc.element.body:
        if child.tag.endswith("p"):
            blob.append(Paragraph(child, doc).text)
        elif child.tag.endswith("tbl"):
            blob.append(
                " ".join(node.text or "" for node in child.iter(qn("w:t")))
            )
    text = "\n".join(blob)
    assert "Crude Fiber" not in text
    assert "W1" not in text
    assert "weight of residue" not in text
    assert "6. Carbohydrate =" in text
    assert "10. Added Sugar:" in text
    assert "sugar stays" in text


def test_unselected_carbohydrate_energy_removed_and_sugar_heading_kept():
    doc = Document()
    doc.add_paragraph("OBSERVATION TABLE :")
    doc.add_paragraph("2. MOISTURE:")
    doc.add_paragraph("6. Carbohydrate =")
    doc.add_paragraph("– (Moisture + Ash + Fat + Protein)")
    doc.add_paragraph("7. Energy =")
    doc.add_paragraph("[(Protein + Carbohydrate) x 4] + [Fat x 9]")
    doc.add_paragraph("Sugar:")
    sugar = doc.add_table(rows=1, cols=2)
    sugar.rows[0].cells[0].text = "Fehling solution"
    sugar.rows[0].cells[1].text = "10 ml"

    _prune_food_paragraph_sections(
        doc, {"moisture", "invert_sugar", "reducing_sugar", "sucrose"}
    )

    blob = []
    for child in doc.element.body:
        if child.tag.endswith("p"):
            blob.append(Paragraph(child, doc).text)
        elif child.tag.endswith("tbl"):
            blob.append(" ".join(node.text or "" for node in child.iter(qn("w:t"))))
    text = "\n".join(blob)
    assert "Carbohydrate" not in text
    assert "Energy" not in text
    assert "MOISTURE" in text
    assert "Sugar:" in text
    assert "Fehling solution" in text


def test_formula_caption_stays_in_its_test_and_the_next_test_can_move():
    from services.protocol_docx import _is_observation_section_title_line

    caption = "Total Invert Sugar (On dry basis) % ="
    assert not _is_observation_section_title_line(caption)
    assert _is_observation_section_title_line("9. Reducing sugar:")
    assert _is_observation_section_title_line("6. Carbohydrate =")

    doc = Document()
    doc.add_paragraph("OBSERVATION TABLE :")
    doc.add_paragraph("8. Invert sugar:")
    invert = doc.add_table(rows=1, cols=1)
    invert.rows[0].cells[0].text = "invert reading"
    doc.add_paragraph(caption)
    doc.add_paragraph("0.075 × 250 × 100 / (1.0201 × 22.5) = 81.69")
    doc.add_paragraph("9. Reducing sugar:")
    reducing = doc.add_table(rows=1, cols=1)
    reducing.rows[0].cells[0].text = "reducing reading"

    _apply_observation_test_keep_together(doc)
    _apply_blank_line_after_observation_tests(doc)

    reducing_heading = next(
        p for p in doc.paragraphs if (p.text or "").strip() == "9. Reducing sugar:"
    )
    assert _has_keep_next(reducing_heading)
    assert not _has_page_break_before(reducing_heading)
    assert reducing_heading._element.getnext() is reducing._tbl
    worked = next(
        p
        for p in doc.paragraphs
        if (p.text or "").startswith("0.075")
    )
    assert _blank_between(doc, worked._element, reducing_heading._element)
    assert not _has_keep_next(Paragraph(worked._element.getnext(), doc))
