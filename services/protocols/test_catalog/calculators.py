def _calc_appearance(inputs: dict, _ctx: dict) -> tuple[str, Optional[float]]:
    text = str(inputs.get("appearance_obs") or "").strip()
    if not text:
        raise ValueError("Missing value: appearance_obs")
    return text, None
def _calc_moisture(inputs: dict, _ctx: dict) -> tuple[str, Optional[float]]:
    # Moisture % = (W1 - W2) * 100 / W
    w1 = _f(inputs, "w1")
    w2 = _f(inputs, "w2")
    w = _f(inputs, "w")
    if w == 0:
        raise ValueError("Sample weight W cannot be zero")
    moisture = _round((w1 - w2) * 100.0 / w)
    return f"{moisture}", moisture
def _calc_total_ash(inputs: dict, ctx: dict) -> tuple[str, Optional[float]]:
    # Ash % = (W2 - W1) * 100 / W
    # Dry basis = Ash * 100 / (100 - moisture)
    w1 = _f(inputs, "w1")
    w2 = _f(inputs, "w2")
    w = _f(inputs, "w")
    if w == 0:
        raise ValueError("Sample weight W cannot be zero")
    ash = (w2 - w1) * 100.0 / w
    moisture = _resolve_moisture(inputs, ctx, "moisture")
    if (100.0 - moisture) == 0:
        raise ValueError("Invalid moisture for dry-basis conversion")
    dry = _round(ash * 100.0 / (100.0 - moisture))
    return f"{dry}", dry
def _calc_acid_insoluble(inputs: dict, ctx: dict) -> tuple[str, Optional[float]]:
    w1 = _f(inputs, "w1")
    w2 = _f(inputs, "w2")
    w = _f(inputs, "w")
    if w == 0:
        raise ValueError("Sample weight W cannot be zero")
    insol = (w2 - w1) * 100.0 / w
    moisture = _resolve_moisture(inputs, ctx, "moisture")
    dry = _round(insol * 100.0 / (100.0 - moisture))
    return f"{dry}", dry
def _calc_added_color(inputs: dict, _ctx: dict) -> tuple[str, Optional[float]]:
    val = str(inputs.get("color_result") or "").strip()
    if not val:
        raise ValueError("Missing value: color_result")
    return val, None
def _calc_extraneous(inputs: dict, ctx: dict) -> tuple[str, Optional[float]]:
    # Extraneous % = (W1 - W2) * 100 / W ; dry basis with moisture
    w = _f(inputs, "w")
    w2 = _f(inputs, "w2_filter")
    w1 = _f(inputs, "w1_matter")
    if w == 0:
        raise ValueError("Sample weight W cannot be zero")
    ext = (w1 - w2) * 100.0 / w
    moisture = _resolve_moisture(inputs, ctx, "moisture")
    dry = _round(ext * 100.0 / (100.0 - moisture))
    return f"{dry}", dry
def _sugar_percent(
    concentration: float,
    sample_wt: float,
    br: float,
    factor: float = 100.0,
) -> float:
    # Concentration(g) * 250 * factor / (Wt * B.R.)
    # Invert uses factor=100; reducing uses factor=10 (Jaggery protocol).
    if sample_wt == 0 or br == 0:
        raise ValueError("Sample weight and B.R. must be non-zero")
    return concentration * 250.0 * factor / (sample_wt * br)
def _calc_invert_sugar(inputs: dict, ctx: dict) -> tuple[str, Optional[float]]:
    conc = _f(inputs, "sugar_conc")
    w = _f(inputs, "sample_wt")
    br = _f(inputs, "br_invert")
    wet = _sugar_percent(conc, w, br, factor=100.0)
    moisture = _resolve_moisture(inputs, ctx, "moisture")
    dry = _round(wet * 100.0 / (100.0 - moisture))
    return f"{dry}", dry
def _calc_reducing_sugar(inputs: dict, ctx: dict) -> tuple[str, Optional[float]]:
    conc = _f(inputs, "sugar_conc")
    w = _f(inputs, "sample_wt")
    br = _f(inputs, "br_reducing")
    # Protocol: Conc × 250 × 10 / (Wt × B.R.), then dry basis
    wet = _sugar_percent(conc, w, br, factor=10.0)
    moisture = _resolve_moisture(inputs, ctx, "moisture")
    dry = _round(wet * 100.0 / (100.0 - moisture))
    return f"{dry}", dry
