"""Championship sprint tests for paper-matrix inspector & structural warn-first auditor."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"


def test_inspect_extracts_units_tables_and_erratum_cues(tmp_path: Path) -> None:
    inp = tmp_path / "input"
    inp.mkdir()
    (inp / "doc1.md").write_text(
        "P1: DOI 10.1000/pm.1. Table 1 reports 92.5% removal at 10 mg/L, pH 7.0, 25 °C (erratum applied).",
        encoding="utf-8",
    )
    out = tmp_path / "inv.json"
    r = subprocess.run([sys.executable, str(SCRIPTS / "inspect_inputs.py"), str(inp), "--out", str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    inv = json.loads(out.read_text(encoding="utf-8"))
    f0 = inv["files"][0]
    assert "mg/L" in f0["units_detected"]
    assert "Table 1" in f0["table_captions"]
    assert "erratum" in f0["version_or_erratum_cues"]
    assert any("version_or_erratum_cues_detected" in w for w in inv["warnings"])


def test_audit_warns_missing_row_provenance_and_ambiguous_zero_exit_zero(tmp_path: Path) -> None:
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "pm-champ", "output_contract": ["case_id", "matrix"]}), encoding="utf-8")
    res = tmp_path / "result.json"
    res.write_text(
        json.dumps({
            "case_id": "pm-champ",
            "matrix": [
                {"paper": "A", "value": 0},
                {"paper": "B", "source_document_id": "doc1", "locator": "Table 1", "value": 92.5, "unit": "%"},
            ],
            "comparability": "comparable subset checked; conflict noted.",
        }),
        encoding="utf-8",
    )
    r = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(res)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
    rep = json.loads(r.stdout)
    assert rep["status"] == "pass"
    assert rep["metrics"]["rows_missing_provenance"] == 1
    assert rep["metrics"]["ambiguous_zero_cells"] == 1
    assert any("row_missing_provenance" in w for w in rep["warnings"])
    assert any("ambiguous_zero_cell" in w for w in rep["warnings"])
