import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def test_r4_inspect_manuscript_detects_subgroup_phacking_and_internal_n_conflict(tmp_path):
    mat = tmp_path / "materials"
    mat.mkdir()
    (mat / "paper.md").write_text(
        "# Abstract\nWe enrolled total n = 120 patients in an observational study and found a marginally significant post-hoc subgroup effect (p = 0.048).\n"
        "# Methods\nThe overall cohort included total n = 95 patients.\n",
        encoding="utf-8",
    )
    out = tmp_path / "inspect.json"
    proc = subprocess.run([sys.executable, str(SCRIPTS / "inspect_manuscript.py"), "--materials", str(mat), "--out", str(out)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    rep = json.loads(out.read_text(encoding="utf-8"))
    st = rep["documents"][0]["structure"]
    assert st["subgroup_or_multiple_testing_cues_count"] >= 1
    assert st["control_and_baseline_cues_count"] == 0
    assert len(st["internal_numeric_discrepancies"]) == 1
    assert st["internal_numeric_discrepancies"][0]["values"] == [95, 120]


def test_r4_check_arguments_catches_hidden_assumptions_phacking_missing_controls_and_uncalibrated_severity(tmp_path):
    claims = [
        {
            "id": "C1",
            "claim": "This observational subgroup (p = 0.045) proves that treatment always improves survival for all patients.",
            "evidence": "post-hoc subgroup analysis in Table 2",
            "severity": "high",
        }
    ]
    inp = tmp_path / "claims.json"
    inp.write_text(json.dumps({"claims": claims}), encoding="utf-8")
    proc = subprocess.run([sys.executable, str(SCRIPTS / "check_arguments.py"), str(inp)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    rep = json.loads(proc.stdout)
    assert len(rep["hidden_assumptions"]) == 1
    assert len(rep["subgroup_phacking_risks"]) == 1
    assert len(rep["missing_controls"]) == 1
    assert len(rep["uncalibrated_severity"]) == 1
    assert any("hidden_unstated_assumptions" in w for w in rep["warnings"])
    assert any("subgroup_phacking_risk" in w for w in rep["warnings"])
    assert any("missing_baseline_or_control" in w for w in rep["warnings"])
    assert any("uncalibrated_high_severity" in w for w in rep["warnings"])


def test_r4_audit_output_warns_uncalibrated_high_severity_exit_zero(tmp_path):
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "ar-r4", "output_contract": {"status": "string"}}), encoding="utf-8")
    out = tmp_path / "result.json"
    out.write_text(
        json.dumps({
            "case_id": "ar-r4",
            "status": "ok",
            "findings": [{"id": "F1", "status": "issue", "severity": "high", "revision": "Soften causal phrasing."}],
        }),
        encoding="utf-8",
    )
    proc = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(out)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout
    rep = json.loads(proc.stdout)
    assert any(w["code"] == "uncalibrated_high_severity" for w in rep["warnings"])
