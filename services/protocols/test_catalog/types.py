"""
services/protocols/test_catalog.py
----------------------------------
SHARED library of lab tests + formulas, tagged by sample category.

Reception picks Food / Water / Cattle Feed–Fertilizer; only matching tests
are offered. Selecting "Moisture" always uses the SAME inputs and formula.

Catalog: 19 unified Food tests + 11 Water tests + 6 Micro tests.

Source of names/methods/worksheet fields:
  reference/Basic Nutrition Protocol 2026.docx (Food protocol)
  reference/Water protocol 2025.docx (Water)
  reference/Micro Test Report.htm (Micro)
"""
from __future__ import annotations
from dataclasses import dataclass, field, replace
from typing import Any, Callable, Optional
CATEGORY_FOOD = "food"
CATEGORY_WATER = "water"
CATEGORY_CATTLE_FEED_FERTILIZER = "cattle_feed_fertilizer"
CATEGORY_MICRO = "micro"
SAMPLE_CATEGORIES: dict[str, str] = {
    CATEGORY_FOOD: "Food",
    CATEGORY_WATER: "Water",
    CATEGORY_CATTLE_FEED_FERTILIZER: "Cattle Feed / Fertilizer",
    CATEGORY_MICRO: "Micro",
}
VALID_CATEGORIES = frozenset(SAMPLE_CATEGORIES.keys())
PROTEIN_TITRANT_HCL = "HCl"
PROTEIN_TITRANT_NAOH = "NaOH"
PROTEIN_TITRANTS = (PROTEIN_TITRANT_HCL, PROTEIN_TITRANT_NAOH)
PROTEIN_METHOD_MANUAL = "Manual"
PROTEIN_METHOD_MACHINE = "Machine"
PROTEIN_METHODS = (PROTEIN_METHOD_MANUAL, PROTEIN_METHOD_MACHINE)
FOOD_FORMULA_DISPLAY: dict[str, str] = {
    "moisture": "Moisture % = (W1 - W2) × 100 / W",
    "total_ash_wet": "Ash % = (W2 - W1) × 100 / W",
    "total_fat": "Fat % = (W2 - W1) × 100 / W",
    "carbohydrate": "Carbohydrate (%) = 100 − (Moisture + Ash + Fat + Protein)",
    "calories": "Energy = 4×(protein + carbohydrate) + 9×fat",
    "crude_fibre": "Crude fibre % = (W2 - W1) × 100 / W",
    "added_sugar": (
        "Reducing sugar (%) = Conc × 250 × 10 / (Wt × B.R.) ; "
        "Reducing sugar on dry basis (%) = Reducing sugar × 100 / (100 − Moisture) ; "
        "Added sugar (sucrose, dry) % = (Total sugar − Reducing sugar) × 0.95"
    ),
    "total_sugar": (
        "Total sugar (%) = Conc × 250 × 100 / (Wt × B.R.) ; "
        "Total sugar on dry basis (%) = Total sugar × 100 / (100 − Moisture)"
    ),
}
def protein_titrant_from(inputs: dict[str, Any]) -> str:
    """Return HCl or NaOH; default NaOH for legacy saved rows without titrant."""
    raw = str(inputs.get("titrant") or PROTEIN_TITRANT_NAOH).strip()
    if raw.upper() in ("HCL", "HCl"):
        return PROTEIN_TITRANT_HCL
    return PROTEIN_TITRANT_NAOH
def protein_normality_key(titrant: str) -> str:
    return "n_hcl" if titrant == PROTEIN_TITRANT_HCL else "n_naoh"
def protein_normality_label(titrant: str) -> str:
    return "HCl" if titrant == PROTEIN_TITRANT_HCL else "NaOH"
def protein_method_from(inputs: dict[str, Any]) -> str:
    """Return Machine or Manual. Saved rows without a choice stay Manual."""
    raw = str(inputs.get("protein_method") or "").strip().lower()
    if raw == PROTEIN_METHOD_MACHINE.lower():
        return PROTEIN_METHOD_MACHINE
    return PROTEIN_METHOD_MANUAL
def protein_burette_difference(br_blank: float, br_sample: float, method: str) -> float:
    """Machine uses Sample − Blank. Manual uses Blank − Sample."""
    if method == PROTEIN_METHOD_MACHINE:
        return br_sample - br_blank
    return br_blank - br_sample
def protein_burette_label(method: str) -> str:
    if method == PROTEIN_METHOD_MACHINE:
        return "B.R. Sample − B.R. Blank"
    return "B.R. Blank − B.R. Sample"
def protein_formula_display(
    titrant: str = PROTEIN_TITRANT_NAOH,
    method: str = PROTEIN_METHOD_MANUAL,
) -> str:
    label = protein_normality_label(titrant)
    resolved = protein_method_from({"protein_method": method})
    return (
        f"Nitrogen (%) = 0.014 × N({label}) × ({protein_burette_label(resolved)}) × 100 / W ; "
        "Total Protein (%) = Nitrogen × Factor"
    )
def food_formula_display(test_key: str, inputs: dict[str, Any] | None = None) -> str:
    """Human-readable formula for analyst UI and protocol."""
    if test_key == "protein":
        data = inputs or {}
        return protein_formula_display(
            protein_titrant_from(data),
            protein_method_from(data),
        )
    return FOOD_FORMULA_DISPLAY.get(test_key, "")
nutrition_formula_display = food_formula_display
@dataclass
class InputField:
    """One reading the analyst must enter on a worksheet."""

    key: str           # stored in inputs_json
    label: str         # shown in UI
    unit: str = ""
    required: bool = True
    field_type: str = "number"  # number | text | choice
    choices: list[str] = field(default_factory=list)
    source_test_key: str = ""  # saved test to use when this field is left blank