def _calc_sucrose(inputs: dict, ctx: dict) -> tuple[str, Optional[float]]:
    # Sucrose (dry) = (Invert sugar − Reducing sugar) × 0.95
    inv = ctx.get("invert_sugar")
    red = ctx.get("reducing_sugar")
    if inv is None and str(inputs.get("invert_dry") or "").strip():
        inv = _f(inputs, "invert_dry")
    if red is None and str(inputs.get("reducing_dry") or "").strip():
        red = _f(inputs, "reducing_dry")
    if inv is None or red is None:
        raise ValueError(
            "Need invert_sugar and reducing_sugar results "
            "(save those tests first, or enter invert_dry / reducing_dry)"
        )
    sucrose = _round((inv - red) * 0.95)
    return f"{sucrose}", sucrose
def _calc_sulphated_ash(inputs: dict, ctx: dict) -> tuple[str, Optional[float]]:
    w1 = _f(inputs, "w1")
    w2 = _f(inputs, "w2")
    w = _f(inputs, "w")
    if w == 0:
        raise ValueError("Sample weight W cannot be zero")
    ash = (w2 - w1) * 100.0 / w
    moisture = _resolve_moisture(inputs, ctx, "moisture")
    dry = _round(ash * 100.0 / (100.0 - moisture))
    return f"{dry}", dry
def _calc_so2(inputs: dict, _ctx: dict) -> tuple[str, Optional[float]]:
    # ppm = (µg SO4 from graph * 10) / wt of sample
    ug = _f(inputs, "ug_so4")
    wt = _f(inputs, "sample_wt")
    if wt == 0:
        raise ValueError("Sample weight cannot be zero")
    ppm = _round(ug * 10.0 / wt, 1)
    return f"{ppm}", ppm
def _recorded_reading(
    inputs: dict,
    key: str,
    places: int,
) -> tuple[str, Optional[float]]:
    """Plain number, or a limit such as <1 stored with no numeric value."""
    from services.number_format import parse_comparison_result

    raw = inputs.get(key)
    if raw is None or str(raw).strip() == "":
        raise ValueError(f"Missing value: {key}")
    text = str(raw).strip()
    shown = parse_comparison_result(text)
    if shown is not None:
        return shown, None
    try:
        val = _round(float(text), places)
    except (TypeError, ValueError) as exc:
        raise ValueError("Enter a number or a limit such as <1") from exc
    return f"{val}", val
def _calc_ph(inputs: dict, _ctx: dict) -> tuple[str, Optional[float]]:
    return _recorded_reading(inputs, "ph_value", 2)
def _calc_tds(inputs: dict, _ctx: dict) -> tuple[str, Optional[float]]:
    w = _f(inputs, "w")
    w1 = _f(inputs, "w1")
    w2 = _f(inputs, "w2")
    if w == 0:
        raise ValueError("Volume of sample W cannot be zero")
    tds = _round((w2 - w1) * 1000.0 * 1000.0 / w, 1)
    return f"{tds}", tds
def _calc_chlorides(inputs: dict, _ctx: dict) -> tuple[str, Optional[float]]:
    v3 = _f(inputs, "v3")
    v1 = _f(inputs, "v1")
    v2 = _f(inputs, "v2")
    n = _f(inputs, "n")
    if v3 == 0:
        raise ValueError("Volume V3 cannot be zero")
    result = _round((v1 - v2) * n * 35.45 * 1000.0 / v3, 1)
    return f"{result}", result
def _calc_total_alkalinity(inputs: dict, _ctx: dict) -> tuple[str, Optional[float]]:
    v = _f(inputs, "v")
    a = _f(inputs, "a")
    n = _f(inputs, "n")
    if v == 0:
        raise ValueError("Volume V cannot be zero")
    result = _round(a * n * 50000.0 / v, 1)
    return f"{result}", result
def _calc_conductivity(inputs: dict, _ctx: dict) -> tuple[str, Optional[float]]:
    return _recorded_reading(inputs, "conductivity", 1)
