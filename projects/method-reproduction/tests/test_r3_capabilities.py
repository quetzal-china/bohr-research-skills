"""Round-3 verification tests for method-reproduction quantitative delta & drift attribution auditor."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"


def test_r3_quantitative_delta_tolerance_and_drift_attribution(tmp_path: Path) -> None:
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "mr-r3", "output_contract": {"status": {"type": "string"}, "comparisons": {"type": "array"}}}), encoding="utf-8")
    res = tmp_path / "res.json"
    res.write_text(json.dumps({
        "case_id": "mr-r3",
        "status": "partial",
        "runtime": "python 3.12",
        "comparisons": [
            {"metric": "rmse", "reported": 0.50, "reproduced": 0.51, "atol": 0.02, "within_tolerance": True, "abs_error": 0.01},
            # Outside tolerance AND falsely claimed within_tolerance=True AND no drift attribution -> soft warnings!
            {"metric": "mae", "reported": 1.00, "reproduced": 1.25, "atol": 0.05, "within_tolerance": True, "abs_error": 0.02},
        ],
    }), encoding="utf-8")

    r = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(res)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
    rep = json.loads(r.stdout)
    assert rep["metrics"]["deltas_checked"] == 2
    assert rep["metrics"]["outside_tolerance_count"] == 1
    assert rep["metrics"]["delta_arithmetic_mismatches"] >= 2
    assert rep["metrics"]["unattributed_drifts"] == 1
    assert any("within_tolerance" in w for w in rep["warnings"])
    assert any("drift attribution" in w for w in rep["warnings"])
