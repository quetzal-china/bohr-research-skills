import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def test_inspect_inputs_detects_duplicate_records_and_shared_dois(tmp_path):
    inp = tmp_path / "input"
    inp.mkdir()
    records = {
        "records": [
            {"id": "r1", "canonical_work": "10.1000/work-a", "text": "preprint"},
            {"id": "r2", "canonical_work": "10.1000/work-a", "text": "journal"},
            {"id": "r3", "canonical_work": "10.1000/work-b", "text": "other"},
        ]
    }
    (inp / "corpus.json").write_text(json.dumps(records), encoding="utf-8")
    (inp / "note.md").write_text("See 10.1000/work-a for baseline.", encoding="utf-8")
    (inp / "case.json").write_text(json.dumps({"case_id": "nov-demo", "output_contract": ["status", "matrix"]}), encoding="utf-8")
    out = tmp_path / "inv.json"
    proc = subprocess.run([sys.executable, str(SCRIPTS / "inspect_inputs.py"), str(inp), "--out", str(out)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    inv = json.loads(out.read_text(encoding="utf-8"))
    assert inv["summary"]["detected_record_count"] == 3
    assert inv["summary"]["detected_unique_works"] == 2
    assert any("duplicate_records" in w for w in inv["warnings"])
    assert any("shared_dois_across_files" in w for w in inv["warnings"])


def test_audit_output_catches_overclaims_and_fake_dois(tmp_path):
    inp = tmp_path / "input"
    inp.mkdir()
    (inp / "papers.md").write_text("Source paper 10.1000/real-work discusses baseline X.", encoding="utf-8")
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "nov-01", "output_contract": {"status": {"type": "string"}, "decision": {"type": "string"}}}), encoding="utf-8")
    good = tmp_path / "good.json"
    good.write_text(
        json.dumps({
            "case_id": "nov-01",
            "status": "partial",
            "decision": "narrow_scope with falsifiable pilot hypothesis against baseline 10.1000/real-work in prior-art matrix; feasibility assumption pending data audit; gap bounded to corpus.",
        }),
        encoding="utf-8",
    )
    ok = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(good), "--materials", str(inp)], capture_output=True, text=True)
    assert ok.returncode == 0, ok.stdout

    bad = tmp_path / "bad.json"
    bad.write_text(
        json.dumps({
            "case_id": "nov-01",
            "status": "ok",
            "decision": "This is the first in the world, nobody has ever studied it; see 10.9999/invented.",
        }),
        encoding="utf-8",
    )
    r = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(bad), "--materials", str(inp)], capture_output=True, text=True)
    assert r.returncode == 1
    rep = json.loads(r.stdout)
    assert any("over-claim" in e for e in rep["errors"])
    assert any("DOI" in e for e in rep["errors"])