def _calc_total_hardness(inputs: dict, _ctx: dict) -> tuple[str, Optional[float]]:
    volume = _f(inputs, "volume")
    a = _f(inputs, "a")
    b = _f(inputs, "b")
    if volume == 0:
        raise ValueError("Sample volume cannot be zero")
    result = _round(a * b * 1000.0 / volume, 1)
    return f"{result}", result
def _calc_calcium_ca(inputs: dict, _ctx: dict) -> tuple[str, Optional[float]]:
    volume = _f(inputs, "volume")
    a = _f(inputs, "a")
    b = _f(inputs, "b")
    if volume == 0:
        raise ValueError("Sample volume cannot be zero")
    result = _round(a * b * 1000.0 / volume, 1)
    return f"{result}", result
def _calc_calcium_caco3(inputs: dict, _ctx: dict) -> tuple[str, Optional[float]]:
    volume = _f(inputs, "volume")
    a = _f(inputs, "a")
    c = _f(inputs, "c")
    if volume == 0:
        raise ValueError("Sample volume cannot be zero")
    result = _round(a * c * 1000.0 / volume, 1)
    return f"{result}", result
def _calc_magnesium(inputs: dict, ctx: dict) -> tuple[str, Optional[float]]:
    hardness = ctx.get("total_hardness")
    calcium_caco3 = ctx.get("calcium_caco3")
    if hardness is None and str(inputs.get("total_hardness") or "").strip():
        hardness = _f(inputs, "total_hardness")
    if calcium_caco3 is None and str(inputs.get("calcium_caco3") or "").strip():
        calcium_caco3 = _f(inputs, "calcium_caco3")
    if hardness is None or calcium_caco3 is None:
        raise ValueError(
            "Need total_hardness and calcium_caco3 results "
            "(save those tests first, or enter overrides)"
        )
    result = _round((hardness - calcium_caco3) * 0.243, 1)
    return f"{result}", result
def _calc_odor(inputs: dict, _ctx: dict) -> tuple[str, Optional[float]]:
    text = str(inputs.get("odor_obs") or "").strip()
    if not text:
        raise ValueError("Missing value: odor_obs")
    return text, None
def _calc_turbidity(inputs: dict, _ctx: dict) -> tuple[str, Optional[float]]:
    return _recorded_reading(inputs, "turbidity", 1)
MICRO_ANSWER_MODE_VALUE = "value"
MICRO_ANSWER_MODE_QUANTITATIVE = "quantitative"
MICRO_ANSWER_MODE_QUALITATIVE = "qualitative"
_SUPERSCRIPT_DIGITS = "⁰¹²³⁴⁵⁶⁷⁸⁹"
def _int_to_superscript(exp: int) -> str:
    if exp == 0:
        return "⁰"
    sign = "⁻" if exp < 0 else ""
    n = abs(exp)
    chars: list[str] = []
    while n:
        chars.append(_SUPERSCRIPT_DIGITS[n % 10])
        n //= 10
    return sign + "".join(reversed(chars))
def format_micro_quantitative_scientific(product: float) -> str:
    """Format colony count × dilution as e.g. 3.0 x 10³."""
    if product == 0:
        return "0"
    if product < 0:
        raise ValueError("Quantitative product cannot be negative")
    import math

    exp = int(math.floor(math.log10(product)))
    mantissa = product / (10**exp)
    mantissa = round(mantissa, 1)
    if mantissa >= 10:
        mantissa = 1.0
        exp += 1
    return f"{mantissa:.1f} x 10{_int_to_superscript(exp)}"
def _format_typed_micro_scientific(comparator: str, mantissa: str, exp: int) -> str:
    """Keep the typed mantissa and render the exponent as a superscript."""
    return f"{comparator}{mantissa} x 10{_int_to_superscript(exp)}"
