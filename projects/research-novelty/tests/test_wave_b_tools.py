import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def test_inspect_inputs_builds_prior_art_matrix_seed(tmp_path):
    inp = tmp_path / "input"
    inp.mkdir()
    records = {
        "records": [
            {"id": "r1", "canonical_work": "10.1000/work-a", "title": "GNN on QM9 (2023)", "text": "MAE metric on QM9. Limitation: small sample. Gap: understudied."},
            {"id": "r2", "canonical_work": "10.1000/work-a", "title": "GNN journal (2024)", "text": "Baseline comparison using RMSE."},
            {"id": "r3", "canonical_work": "10.1000/work-b", "title": "Transformer benchmark (2025)", "text": "F1 score on GLUE."},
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
    assert inv["summary"]["prior_art_matrix_rows"] >= 3
    r1 = next(row for row in inv["prior_art_matrix_seed"] if row["record_id"] == "r1")
    assert "gnn" in r1["methods"] and "QM9" in r1["datasets"] and "MAE" in r1["metrics"]
    assert any("duplicate_records" in w for w in inv["warnings"])
    assert any("shared_dois_across_files" in w for w in inv["warnings"])


def test_audit_output_warn_first_vs_contract_error(tmp_path):
    inp = tmp_path / "input"
    inp.mkdir()
    (inp / "papers.md").write_text("Source paper 10.1000/real-work discusses baseline X.", encoding="utf-8")
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "nov-01", "output_contract": {"status": {"type": "string"}, "decision": {"type": "string"}}}), encoding="utf-8")

    # Domain warnings (overclaim + unverified DOI + missing pillars) -> MUST exit 0 with warnings!
    warn_out = tmp_path / "warn.json"
    warn_out.write_text(
        json.dumps({"case_id": "nov-01", "status": "ok", "decision": "first in the world; see 10.9999/invented"}),
        encoding="utf-8",
    )
    rw = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(warn_out), "--materials", str(inp)], capture_output=True, text=True)
    assert rw.returncode == 0, rw.stdout
    rep = json.loads(rw.stdout)
    assert any("overclaim" in w for w in rep["warnings"])
    assert any("dois_not_verbatim" in w for w in rep["warnings"])

    # Provable contract failure -> MUST exit 1!
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"case_id": "wrong", "status": "TODO"}), encoding="utf-8")
    rb = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(bad)], capture_output=True, text=True)
    assert rb.returncode == 1
