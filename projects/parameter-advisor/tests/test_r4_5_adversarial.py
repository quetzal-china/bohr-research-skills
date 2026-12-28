"""Round-4 adversarial edge-case tests for parameter-advisor."""
from __future__ import annotations

from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import pareto_sensitivity as ps  # noqa: E402


def test_r4_5_soft_vs_hard_constraints_oom_trap_and_budget_tiers():
    payload = {
        "objectives": {"error": "min", "cost": "min"},
        "constraints": {"cost": {"min": 1.0, "max": 100.0}, "temp": {"min": 20.0, "max": 80.0}},
        "soft_constraints": {"temp": {"max": 60.0}},
        "observed_domain": {"temp": [20.0, 70.0]},
        "budget_field": "cost",
        "candidates": [
            {"id": "C1", "cost": 65.0, "temp": 65.0, "error": 0.02, "units": {"cost": "USD"}},
            {"id": "C2", "cost": 95.0, "temp": 75.0, "error": 0.01, "units": {"cost": "USD"}},
            {"id": "C3", "cost": 6500.0, "temp": 40.0, "error": 0.005, "units": {"cost": "cents"}},
        ],
    }
    rep = ps.analyze(payload)
    # C1 and C2 remain feasible (soft constraint miss does NOT disqualify!)
    assert rep["summary"]["feasible_count"] == 2
    assert rep["summary"]["soft_penalty_count"] == 2
    assert rep["summary"]["extrapolation_count"] == 1  # C2 temp=75 > observed max 70
    assert rep["summary"]["unit_or_oom_alerts"] >= 2  # mixed units + >=50x cost jump
    assert len(rep["budget_sensitivity"]) == 3
    # At 70% budget (70.0), only C1 fits; at 100% (100.0), C2 wins on min error
    by_tier = {t["tier_frac"]: t["best_id"] for t in rep["budget_sensitivity"]}
    assert by_tier[1.0] == "C2" and by_tier[0.70] == "C1"