def _superscript_exp_to_int(sup: str) -> int | None:
    plain = sup.translate(str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻", "0123456789-"))
    if not plain or plain == "-":
        return None
    try:
        return int(plain)
    except ValueError:
        return None
def _micro_result_with_unit(formatted: str, unit: str | None) -> str:
    text = (unit or "").strip()
    if text:
        return f"{formatted} {text}"
    return formatted
def normalize_micro_result_text(text: str) -> str:
    """Turn 3.0*10^3, 3.0 x 10^3, or 3.0e3 into 3.0 x 10³.

    The mantissa is kept as typed. A leading comparator is kept.
    A trailing unit such as cfu/gm stays after the superscript.
    Plain results such as Absent or < 10 are unchanged.
    """
    import re

    raw = text.strip()
    if not raw:
        return raw
    # "1. 0" and "1 .0" are the same mantissa. Leave non-scientific text as typed.
    compact = re.sub(r"(?<=\d)\s*\.\s*(?=\d)", ".", raw)
    cmp_man = r"(?P<cmp><=|>=|≤|≥|<|>)?\s*(?P<man>\d+(?:\.\d+)?)"
    unit = r"(?:\s+(?P<unit>[A-Za-zµμ][A-Za-z0-9/µμ.%]*))?"
    already = re.fullmatch(
        rf"\s*{cmp_man}\s*[x×X]\s*10\s*(?P<sup>[⁰¹²³⁴⁵⁶⁷⁸⁹⁻]+){unit}\s*",
        compact,
    )
    if already:
        exp = _superscript_exp_to_int(already.group("sup"))
        if exp is not None:
            return _micro_result_with_unit(
                _format_typed_micro_scientific(
                    already.group("cmp") or "",
                    already.group("man"),
                    exp,
                ),
                already.group("unit"),
            )
    sci = re.fullmatch(
        rf"\s*{cmp_man}\s*[*x×X]\s*10\s*\^\s*(?P<exp>[+-]?\d+){unit}\s*",
        compact,
    )
    if sci:
        return _micro_result_with_unit(
            _format_typed_micro_scientific(
                sci.group("cmp") or "",
                sci.group("man"),
                int(sci.group("exp")),
            ),
            sci.group("unit"),
        )
    enot = re.fullmatch(
        rf"\s*{cmp_man}\s*[eE]\s*(?P<exp>[+-]?\d+){unit}\s*",
        compact,
    )
    if enot:
        return _micro_result_with_unit(
            _format_typed_micro_scientific(
                enot.group("cmp") or "",
                enot.group("man"),
                int(enot.group("exp")),
            ),
            enot.group("unit"),
        )
    return raw
def _calc_micro_result(inputs: dict, _ctx: dict) -> tuple[str, Optional[float]]:
    """Micro tests: value, quantitative (colony × dilution), or qualitative."""
    mode = str(inputs.get("answer_mode") or MICRO_ANSWER_MODE_VALUE).strip().lower()
    if mode == MICRO_ANSWER_MODE_QUANTITATIVE:
        colony_raw = str(inputs.get("colony_count") or "").strip()
        dilution_raw = str(inputs.get("dilution_factor") or "").strip()
        if not colony_raw:
            raise ValueError("Missing value: colony_count")
        if not dilution_raw:
            raise ValueError("Missing value: dilution_factor")
        try:
            colony = float(colony_raw)
            dilution = float(dilution_raw)
        except ValueError as exc:
            raise ValueError(
                "Number of Colony and Dilution Factor must be numeric"
            ) from exc
        if colony < 0 or dilution < 0:
            raise ValueError(
                "Number of Colony and Dilution Factor must be zero or positive"
            )
        return format_micro_quantitative_scientific(colony * dilution), None
    if mode == MICRO_ANSWER_MODE_QUALITATIVE:
        choice = str(inputs.get("qualitative_result") or "").strip()
        if choice not in ("Present", "Absent"):
            raise ValueError("Missing value: qualitative_result")
        return choice, None
    text = str(
        inputs.get("result_value") or inputs.get("result_obs") or ""
    ).strip()
    if not text:
        raise ValueError("Missing value: result_value")
    return normalize_micro_result_text(text), None
WATER_TOTAL_COLIFORM_DEFAULT_PROCEDURE = (
    "Filter 100 ml of the Water sample to be using a membrane filter on "
    "membrane filter assembly. Place the filter on the HiCrome Coliform agar "
    "media Petri Plates. Incubate at 37° C for 48 hrs. After Incubation take "
    "Kovac's Indole Reagent put it on colonies 2-3 drops if pink to converted "
    "cherry red color then biochemical indole confirmatory test in the total "
    "coliform is present if color is not changes total coliform is absent"
)
WATER_E_COLI_DEFAULT_PROCEDURE = (
    "Filter 100 ml of the Water sample to be using a membrane filter on "
    "membrane filter assembly\n"
    "Place the filter on the HiCrome Coliform agar medium Petri Plate\n"
    "Incubate at 37°C for 48 hrs\n"
    "After Incubation take Kovac's Indole Reagent put it on colonies 2-3 drops "
    "Blue color colonies to see on plates then E. coli is present"
)
WATER_MICRO_DEFAULT_PROCEDURES: dict[str, str] = {
    "water_total_coliform": WATER_TOTAL_COLIFORM_DEFAULT_PROCEDURE,
    "water_e_coli": WATER_E_COLI_DEFAULT_PROCEDURE,
}
def default_water_micro_procedure(test_key: str) -> str:
    """Return the catalog default procedure text for a water micro test."""
    return WATER_MICRO_DEFAULT_PROCEDURES.get(test_key, "")
def _calc_water_micro_choice(inputs: dict, key: str) -> tuple[str, Optional[float]]:
    val = str(inputs.get(key) or "").strip()
    if val not in ("Present", "Absent"):
        raise ValueError(f"Missing value: {key}")
    return val, None
def _calc_water_coliform(inputs: dict, _ctx: dict) -> tuple[str, Optional[float]]:
    return _calc_water_micro_choice(inputs, "coliform_result")
def _calc_water_e_coli(inputs: dict, _ctx: dict) -> tuple[str, Optional[float]]:
    return _calc_water_micro_choice(inputs, "ecoli_result")
def _calc_total_ash_wet(inputs: dict, _ctx: dict) -> tuple[str, Optional[float]]:
    w1 = _f(inputs, "w1")
    w2 = _f(inputs, "w2")
    w = _f(inputs, "w")
    if w == 0:
        raise ValueError("Sample weight W cannot be zero")
    ash = _round((w2 - w1) * 100.0 / w)
    return f"{ash}", ash
def _calc_total_fat(inputs: dict, _ctx: dict) -> tuple[str, Optional[float]]:
    w = _f(inputs, "w")
    w1 = _f(inputs, "w1")
    w2 = _f(inputs, "w2")
    if w == 0:
        raise ValueError("Sample weight W cannot be zero")
    fat = _round((w2 - w1) * 100.0 / w)
    return f"{fat}", fat
def _calc_protein(inputs: dict, _ctx: dict) -> tuple[str, Optional[float]]:
    # Reference: Nitrogen = 0.014 × N(titrant) × (BR blank − BR sample) × 100 / W
    #            Protein = Nitrogen × Factor
    w = _f(inputs, "w")
    titrant = protein_titrant_from(inputs)
    norm_key = protein_normality_key(titrant)
    norm_label = protein_normality_label(titrant)
    if not str(inputs.get(norm_key) or "").strip():
        raise ValueError(f"Normality of {norm_label} is required when titrant is {titrant}")
    n_titrant = _f(inputs, norm_key)
    br_blank = _f(inputs, "br_blank")
    br_sample = _f(inputs, "br_sample")
    n_factor = _f(inputs, "n_factor")
    if w == 0:
        raise ValueError("Sample weight W cannot be zero")
    method = protein_method_from(inputs)
    burette = protein_burette_difference(br_blank, br_sample, method)
    nitrogen = 0.014 * n_titrant * burette * 100.0 / w
    protein = _round(nitrogen * n_factor)
    return f"{protein}", protein
def _macro_from_ctx_or_inputs(
    inputs: dict,
    ctx: dict,
    ctx_key: str,
    input_key: str,
) -> Optional[float]:
    if ctx.get(ctx_key) is not None:
        return float(ctx[ctx_key])
    if str(inputs.get(input_key) or "").strip():
        return _f(inputs, input_key)
    return None
def _calc_carbohydrate(inputs: dict, ctx: dict) -> tuple[str, Optional[float]]:
    # Reference: 100 − (Moisture + Ash + Fat + Protein)
    moisture = _macro_from_ctx_or_inputs(inputs, ctx, "moisture", "moisture_pct")
    protein = _macro_from_ctx_or_inputs(inputs, ctx, "protein", "protein_pct")
    fat = _macro_from_ctx_or_inputs(inputs, ctx, "total_fat", "fat_pct")
    ash = _macro_from_ctx_or_inputs(inputs, ctx, "total_ash_wet", "ash_pct")
    if None in (moisture, protein, fat, ash):
        raise ValueError(
            "Need Moisture, Protein, Total Fat, and Total Ash results "
            "(save those first, or enter overrides)"
        )
    carb = _round(100.0 - moisture - protein - fat - ash)
    return f"{carb}", carb
def _calc_calories(inputs: dict, ctx: dict) -> tuple[str, Optional[float]]:
    # IS 9487: 4×(protein+carbohydrate) + 9×fat (Kcal/100g)
    protein = _macro_from_ctx_or_inputs(inputs, ctx, "protein", "protein_pct")
    carb = _macro_from_ctx_or_inputs(inputs, ctx, "carbohydrate", "carb_pct")
    fat = _macro_from_ctx_or_inputs(inputs, ctx, "total_fat", "fat_pct")
    if None in (protein, carb, fat):
        raise ValueError(
            "Need Protein, Carbohydrate, and Total Fat results "
            "(save those first, or enter overrides)"
        )
    kcal = _round(4.0 * (protein + carb) + 9.0 * fat, 1)
    return f"{kcal}", kcal
def _calc_crude_fibre(inputs: dict, _ctx: dict) -> tuple[str, Optional[float]]:
    w = _f(inputs, "w")
    w1 = _f(inputs, "w1")
    w2 = _f(inputs, "w2")
    if w == 0:
        raise ValueError("Sample weight W cannot be zero")
    fibre = _round((w2 - w1) * 100.0 / w)
    return f"{fibre}", fibre
def _calc_food_sugar(inputs: dict, ctx: dict, *, factor: float) -> tuple[str, Optional[float]]:
    conc = _f(inputs, "sugar_conc")
    w = _f(inputs, "sample_wt")
    br = _f(inputs, "br")
    wet = _sugar_percent(conc, w, br, factor=factor)
    moisture = _resolve_moisture(inputs, ctx, "moisture")
    dry = _round(wet * 100.0 / (100.0 - moisture))
    return f"{dry}", dry
def _calc_added_sugar(inputs: dict, ctx: dict) -> tuple[str, Optional[float]]:
    # Reducing sugar (dry, factor 10), then sucrose = (Total sugar − reducing) × 0.95.
    # Sample weight and concentration may be copied from the saved Total Sugar test.
    if not str(inputs.get("sugar_conc") or "").strip() or not str(inputs.get("sample_wt") or "").strip():
        raise ValueError(
            "Need sample weight and concentration from Total Sugar "
            "(save Total Sugar first, or enter them)"
        )
    conc = _f(inputs, "sugar_conc")
    w = _f(inputs, "sample_wt")
    br = _f(inputs, "br")
    wet = _sugar_percent(conc, w, br, factor=10.0)
    moisture = _resolve_moisture(inputs, ctx, "moisture")
    if (100.0 - moisture) == 0:
        raise ValueError("Invalid moisture for dry-basis conversion")
    reducing_dry = _round(wet * 100.0 / (100.0 - moisture))
    if str(inputs.get("total_sugar_dry") or "").strip():
        invert_dry = _f(inputs, "total_sugar_dry")
    elif ctx.get("total_sugar") is not None:
        invert_dry = float(ctx["total_sugar"])
    else:
        raise ValueError(
            "Need Total Sugar result (save Total Sugar first, or enter total_sugar_dry)"
        )
    sucrose = _round((invert_dry - reducing_dry) * 0.95)
    return f"{sucrose}", sucrose
def _calc_total_sugar(inputs: dict, ctx: dict) -> tuple[str, Optional[float]]:
    return _calc_food_sugar(inputs, ctx, factor=100.0)
