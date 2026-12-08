"""
Realistic analyst form inputs for integration / app_preview tests.

Shared by app-flow document preview and protocol workflow tests (not Streamlit UI).
"""

from __future__ import annotations

from typing import Any

from services.protocols.test_catalog import (
    JAGGERY_TEST_KEYS,
    MICRO_TEST_KEYS,
    WATER_MICRO_TEST_KEYS,
    WATER_TEST_KEYS,
    default_water_micro_procedure,
)


def water_micro_observation_sheet() -> dict[str, Any]:
    """Required water micro worksheet fields for both Coliform and E. coli."""
    return {
        "coliform_volume_ml": "100",
        "ecoli_volume_ml": "100",
        "incubation_from": "27/07/2026",
        "incubation_to": "28/07/2026",
        "pink_colonies": "Not Observed",
        "oxidase": "Negative",
        "blue_colonies": "Not observed",
        "coliform_result": "Absent",
        "ecoli_result": "Absent",
    }


def water_analyst_inputs() -> dict[str, dict[str, Any]]:
    proc_tc = default_water_micro_procedure("water_total_coliform")
    proc_ec = default_water_micro_procedure("water_e_coli")
    return {
        "ph": {"ph_value": "7.320"},
        "tds": {"w": "100", "w1": "10.0", "w2": "10.185"},
        "chlorides": {"v3": "50", "v1": "26.0", "v2": "0", "n": "0.01"},
        "total_alkalinity": {"v": "100", "a": "1.9", "n": "0.02"},
        "conductivity": {"conductivity": "285"},
        "total_hardness": {"volume": "50", "a": "6.0", "b": "1.0"},
        "calcium_ca": {"volume": "50", "a": "1.425", "b": "1.0"},
        "calcium_caco3": {"volume": "50", "a": "1.425", "c": "2.0"},
        "magnesium": {},
        "odor": {"odor_obs": "Agreeable"},
        "turbidity": {"turbidity": "0.8"},
        "water_total_coliform": {
            **water_micro_observation_sheet(),
            "procedure": proc_tc,
        },
        "water_e_coli": {
            **water_micro_observation_sheet(),
            "procedure": proc_ec,
        },
    }


def water_test_input_order() -> list[str]:
    return list(WATER_TEST_KEYS) + list(WATER_MICRO_TEST_KEYS)


def micro_analyst_inputs() -> dict[str, dict[str, Any]]:
    return {
        "total_plate_count": {"result_value": "3.0 x 10³ cfu/gm"},
        "t_coliform": {"result_value": "Absent"},
        "e_coli": {"result_value": "Absent"},
        "salmonella": {"result_value": "Absent"},
        "staphylococcus_aureus": {"result_value": "Absent"},
        "yeast_and_mould": {"result_value": "< 10 cfu/gm"},
    }


def jaggery_analyst_inputs() -> dict[str, dict[str, Any]]:
    moisture_pct = 3.53
    w_sample = 5.0
    w1_moisture = 55.0
    w2_moisture = round(w1_moisture - moisture_pct * w_sample / 100.0, 4)

    def _ash(dry_pct: float) -> dict[str, Any]:
        wet = dry_pct * (100.0 - moisture_pct) / 100.0
        w1 = 45.0958
        w2 = round(w1 + wet * w_sample / 100.0, 4)
        return {
            "w1": w1,
            "before_ign": round(w1 + w_sample, 4),
            "w": w_sample,
            "after_ign": w2,
            "w2": w2,
            "moisture_pct": moisture_pct,
        }

    extraneous_wet = 0.15 * (100.0 - moisture_pct) / 100.0
    w_filter = 1.0120
    w_matter = round(w_filter + extraneous_wet * w_sample / 100.0, 4)
    invert_wet = 93.08 * (100.0 - moisture_pct) / 100.0
    invert_wt = 5.0180
    invert_br = 10.0
    invert_conc = round(invert_wet * invert_wt * invert_br / (250.0 * 100.0), 4)
    reducing_wet = 11.69 * (100.0 - moisture_pct) / 100.0
    reducing_wt = 5.0180
    reducing_br = 10.0
    reducing_conc = round(reducing_wet * reducing_wt * reducing_br / (250.0 * 10.0), 4)
    so2_wt = 25.0180
    so2_ug = round(8.35 * so2_wt / 10.0, 4)

    raw: dict[str, dict[str, Any]] = {
        "moisture": {
            "empty_dish": 50.0,
            "w1": w1_moisture,
            "w": w_sample,
            "after_dry": w2_moisture,
            "w2": w2_moisture,
        },
        "total_ash": _ash(1.22),
        "acid_insoluble_ash": _ash(0.17),
        "added_color": {"color_result": "Absent"},
        "extraneous_matter": {
            "w": w_sample,
            "w2_filter": w_filter,
            "w1_matter": w_matter,
            "moisture_pct": moisture_pct,
        },
        "invert_sugar": {
            "sample_wt": invert_wt,
            "fehling_invert": 25.0,
            "br_invert": invert_br,
            "sugar_conc": invert_conc,
            "moisture_pct": moisture_pct,
        },
        "reducing_sugar": {
            "sample_wt": reducing_wt,
            "fehling_reducing": 25.0,
            "br_reducing": reducing_br,
            "sugar_conc": reducing_conc,
            "moisture_pct": moisture_pct,
        },
        "sucrose": {},
        "sulphated_ash": _ash(1.22),
        "sulphur_dioxide": {"sample_wt": so2_wt, "ug_so4": so2_ug},
    }
    return {k: raw[k] for k in JAGGERY_TEST_KEYS if k in raw and k != "appearance"}


# Back-compat aliases for imports that used private names on e2e_app_flow.
_jaggery_analyst_inputs = jaggery_analyst_inputs
_water_analyst_inputs = water_analyst_inputs
_micro_analyst_inputs = micro_analyst_inputs
