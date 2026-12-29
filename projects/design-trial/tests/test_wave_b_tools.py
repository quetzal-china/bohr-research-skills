import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def test_inspect_inputs_runs_cleanly(tmp_path):
    inp = tmp_path / "input"
    inp.mkdir()
    (inp / "brief.md").write_text("Hypothesis with control baseline, budget USD 300, booking slot.", encoding="utf-8")
    (inp / "case.json").write_text(json.dumps({"case_id": "dt-1", "output_contract": ["status"]}), encoding="utf-8")
    out = tmp_path / "inv.json"
    p = subprocess.run([sys.executable, str(SCRIPTS / "inspect_inputs.py"), str(inp), "--out", str(out)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    assert json.loads(out.read_text(encoding="utf-8"))["case"]["case_id"] == "dt-1"


def test_audit_output_warn_first(tmp_path):
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "dt-1", "output_contract": {"status": {"type": "string"}}}), encoding="utf-8")
    ok = tmp_path / "ok.json"
    ok.write_text(json.dumps({"case_id": "dt-1", "status": "ok"}), encoding="utf-8")
    r_ok = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(ok)], capture_output=True, text=True)
    assert r_ok.returncode == 0, r_ok.stdout
    assert json.loads(r_ok.stdout)["warnings"]

    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"case_id": "wrong", "status": "ok"}), encoding="utf-8")
    r_bad = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(bad)], capture_output=True, text=True)
    assert r_bad.returncode == 1


def test_design_power_calculates_factorial_and_sample_size(tmp_path):
    spec = {
        "factors": {"temp": [20, 40], "dose": [1, 2, 5]},
        "replicates_per_cell": 1,
        "planned_runs": 4,
        "effect_d": 0.8,
        "alpha": 0.05,
        "power": 0.8,
        "controls": {"negative": True},
        "randomized": False,
    }
    sp = tmp_path / "d.json"
    sp.write_text(json.dumps(spec), encoding="utf-8")
    out = tmp_path / "pw.json"
    p = subprocess.run([sys.executable, str(SCRIPTS / "design_power.py"), str(sp), "--out", str(out)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert rep["factorial"]["cells"] == 6
    assert 24 <= rep["power"]["n_per_group_normal_approx"] <= 27
    assert any("incomplete_factorial" in w for w in rep["warnings"])
    assert any("no_replication" in w for w in rep["warnings"])
