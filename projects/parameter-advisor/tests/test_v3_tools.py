"""Tests for v3 direct-input parameter inspector and direct-output feasibility/contract auditor."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import audit_output as aud  # noqa: E402
import inspect_param_inputs as insp  # noqa: E402


def test_inspect_param_inputs_finds_plans_grids_budget_and_safety(tmp_path: Path):
    mat = tmp_path / "materials"
    mat.mkdir()
    (mat / "grid.json").write_text(json.dumps({
        "parameters": {"panels": [8, 16, 32], "method": ["midpoint", "trapezoid"]},
        "plans": [{"id": "plan-v1"}, {"id": "plan-v2"}, {"id": "plan-v3"}],
        "budgets": {"max_calls": 33},
    }), encoding="utf-8")
    (mat / "pricing.csv").write_text("item,unit_cost,budget_limit\ngpu_hour,12,100\n", encoding="utf-8")
    (mat / "safety.md").write_text("Plan A safety threshold: max temp 80 C. Forbidden: high pressure + thin wall.\n", encoding="utf-8")

    rep = insp.inspect_param_inputs(mat)
    s = rep["summary"]
    assert s["total_files"] == 3
    assert s["structured_parameter_files"] == 1
    assert s["budget_or_cost_files"] >= 2
    assert s["safety_or_constraint_files"] >= 1


def test_audit_output_pass_and_bound_budget_fault_injection(tmp_path: Path):
    case_path = tmp_path / "case.json"
    case_path.write_text(json.dumps({
        "case_id": "pa-01",
        "output_contract": {
            "required_fields": ["case_id", "status", "recommendation", "validation_plan"],
            "fields": {
                "case_id": {"type": "string"},
                "status": {"type": "string", "enum": ["recommended", "infeasible", "partial"]},
                "recommendation": {"type": "object"},
                "validation_plan": {"type": "object"},
            },
        },
    }), encoding="utf-8")

    good = tmp_path / "good.json"
    good.write_text(json.dumps({
        "case_id": "pa-01",
        "status": "recommended",
        "recommendation": {
            "panels": {"value": 32, "min": 8, "max": 64},
            "total_cost": 32, "budget_limit": 33,
            "feasible_count": 3, "total_candidates": 10,
        },
        "validation_plan": {"control": "midpoint baseline", "safety_sign_off": "required"},
    }), encoding="utf-8")
    ok = aud.audit_output(case_path, good)
    assert ok["status"] == "PASS" and ok["warning_count"] == 0

    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({
        "case_id": "pa-01",
        "status": "recommended",
        "recommendation": {
            "temp_c": {"recommended": 95, "min": 20, "max": 80},
            "total_cost": 150, "budget_limit": 100,
            "feasible_count": 12, "total_candidates": 10,
            "note": "TODO verify later",
        },
    }), encoding="utf-8")
    res = aud.audit_output(case_path, bad)
    codes = {x["code"] for x in res["fix_items"]}
    warn_codes = {x["code"] for x in res["warnings"]}
    assert res["status"] == "FAIL"
    assert {"missing_contract_field", "literal_placeholder"} <= codes
    assert {"parameter_above_max", "budget_exceeded", "feasible_exceeds_total"} <= warn_codes

    proc = subprocess.run(
        [sys.executable, "-B", str(SCRIPTS / "audit_output.py"),
         "--case", str(case_path), "--output", str(bad)],
        capture_output=True, text=True, encoding="utf-8",
    )
    assert proc.returncode == 1
