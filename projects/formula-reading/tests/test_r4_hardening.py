"""Round-4 adversarial hardening tests for formula-reading."""
from __future__ import annotations

from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import verify_formula as vf  # noqa: E402


def test_r4_sign_factor2_nondim_redefinition_and_bc_ic():
    spec = {
        "symbol_dims": {
            "rho": [1, -3, 0, 0, 0, 0, 0],
            "U": [0, 1, -1, 0, 0, 0, 0],
            "L": [0, 1, 0, 0, 0, 0, 0],
            "mu": [1, -1, -1, 0, 0, 0, 0],
            "k": [0, -1, 0, 0, 0, 0, 0],
        },
        "equations": [
            {"id": "eq1", "lhs": "rho * U * L / mu", "rhs": "1", "is_differential": True},
            {"id": "eq2", "lhs": "k", "rhs": "k", "symbol_dims": {"k": [1, 2, -2, 0, -1, 0, 0]}},
        ],
        "nondim_groups": [
            {"name": "Re", "expr": "rho * U * L / mu"},
            {"name": "BadPi", "expr": "rho * U / mu"},
        ],
        "evaluations": [
            {"label": "sign_flip", "lhs": "-0.5 * m * v**2", "rhs": "0.5 * m * v**2", "values": {"m": 2.0, "v": 3.0}},
            {"label": "missing_half", "lhs": "m * v**2", "rhs": "0.5 * m * v**2", "values": {"m": 2.0, "v": 3.0}},
        ],
    }
    rep = vf.verify_spec(spec)
    assert rep["status"] == "issues_found"
    assert rep["nondim_group_checks"][0]["status"] == "dimensionless"
    assert rep["nondim_group_checks"][1]["status"] == "not_dimensionless"
    assert len(rep["symbol_redefinitions"]) == 1 and rep["symbol_redefinitions"][0]["symbol"] == "k"
    assert len(rep["bc_ic_warnings"]) == 1
    traps = {e["label"]: e.get("likely_trap", "") for e in rep["boundary_evaluations"]}
    assert "sign_flip_trap" in traps["sign_flip"]
    assert "factor_of_2_trap" in traps["missing_half"]
