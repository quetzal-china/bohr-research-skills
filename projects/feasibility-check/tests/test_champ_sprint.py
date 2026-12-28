"""Championship sprint tests for feasibility-check inspector & 7-category warn-first auditor."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"


def test_inspect_surfaces_missing_quote_approval_and_exclusive_resource(tmp_path: Path) -> None:
    inp = tmp_path / "input"
    inp.mkdir()
    (inp / "plan_v2.md").write_text(
        "Plan v2 budget cap: $5000, runtime 18 hours.\n"
        "Calibration vendor: quote pending for optical filter.\n"
        "IRB safety sign-off: approval pending from lab director.\n"
        "Spectrometer booking window: exclusive instrument time slot 10:00-14:00.\n",
        encoding="utf-8",
    )
    out = tmp_path / "inv.json"
    r = subprocess.run([sys.executable, str(SCRIPTS / "inspect_inputs.py"), str(inp), "--out", str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    inv = json.loads(out.read_text(encoding="utf-8"))
    assert inv["summary"]["missing_quote_count"] >= 1
    assert inv["summary"]["pending_approval_count"] >= 1
    assert inv["summary"]["exclusive_resource_cues_count"] >= 1
    assert len(inv["numeric_constraint_lines"]) >= 1
    assert any("missing_quote_cues_detected" in w for w in inv["warnings"])


def test_audit_warn_first_seven_categories_and_zero_quote_risk(tmp_path: Path) -> None:
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "fc-champ", "output_contract": ["case_id", "verdict"]}), encoding="utf-8")
    res = tmp_path / "result.json"
    res.write_text(
        json.dumps({
            "case_id": "fc-champ",
            "verdict": "conditional_revise",
            "note": "Missing quote assumed 0 for draft estimate.",
        }),
        encoding="utf-8",
    )
    r = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(res)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
    rep = json.loads(r.stdout)
    assert rep["status"] == "pass"
    assert any("missing_quote_treated_as_zero_risk" in w for w in rep["warnings"])
    assert rep["metrics"]["has_verdict_or_remedy"] is True
    assert rep["metrics"]["has_equipment_or_materials"] is False
