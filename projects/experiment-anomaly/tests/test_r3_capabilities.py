"""Round-3 verification tests for experiment-anomaly IQR/MAD outliers, drift, missingness & confounder scan."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"


def test_r3_iqr_mad_outliers_drift_batch_shift_and_confounder_audit(tmp_path: Path) -> None:
    inp = tmp_path / "input"
    inp.mkdir()
    (inp / "assay.csv").write_text(
        "batch,time,signal,drift_val\n"
        "B1,1,10.1,1.0\n"
        "B1,2,10.2,2.0\n"
        "B1,3,9.9,3.0\n"
        "B1,4,10.0,4.0\n"
        "B1,5,10.3,5.0\n"
        "B2,6,10.1,6.0\n"
        "B2,7,10.2,NA\n"
        "B2,8,10.0,NA\n"
        "B2,9,99.5,9.0\n"
        "B2,10,10.1,10.0\n",
        encoding="utf-8",
    )
    out_inv = tmp_path / "inv.json"
    r1 = subprocess.run([sys.executable, str(SCRIPTS / "inspect_inputs.py"), str(inp), "--out", str(out_inv)], capture_output=True, text=True)
    assert r1.returncode == 0, r1.stderr
    inv = json.loads(out_inv.read_text(encoding="utf-8"))
    scan = inv["files"][0]["anomaly_scan"]
    assert "batch" in scan["confounder_columns"]
    assert any(o["column"] == "signal" and o["value"] == 99.5 for o in scan["outlier_candidates"])
    assert any(d["column"] == "drift_val" and d["direction"] == "increasing" for d in scan["drift_candidates"])
    assert scan["missing_patterns"]["drift_val"]["max_contiguous_run"] == 2

    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "ea-r3", "output_contract": {"status": {"type": "string"}, "analysis": {"type": "string"}}}), encoding="utf-8")
    res = tmp_path / "res.json"
    res.write_text(json.dumps({"case_id": "ea-r3", "status": "ok", "analysis": "Observed rising trend and outlier at row 10."}), encoding="utf-8")
    r2 = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(res), "--materials", str(inp)], capture_output=True, text=True)
    assert r2.returncode == 0, r2.stdout
    rep = json.loads(r2.stdout)
    assert any("confounder_columns_unaddressed" in w for w in rep["warnings"])
