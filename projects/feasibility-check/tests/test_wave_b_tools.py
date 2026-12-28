import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def test_inspect_inputs_detects_versions_and_constraints(tmp_path):
    inp = tmp_path / "input"
    inp.mkdir()
    (inp / "plan.md").write_text("Plan v1 budget USD 500 deadline 2 days booking slot.", encoding="utf-8")
    (inp / "case.json").write_text(json.dumps({"case_id": "fc-1", "output_contract": ["status"]}), encoding="utf-8")
    out = tmp_path / "inv.json"
    p = subprocess.run([sys.executable, str(SCRIPTS / "inspect_inputs.py"), str(inp), "--out", str(out)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    inv = json.loads(out.read_text(encoding="utf-8"))
    assert "v1" in inv["summary"]["versions_mentioned"]


def test_audit_output_warn_first(tmp_path):
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "fc-1", "output_contract": {"status": {"type": "string"}}}), encoding="utf-8")
    ok = tmp_path / "ok.json"
    ok.write_text(json.dumps({"case_id": "fc-1", "status": "partial"}), encoding="utf-8")
    r_ok = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(ok)], capture_output=True, text=True)
    assert r_ok.returncode == 0, r_ok.stdout
    assert json.loads(r_ok.stdout)["warnings"]

    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"case_id": "wrong", "status": "ok"}), encoding="utf-8")
    r_bad = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(bad)], capture_output=True, text=True)
    assert r_bad.returncode == 1