@dataclass
class LabTest:
    """
    One catalog test — tagged for one or more sample categories.

    Attributes
    ----------
    key : stable id used in DB (e.g. moisture)
    name / method / unit : page-1 summary columns
    formula_display : human-readable formula shown to analyst
    inputs : worksheet fields
    calculate : function(inputs_dict, context) -> (display_str, numeric_or_None)
                context may include prior results (e.g. moisture %) for dry-basis
    categories : sample category keys that may select this test
    accepts_comparison : direct result may be a limit such as <1
    """

    key: str
    name: str
    method: str
    unit: str
    formula_display: str
    inputs: list[InputField]
    calculate: Callable[[dict[str, Any], dict[str, float]], tuple[str, Optional[float]]]
    categories: list[str] = field(default_factory=lambda: [CATEGORY_FOOD])
    accepts_comparison: bool = False
def _f(inputs: dict[str, Any], key: str) -> float:
    """Parse a required numeric input; raises ValueError if missing/invalid."""
    raw = inputs.get(key)
    if raw is None or str(raw).strip() == "":
        raise ValueError(f"Missing value: {key}")
    return float(raw)
def _round(n: float, places: int = 2) -> float:
    return round(n, places)
DRY_BASIS_TEST_KEYS: frozenset[str] = frozenset(
    {
        "total_ash",
        "acid_insoluble_ash",
        "extraneous_matter",
        "invert_sugar",
        "reducing_sugar",
        "sulphated_ash",
        "added_sugar",
        "total_sugar",
    }
)
MOISTURE_CTX_KEY: dict[str, str] = {
    "total_ash": "moisture",
    "acid_insoluble_ash": "moisture",
    "extraneous_matter": "moisture",
    "invert_sugar": "moisture",
    "reducing_sugar": "moisture",
    "sulphated_ash": "moisture",
    "added_sugar": "moisture",
    "total_sugar": "moisture",
}
# Sucrose is (invert − reducing) × 0.95, and both sugars are dry-basis.
SUCROSE_SUPPORTING_KEYS: tuple[str, ...] = (
    "moisture",
    "invert_sugar",
    "reducing_sugar",
)


def supporting_test_keys(requested: list[str] | set[str]) -> list[str]:
    """Working tests a sucrose request needs, excluding ones already requested."""
    keys = set(requested or [])
    if "sucrose" not in keys:
        return []
    return [key for key in SUCROSE_SUPPORTING_KEYS if key not in keys]


def work_test_keys(
    requested: list[str],
    catalog_order: list[str] | None = None,
) -> list[str]:
    """Requested tests plus sucrose's working tests, in catalog order when given."""
    requested = list(requested or [])
    extras = supporting_test_keys(requested)
    if not extras:
        return requested
    combined = list(requested) + extras
    if not catalog_order:
        return combined
    seen = set(combined)
    ordered = [key for key in catalog_order if key in seen]
    ordered.extend(key for key in combined if key not in ordered)
    return ordered
def is_dry_basis_test(test_key: str) -> bool:
    return test_key in DRY_BASIS_TEST_KEYS
def moisture_ctx_key_for(test_key: str) -> Optional[str]:
    return MOISTURE_CTX_KEY.get(test_key)
def _resolve_moisture(
    inputs: dict[str, Any],
    ctx: dict[str, float],
    ctx_key: str = "moisture",
) -> float:
    """Worksheet moisture_pct (editable) overrides saved moisture from context."""
    if str(inputs.get("moisture_pct") or "").strip():
        return _f(inputs, "moisture_pct")
    if ctx.get(ctx_key) is not None:
        return float(ctx[ctx_key])
    raise ValueError(
        "MOISTURE_REQUIRED:Save the Moisture test before calculating this dry-basis test."
    )
def wet_value_for_test(test_key: str, inputs: dict[str, Any]) -> Optional[float]:
    """Intermediate wet-basis value before dry conversion, when applicable."""
    try:
        if test_key in ("total_ash", "acid_insoluble_ash", "sulphated_ash"):
            w1 = _f(inputs, "w1")
            w2 = _f(inputs, "w2")
            w = _f(inputs, "w")
            if w == 0:
                return None
            return round((w2 - w1) * 100.0 / w, 2)
        if test_key == "extraneous_matter":
            w = _f(inputs, "w")
            w2 = _f(inputs, "w2_filter")
            w1 = _f(inputs, "w1_matter")
            if w == 0:
                return None
            return round((w1 - w2) * 100.0 / w, 2)
        if test_key == "invert_sugar":
            return round(
                _sugar_percent(
                    _f(inputs, "sugar_conc"),
                    _f(inputs, "sample_wt"),
                    _f(inputs, "br_invert"),
                    factor=100.0,
                ),
                2,
            )
        if test_key == "reducing_sugar":
            return round(
                _sugar_percent(
                    _f(inputs, "sugar_conc"),
                    _f(inputs, "sample_wt"),
                    _f(inputs, "br_reducing"),
                    factor=10.0,
                ),
                2,
            )
        if test_key == "added_sugar":
            return round(
                _sugar_percent(
                    _f(inputs, "sugar_conc"),
                    _f(inputs, "sample_wt"),
                    _f(inputs, "br"),
                    factor=10.0,
                ),
                2,
            )
        if test_key == "total_sugar":
            return round(
                _sugar_percent(
                    _f(inputs, "sugar_conc"),
                    _f(inputs, "sample_wt"),
                    _f(inputs, "br"),
                    factor=100.0,
                ),
                2,
            )
    except ValueError:
        return None
    return None
