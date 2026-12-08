"""
Food protocol worksheet bindings (unified food template).

Resolves worksheet tables and rows by stable text anchors instead of
hardcoded doc.tables indices (indices break after prune).
Water and micro protocols stay in protocol_docx.py.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from docx import Document
from docx.table import Table

from services.samples import SampleRecord

logger = logging.getLogger(__name__)

FSSAI_SUGAR_TEST_KEYS = frozenset({"invert_sugar", "reducing_sugar", "sucrose"})
ADDED_TOTAL_SUGAR_TEST_KEYS = frozenset({"added_sugar", "total_sugar"})
SUGAR_WORKSHEET_ANCHOR = "Fehling solution"
SUGAR_FORMULA_ROW_INDEX = 6

# Jaggery-style sugar worksheet (merged template table ~14).
FSSAI_SUGAR_READINGS: list[tuple[int, str, str]] = [
    (1, "reducing_sugar", "sample_wt"),
    (2, "reducing_sugar", "fehling_reducing"),
    (3, "reducing_sugar", "br_reducing"),
    (4, "invert_sugar", "fehling_invert"),
    (5, "invert_sugar", "br_invert"),
]

ADDED_TOTAL_SUGAR_READINGS: list[tuple[int, str, str]] = [
    (1, "added_sugar", "sample_wt"),
    (2, "added_sugar", "fehling"),
    (3, "added_sugar", "br"),
    (4, "total_sugar", "fehling"),
    (5, "total_sugar", "br"),
]

# Backward-compatible aliases for protocol_docx imports.
JAGGERY_SUGAR_TEST_KEYS = FSSAI_SUGAR_TEST_KEYS
JAGGERY_SUGAR_READINGS = FSSAI_SUGAR_READINGS
NUTRITION_SUGAR_TEST_KEYS = ADDED_TOTAL_SUGAR_TEST_KEYS
NUTRITION_SUGAR_READINGS = ADDED_TOTAL_SUGAR_READINGS


@dataclass(frozen=True)
class ReadingRowBinding:
    input_key: str
    row_index: int
    row_anchor: str | None = None


@dataclass(frozen=True)
class WorksheetBinding:
    test_key: str
    table_anchors: tuple[str, ...]
    reading_rows: tuple[ReadingRowBinding, ...] = ()
    formula_row_indices: tuple[int, ...] = ()
    legacy_table_index: int | None = None
    reading_col: int = 1
    recalc_reading_col: int = 2
    section_title_patterns: tuple[str, ...] = ()
    sugar_worksheet: str | None = None  # "fssai" | "added_total"


def food_worksheet_bindings_for_sample(
    sample: SampleRecord,
) -> dict[str, WorksheetBinding]:
    return dict(FOOD_WORKSHEET_BINDINGS)


def food_formula_row_map(sample: SampleRecord) -> dict[str, tuple[int, list[int]]]:
    out: dict[str, tuple[int, list[int]]] = {}
    for key, binding in food_worksheet_bindings_for_sample(sample).items():
        if binding.formula_row_indices:
            out[key] = (0, list(binding.formula_row_indices))
    return out


def food_readings_row_map(
    sample: SampleRecord,
) -> dict[str, tuple[int, list[tuple[int, str]]]]:
    out: dict[str, tuple[int, list[tuple[int, str]]]] = {}
    for key, binding in food_worksheet_bindings_for_sample(sample).items():
        if not binding.reading_rows:
            continue
        rows = [(r.row_index, r.input_key) for r in binding.reading_rows]
        out[key] = (binding.legacy_table_index or 0, rows)
    return out


def table_text(table: Table) -> str:
    parts: list[str] = []
    for row in table.rows:
        for cell in row.cells:
            parts.append(cell.text or "")
    return "\n".join(parts)


def find_worksheet_table(doc: Document, anchor: str) -> Table | None:
    needle = anchor.lower()
    for table in doc.tables:
        if needle in table_text(table).lower():
            return table
    return None


def resolve_binding_table(
    doc: Document,
    binding: WorksheetBinding,
    tables: list[Table],
) -> Table | None:
    for anchor in binding.table_anchors:
        found = find_worksheet_table(doc, anchor)
        if found is not None:
            return found
    if binding.legacy_table_index is not None and binding.legacy_table_index < len(
        tables
    ):
        logger.warning(
            "Worksheet anchor miss for %s (%s); using legacy table index %s",
            binding.test_key,
            binding.table_anchors,
            binding.legacy_table_index,
        )
        return tables[binding.legacy_table_index]
    logger.warning(
        "Worksheet table not found for %s (anchors=%s)",
        binding.test_key,
        binding.table_anchors,
    )
    return None


def find_row_by_description(table: Table, anchor: str) -> int | None:
    needle = anchor.lower()
    for idx, row in enumerate(table.rows):
        if idx == 0:
            continue
        for cell in row.cells[:2]:
            if needle in (cell.text or "").lower():
                return idx
    return None


def resolve_reading_row_index(table: Table, row_binding: ReadingRowBinding) -> int | None:
    if row_binding.row_anchor:
        found = find_row_by_description(table, row_binding.row_anchor)
        if found is not None:
            return found
    if row_binding.row_index < len(table.rows):
        return row_binding.row_index
    return None


def find_sugar_worksheet_table(
    doc: Document,
    tables: list[Table],
    *,
    nutrition: bool = False,
    fssai: bool = False,
) -> Table | None:
    """Pick Fehling worksheet: added/total (t10) vs invert/reducing (t14)."""
    legacy_idx = 14 if fssai or not nutrition else 10
    candidates: list[Table] = []
    needle = SUGAR_WORKSHEET_ANCHOR.lower()
    for table in doc.tables:
        if needle in table_text(table).lower():
            candidates.append(table)
    if nutrition and not fssai and candidates:
        return candidates[0]
    if fssai and len(candidates) >= 2:
        return candidates[-1]
    if fssai and candidates:
        return candidates[-1]
    if candidates:
        return candidates[0]
    if legacy_idx < len(tables):
        logger.warning(
            "Sugar worksheet anchor miss; using legacy table index %s",
            legacy_idx,
        )
        return tables[legacy_idx]
    return None


def _binding(
    test_key: str,
    table_anchors: tuple[str, ...],
    *,
    legacy_table_index: int | None = None,
    reading_rows: tuple[ReadingRowBinding, ...] = (),
    formula_row_indices: tuple[int, ...] = (),
    section_title_patterns: tuple[str, ...] = (),
    sugar_worksheet: str | None = None,
) -> WorksheetBinding:
    return WorksheetBinding(
        test_key=test_key,
        table_anchors=table_anchors,
        legacy_table_index=legacy_table_index,
        reading_rows=reading_rows,
        formula_row_indices=formula_row_indices,
        section_title_patterns=section_title_patterns,
        sugar_worksheet=sugar_worksheet,
    )


def _rows(pairs: list[tuple[int, str]]) -> tuple[ReadingRowBinding, ...]:
    return tuple(ReadingRowBinding(input_key=k, row_index=i) for i, k in pairs)


# Indices match reference/Basic Nutrition Protocol 2026.docx after FSSAI merge.
FOOD_WORKSHEET_BINDINGS: dict[str, WorksheetBinding] = {
    "moisture": _binding(
        "moisture",
        ("stainless steel dish",),
        legacy_table_index=3,
        section_title_patterns=("MOISTURE",),
        reading_rows=_rows(
            [(1, "empty_dish"), (2, "w1"), (3, "w"), (4, "after_dry"), (5, "w2")]
        ),
        formula_row_indices=(7,),
    ),
    "total_ash_wet": _binding(
        "total_ash_wet",
        ("empty Crucible",),
        legacy_table_index=4,
        section_title_patterns=("TOTAL ASH",),
        reading_rows=_rows(
            [
                (1, "w1"),
                (2, "before_ign"),
                (3, "w"),
                (4, "after_ign"),
                (5, "w2"),
            ]
        ),
        formula_row_indices=(7,),
    ),
    "total_fat": _binding(
        "total_fat",
        ("Evaporating Dish",),
        legacy_table_index=5,
        reading_rows=_rows([(1, "w"), (2, "w1"), (3, "w2")]),
        formula_row_indices=(4,),
    ),
    "protein": _binding(
        "protein",
        ("Normality of NaOH", "Normality of HCl", "Total Protein"),
        legacy_table_index=6,
        reading_rows=_rows(
            [
                (1, "w"),
                (2, "n_naoh"),
                (3, "n_hcl"),
                (4, "br_blank"),
                (5, "br_sample"),
            ]
        ),
    ),
    "acid_insoluble_ash": _binding(
        "acid_insoluble_ash",
        ("Insoluble ash",),
        legacy_table_index=8,
        section_title_patterns=("INSOLUBLE", "ASH INSOLUBLE"),
        reading_rows=_rows(
            [
                (1, "w1"),
                (2, "before_ign"),
                (3, "w"),
                (4, "after_ign"),
                (5, "w2"),
            ]
        ),
        formula_row_indices=(6, 7),
    ),
    "crude_fibre": _binding(
        "crude_fibre",
        ("crude fibre", "Crude Fibre"),
        legacy_table_index=9,
        reading_rows=_rows([(1, "w"), (2, "w1"), (3, "w2")]),
        formula_row_indices=(4,),
    ),
    "added_sugar": _binding(
        "added_sugar",
        (SUGAR_WORKSHEET_ANCHOR,),
        legacy_table_index=10,
        formula_row_indices=(SUGAR_FORMULA_ROW_INDEX,),
        sugar_worksheet="added_total",
    ),
    "total_sugar": _binding(
        "total_sugar",
        (SUGAR_WORKSHEET_ANCHOR,),
        legacy_table_index=10,
        formula_row_indices=(SUGAR_FORMULA_ROW_INDEX,),
        sugar_worksheet="added_total",
    ),
    "total_ash": _binding(
        "total_ash",
        ("Ash w/w",),
        legacy_table_index=11,
        section_title_patterns=("TOTAL ASH", "ASH W/W"),
        reading_rows=_rows(
            [
                (1, "w1"),
                (2, "before_ign"),
                (3, "w"),
                (4, "after_ign"),
                (5, "w2"),
            ]
        ),
        formula_row_indices=(6, 7),
    ),
    "added_color": _binding(
        "added_color",
        ("ADDED COLOR", "Present / Absent"),
        legacy_table_index=12,
        section_title_patterns=("ADDED COLOR",),
    ),
    "extraneous_matter": _binding(
        "extraneous_matter",
        ("Filter Paper",),
        legacy_table_index=13,
        section_title_patterns=("EXTRANEOUS",),
        reading_rows=_rows([(1, "w"), (2, "w2_filter"), (3, "w1_matter")]),
        formula_row_indices=(4, 5),
    ),
    "invert_sugar": _binding(
        "invert_sugar",
        (SUGAR_WORKSHEET_ANCHOR,),
        legacy_table_index=14,
        formula_row_indices=(SUGAR_FORMULA_ROW_INDEX,),
        sugar_worksheet="fssai",
    ),
    "reducing_sugar": _binding(
        "reducing_sugar",
        (SUGAR_WORKSHEET_ANCHOR,),
        legacy_table_index=14,
        formula_row_indices=(SUGAR_FORMULA_ROW_INDEX,),
        sugar_worksheet="fssai",
    ),
    "sucrose": _binding(
        "sucrose",
        (SUGAR_WORKSHEET_ANCHOR,),
        legacy_table_index=14,
        formula_row_indices=(SUGAR_FORMULA_ROW_INDEX,),
        sugar_worksheet="fssai",
    ),
    "sulphated_ash": _binding(
        "sulphated_ash",
        # "empty Crucible" is also the Total Ash table, which is the first match
        # and is removed when that test is not in the package.
        ("Sulphated Ash",),
        legacy_table_index=15,
        section_title_patterns=("SULPHATED",),
        reading_rows=_rows(
            [
                (1, "w1"),
                (2, "before_ign"),
                (3, "w"),
                (4, "after_ign"),
                (5, "after_ign"),
                (6, "w2"),
            ]
        ),
        formula_row_indices=(7, 8),
    ),
    "sulphur_dioxide": _binding(
        "sulphur_dioxide",
        ("µg SO", "SO2", "sample wt"),
        legacy_table_index=16,
        section_title_patterns=("SULPHUR", "SO2"),
        reading_rows=_rows([(1, "sample_wt")]),
        formula_row_indices=(2,),
    ),
}
