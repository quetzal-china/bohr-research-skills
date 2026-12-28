"""Round-4 adversarial edge-case tests for literature-normalize."""
from __future__ import annotations

import math
from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import normalize_units as nu  # noqa: E402


def test_r4_5_case_prefix_temp_delta_iqr_lod_and_eu_decimal():
    # mW vs MW case-sensitive scaling (1e9x)
    assert math.isclose(nu.convert_unit(1.0, "MW", "mW"), 1e9, rel_tol=1e-9)
    # Suspicious 'MM' routes to needs_review instead of silent coercion
    mm_trap = nu.normalize_record({"id": "R1", "raw_value": "5", "unit": "MM", "target_unit": "mM"})
    assert mm_trap["status"] == "needs_review" and "mM" in mm_trap["reason"]

    # Temperature delta vs absolute offset
    abs_t = nu.normalize_record({"id": "R2", "raw_value": "25", "unit": "°C", "target_unit": "K"})
    delta_t = nu.normalize_record({"id": "R3", "raw_value": "5", "unit": "°C", "target_unit": "K", "temperature_mode": "delta"})
    assert math.isclose(abs_t["value"], 298.15, abs_tol=1e-6)
    assert math.isclose(delta_t["value"], 5.0, abs_tol=1e-6)

    # IQR interval conversion
    iqr = nu.normalize_record({"id": "R4", "raw_value": "12.5 [IQR 10.0–15.0]", "unit": "mM", "target_unit": "µM"})
    assert iqr["status"] == "normalized_interval"
    assert math.isclose(iqr["value"], 12500.0) and math.isclose(iqr["interval_low"], 10000.0) and math.isclose(iqr["interval_high"], 15000.0)

    # <LOD preserved + EU decimal comma
    lod = nu.normalize_record({"id": "R5", "raw_value": "<0,5", "unit": "mg", "target_unit": "µg", "decimal_style": "eu"})
    assert lod["status"] == "censored" and lod["operator"] == "<" and math.isclose(lod["value"], 500.0)

    # Ambiguous 3-digit comma triggers needs_review in auto mode
    amb = nu.normalize_record({"id": "R6", "raw_value": "1,234", "unit": "mg", "target_unit": "mg"})
    assert amb["status"] == "needs_review"
