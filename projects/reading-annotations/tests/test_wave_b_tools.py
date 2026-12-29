import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def test_inspect_inputs_detects_exact_duplicates(tmp_path):
    inp = tmp_path / "input"
    inp.mkdir()
    (inp / "doc_a.txt").write_text("identical bytes", encoding="utf-8")
    (inp / "doc_b_alias.txt").write_text("identical bytes", encoding="utf-8")
    (inp / "case.json").write_text(json.dumps({"case_id": "ra-1", "output_contract": ["status"]}), encoding="utf-8")
    out = tmp_path / "inv.json"
    p = subprocess.run([sys.executable, str(SCRIPTS / "inspect_inputs.py"), str(inp), "--out", str(out)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    inv = json.loads(out.read_text(encoding="utf-8"))
    assert inv["summary"]["duplicate_hash_groups"] == 1
    assert any("exact_duplicate_files" in w for w in inv["warnings"])


def test_audit_output_warn_first_contract_only(tmp_path):
    inp = tmp_path / "input"
    inp.mkdir()
    (inp / "notes.md").write_text("note", encoding="utf-8")
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "ra-1", "output_contract": {"status": {"type": "string"}}}), encoding="utf-8")
    # Valid contract but missing heuristic keywords -> MUST exit 0 with warnings!
    warn_ok = tmp_path / "ok.json"
    warn_ok.write_text(json.dumps({"case_id": "ra-1", "status": "ok"}), encoding="utf-8")
    r_ok = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(warn_ok), "--materials", str(inp)], capture_output=True, text=True)
    assert r_ok.returncode == 0, r_ok.stdout
    rep_ok = json.loads(r_ok.stdout)
    assert len(rep_ok["warnings"]) >= 1

    # Hard contract error -> MUST exit 1
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"case_id": "wrong", "status": "TODO"}), encoding="utf-8")
    r_bad = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(bad)], capture_output=True, text=True)
    assert r_bad.returncode == 1
