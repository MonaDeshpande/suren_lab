"""Template paths and layout constants for protocol DOCX generation."""

from __future__ import annotations

from docx.shared import Inches, Pt

from services.document_templates import (
    NUTRITION_PROTOCOL_PATH,
    WATER_PROTOCOL_PATH,
)

WATER_TEMPLATE_PATH = WATER_PROTOCOL_PATH
WATER_POTABILITY_MICRO_APPENDIX_PATH = (
    WATER_PROTOCOL_PATH.parent / "MICRO(Water).docx"
)
NUTRITION_TEMPLATE_PATH = NUTRITION_PROTOCOL_PATH
FOOD_TEMPLATE_PATH = NUTRITION_TEMPLATE_PATH
TEMPLATE_PATH = NUTRITION_TEMPLATE_PATH

WORKSHEET_RESULT_CELLS: dict[str, tuple[int, int, int]] = {
    "added_color": (12, 1, 1),
}

# Body order in Water protocol updated_15_DEC_26.docx.
# Micro is not embedded; it is appended from MICRO(Water).docx.
WATER_REF_TABLE_SAMPLE = 0
WATER_REF_TABLE_SUMMARY = 1
WATER_REF_TABLE_SIGNATURE = 2
WATER_REF_TABLE_APPEARANCE = 3
WATER_REF_TABLE_PHYSICAL = 4
WATER_REF_TABLE_TDS = 5
WATER_TDS_FORMULA_ROW_INDICES = (4, 5)
WATER_REF_TABLE_CHLORIDES = 6
WATER_CHLORIDE_FORMULA_ROW_INDICES = (5, 6)
WATER_REF_TABLE_HARDNESS = 7
WATER_REF_TABLE_CALCIUM = 8
WATER_REF_TABLE_MAGNESIUM = 9
WATER_REF_TABLE_ALKALINITY = 10
WATER_REF_MICRO_METADATA_INDEX = 99
WATER_REF_MICRO_OBSERVATION_INDEX = 99

WATER_WORKSHEET_FORMULAS: dict[str, tuple[int, list[int]]] = {
    "tds": (WATER_REF_TABLE_TDS, [4, 5]),
    "chlorides": (WATER_REF_TABLE_CHLORIDES, list(WATER_CHLORIDE_FORMULA_ROW_INDICES)),
    "total_alkalinity": (WATER_REF_TABLE_ALKALINITY, [4, 5]),
    "magnesium": (WATER_REF_TABLE_MAGNESIUM, [1]),
    "total_hardness": (WATER_REF_TABLE_HARDNESS, [4, 5]),
    "calcium_ca": (WATER_REF_TABLE_CALCIUM, [4, 5]),
    "calcium_caco3": (WATER_REF_TABLE_CALCIUM, [6, 7]),
}

WATER_WORKSHEET_READINGS: dict[str, tuple[int, list[tuple[int, str]]]] = {
    "odor": (WATER_REF_TABLE_PHYSICAL, [(1, "odor_obs")]),
    "turbidity": (WATER_REF_TABLE_PHYSICAL, [(2, "turbidity")]),
    "ph": (WATER_REF_TABLE_PHYSICAL, [(3, "ph_value")]),
    "conductivity": (WATER_REF_TABLE_PHYSICAL, [(4, "conductivity")]),
    "tds": (WATER_REF_TABLE_TDS, [(1, "w"), (2, "w1"), (3, "w2")]),
    "chlorides": (
        WATER_REF_TABLE_CHLORIDES,
        [(1, "v3"), (2, "v1"), (3, "v2"), (4, "n")],
    ),
    "total_alkalinity": (WATER_REF_TABLE_ALKALINITY, [(1, "v"), (2, "a"), (3, "n")]),
    "total_hardness": (WATER_REF_TABLE_HARDNESS, [(1, "volume"), (2, "a"), (3, "b")]),
    "calcium_ca": (WATER_REF_TABLE_CALCIUM, [(1, "volume"), (2, "a"), (3, "b")]),
    "calcium_caco3": (WATER_REF_TABLE_CALCIUM, [(1, "volume"), (2, "a"), (3, "c")]),
}

WATER_SUMMARY_ROWS: dict[int, str] = {
    1: "ph",
    2: "tds",
    3: "chlorides",
    4: "total_alkalinity",
    5: "conductivity",
    6: "total_hardness",
    7: "calcium_ca",
    8: "calcium_caco3",
    9: "magnesium",
    10: "odor",
    11: "turbidity",
}

# These tests no longer share a Fehling worksheet. Their template tables are
# always removed; each test is inserted from its uploaded Word layout.
FOOD_SUGAR_TEMPLATE_KEYS = frozenset(
    {
        "added_sugar",
        "total_sugar",
        "invert_sugar",
        "reducing_sugar",
        "sucrose",
    }
)

