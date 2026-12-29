import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def test_inspect_inputs_extracts_patents_ipc_and_dois(tmp_path):
    inp = tmp_path / "input"
    inp.mkdir()
    (inp / "corpus.md").write_text("US2020123456A1, IPC A61K 31/00, paper 10.1000/abc123.", encoding="utf-8")
    (inp / "facsimile.pdf").write_bytes(b"%PDF-1.4\n")
    out = tmp_path / "inv.json"
    p = subprocess.run([sys.executable, str(SCRIPTS / "inspect_inputs.py"), str(inp), "--out", str(out)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    inv = json.loads(out.read_text(encoding="utf-8"))
    assert "US2020123456A1" in inv["summary"]["patent_ids_seen"]
    assert "10.1000/abc123" in inv["summary"]["dois_seen"]
    assert inv["summary"]["pdf_count"] == 1


def test_audit_output_warn_first_overclaim_and_contract(tmp_path):
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "pt-1", "output_contract": {"status": {"type": "string"}}}), encoding="utf-8")
    ok = tmp_path / "ok.json"
    ok.write_text(json.dumps({"case_id": "pt-1", "status": "partial", "note": "exhaustive family claim"}), encoding="utf-8")
    r_ok = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(ok)], capture_output=True, text=True)
    assert r_ok.returncode == 0, r_ok.stdout
    assert any("overclaim" in w for w in json.loads(r_ok.stdout)["warnings"])

    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"case_id": "wrong", "status": "ok"}), encoding="utf-8")
    r_bad = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(bad)], capture_output=True, text=True)
    assert r_bad.returncode == 1
