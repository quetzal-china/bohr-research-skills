import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def test_r4_inspect_inputs_extracts_cpc_subclasses_npl_bridge_and_post_filing_dates(tmp_path):
    inp = tmp_path / "input"
    inp.mkdir()
    (inp / "target.txt").write_text(
        "Target Patent US11234567B2\nIPC: H01M 10/0525, C01G 53/00\nPriority date: 2021-05-10\n",
        encoding="utf-8",
    )
    (inp / "cited.txt").write_text(
        "Cited Ref WO2023001122A1\nPublication date: 2023-01-15\nNPL: 10.1038/s41560-022-00123-4 and arXiv:2208.01234\n",
        encoding="utf-8",
    )
    out = tmp_path / "inv.json"
    proc = subprocess.run([sys.executable, str(SCRIPTS / "inspect_inputs.py"), str(inp), "--out", str(out)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    inv = json.loads(out.read_text(encoding="utf-8"))
    assert "H01M" in inv["summary"]["cpc_ipc_subclasses"]
    assert "C01G" in inv["summary"]["cpc_ipc_subclasses"]
    assert inv["summary"]["npl_bridge_count"] >= 2
    assert inv["summary"]["earliest_priority_or_filing_date"] == "2021-05-10"
    assert inv["summary"]["potential_post_filing_count"] == 1
    assert any("potential_post_filing_dates" in w for w in inv["warnings"])


def test_r4_audit_flags_post_filing_prior_art_leakage_and_unseparated_npl_warn_only(tmp_path):
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "pt-r4", "output_contract": {"status": {"type": "string"}}}), encoding="utf-8")
    out = tmp_path / "result.json"
    out.write_text(
        json.dumps({
            "case_id": "pt-r4",
            "status": "ok",
            "legal_status": "unknown (not legal advice)",
            "source": "USPTO page 1",
            "filing_date": "2021-05-10",
            "records": ["US11234567B2", "10.1038/s41560-022-00123-4"],
            "prior_art": [
                {"id": "WO2023001122A1", "date": "2023-01-15"},
                {"id": "US10999888B1", "date": "2020-02-01"},
            ],
        }),
        encoding="utf-8",
    )
    proc = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(out)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout
    rep = json.loads(proc.stdout)
    assert rep["metrics"]["post_filing_prior_art_leakages"] == 1
    assert any("post_filing_prior_art_leakage" in w for w in rep["warnings"])
    assert any("npl_vs_patent_unseparated" in w for w in rep["warnings"])
    assert any("identifier_types_unseparated" in w for w in rep["warnings"])