FOOD_PRUNE_BLOCKS: list[tuple[list[int], list[str], list[str]]] = [
    ([2], ["appearance"], ["APPEARANCE"]),
    ([3], ["moisture"], ["MOISTURE"]),
    ([4], ["total_ash_wet"], ["TOTAL ASH"]),
    ([5], ["total_fat"], ["TOTAL FAT", "FAT"]),
    ([6, 7], ["protein"], ["PROTEIN"]),
    ([8], ["acid_insoluble_ash"], ["ASH INSOLUBLE", "INSOLUBLE"]),
    ([9], ["crude_fibre"], ["CRUDE FIBRE", "CRUDE FIBER", "FIBRE", "FIBER"]),
    ([10], ["added_sugar", "total_sugar"], ["SUGAR"]),
    ([11], ["total_ash"], ["ASH W/W"]),
    ([12], ["added_color"], ["ADDED COLOR"]),
    ([13], ["extraneous_matter"], ["EXTRANEOUS"]),
    ([14], ["invert_sugar", "reducing_sugar", "sucrose"], ["REDUCING", "INVERT"]),
    ([15], ["sulphated_ash"], ["SULPHATED"]),
    ([16], ["sulphur_dioxide"], ["SULPHUR", "SO2"]),
]

WATER_PRUNE_BLOCKS: list[tuple[list[int], list[str], list[str]]] = [
    ([WATER_REF_TABLE_PHYSICAL], ["odor", "turbidity", "ph", "conductivity"], []),
    ([WATER_REF_TABLE_TDS], ["tds"], ["TDS"]),
    ([WATER_REF_TABLE_CHLORIDES], ["chlorides"], ["CHLORIDE"]),
    ([WATER_REF_TABLE_ALKALINITY], ["total_alkalinity"], ["ALKALINITY"]),
    ([WATER_REF_TABLE_MAGNESIUM], ["magnesium"], ["MAGNESIUM"]),
    ([WATER_REF_TABLE_HARDNESS], ["total_hardness"], ["HARDNESS"]),
    ([WATER_REF_TABLE_CALCIUM], ["calcium_ca", "calcium_caco3"], ["CALCIUM"]),
]

WATER_REF_PHYSICAL_TABLE_INDEX = WATER_REF_TABLE_PHYSICAL
WATER_REF_REPEAT_HEADER_INDICES: list[int] = []
WATER_REF_WORKSHEET_3COL_INDICES = [
    WATER_REF_TABLE_TDS,
    WATER_REF_TABLE_CHLORIDES,
    WATER_REF_TABLE_ALKALINITY,
    WATER_REF_TABLE_MAGNESIUM,
    WATER_REF_TABLE_HARDNESS,
    WATER_REF_TABLE_CALCIUM,
]

WATER_SECTION_TITLE_REF_TABLE: list[tuple[tuple[str, ...], int]] = [
    (("TDS",), WATER_REF_TABLE_TDS),
    (("CHLORIDE", "CHLORIDES"), WATER_REF_TABLE_CHLORIDES),
    (("ALKALINITY",), WATER_REF_TABLE_ALKALINITY),
    (("MAGNESIUM",), WATER_REF_TABLE_MAGNESIUM),
    (("HARDNESS",), WATER_REF_TABLE_HARDNESS),
    (("CALCIUM",), WATER_REF_TABLE_CALCIUM),
]

FOOD_PARAGRAPH_FORMULA_TESTS = frozenset({"protein", "carbohydrate", "calories"})
NUTRITION_PARAGRAPH_FORMULA_TESTS = FOOD_PARAGRAPH_FORMULA_TESTS

PROTOCOL_HEADER_FONT = ("Cambria", 10)
RESULT_TABLE_TITLE_FONT = ("Cambria", 13)
TABLE_HEADER_FONT = ("Cambria", 11)
TABLE_DATA_FONT = ("Cambria", 10)

WATER_BODY_FONT = "Arial"
WATER_PROTOCOL_HEADER_FONT = ("Arial", 10)
WATER_RESULT_TITLE_FONT = ("Arial", 13)
WATER_TABLE_HEADER_FONT = ("Arial", 11)
WATER_TABLE_DATA_FONT = ("Arial", 10)
WATER_HEADER_FILL = "2C3E50"
WATER_HEADER_TEXT_COLOR = "FFFFFF"
WATER_ZEBRA_FILL = "F3F4F6"
WATER_BORDER_COLOR = "D0D0D0"
WATER_DISCLAIMER_COLOR = "6B7280"

WATER_WORKSHEET_COL_WIDTHS_TWIPS = [
    int(Inches(0.60).twips),
    int(Inches(4.40).twips),
    int(Inches(1.50).twips),
]

WATER_CHEMICAL_FORMULA_KEYS = frozenset(
    {
        "tds",
        "chlorides",
        "total_alkalinity",
        "magnesium",
        "total_hardness",
        "calcium_ca",
        "calcium_caco3",
    }
)

_WATER_STRUCT_SPACING_TWIPS = int(Pt(2).twips)

SUMMARY_HEADER_LABELS = ("Sr No.", "Parameter", "Method", "Result", "Unit")
OBSERVATION_TABLE_HEADING = "OBSERVATION TABLE :"
