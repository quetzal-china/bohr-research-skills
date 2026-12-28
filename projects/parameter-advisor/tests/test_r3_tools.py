"""Round-3 tests for parameter-advisor scripts/pareto_sensitivity.py."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skill" / "scripts" / "pareto_sensitivity.py"


def test_pareto_frontier_safety_margins_budget_tiers_and_extrapolation(tmp_path: Path) -> None:
    inp = tmp_path / "grid.json"
    inp.write_text(json.dumps({
        "objectives": {"yield": "max", "cost": "min"},
        "budget_field": "cost",
        "observed_domain": {"temp": [20, 80]},
        "constraints": {"cost": {"min": 0, "max": 100}, "temp": {"min": 20, "max": 100}},
        "candidates": [
            {"id": "A", "temp": 50, "yield": 80, "cost": 60},
            {"id": "B", "temp": 70, "yield": 92, "cost": 80},        # Pareto middle point
            {"id": "C", "temp": 55, "yield": 75, "cost": 70},        # Dominated by A
            {"id": "D", "temp": 95, "yield": 98, "cost": 96},        # Pareto + tight safety margin (<10%) + extrapolation outside [20, 80]
            {"id": "E", "temp": 60, "yield": 88, "cost": 95, "cost_high": 105},  # Conservative bound infeasible!
        ],
    }), encoding="utf-8")

    r = subprocess.run([sys.executable, str(SCRIPT), "--input", str(inp)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    rep = json.loads(r.stdout)
    assert rep["summary"]["feasible_count"] == 4
    assert rep["summary"]["infeasible_count"] == 1
    assert set(rep["pareto_frontier_ids"]) == {"A", "B", "D"}
    assert "C" in rep["dominated_by"]
    assert rep["summary"]["tight_margin_count"] >= 1
    assert rep["summary"]["extrapolation_count"] == 1
    assert len(rep["budget_sensitivity"]) == 3
