import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def test_inspect_inputs_finds_dois_and_bracket_cites(tmp_path):
    inp = tmp_path / "input"
    inp.mkdir()
    (inp / "ms.md").write_text("Claim supported by [1, 2] and 10.1000/cite1.", encoding="utf-8")
    out = tmp_path / "inv.json"
    p = subprocess.run([sys.executable, str(SCRIPTS / "inspect_inputs.py"), str(inp), "--out", str(out)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    inv = json.loads(out.read_text(encoding="utf-8"))
    assert "10.1000/cite1" in inv["summary"]["unique_dois"]


def test_audit_output_warn_first(tmp_path):
    inp = tmp_path / "input"
    inp.mkdir()
    (inp / "src.md").write_text("Known 10.1000/real.", encoding="utf-8")
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "ca-1", "output_contract": {"status": {"type": "string"}}}), encoding="utf-8")
    ok = tmp_path / "ok.json"
    ok.write_text(json.dumps({"case_id": "ca-1", "status": "ok", "ref": "10.1000/other"}), encoding="utf-8")
    r_ok = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(ok), "--materials", str(inp)], capture_output=True, text=True)
    assert r_ok.returncode == 0, r_ok.stdout
    assert any("dois_not_verbatim" in w for w in json.loads(r_ok.stdout)["warnings"])

    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"case_id": "wrong", "status": "ok"}), encoding="utf-8")
    r_bad = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(bad)], capture_output=True, text=True)
    assert r_bad.returncode == 1
