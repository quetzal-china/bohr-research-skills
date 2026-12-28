"""Round-3 verification tests for patent-trail claim hierarchy, priority timeline & FTO overclaim audit."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"


def test_r3_claim_breakdown_priority_timeline_and_fto_warnings(tmp_path: Path) -> None:
    inp = tmp_path / "input"
    inp.mkdir()
    (inp / "us_patent.txt").write_text(
        "Patent US-11223344-B2 IPC: H01M 10/0525\n"
        "Priority date: 2020-01-15\n"
        "Filing date: 2021-01-10\n"
        "Grant date: 2023-06-20\n"
        "1. A solid-state battery system comprising a garnet separator; and a lithium anode.\n"
        "2. The system of claim 1, wherein the separator has a thickness below 30 microns.\n",
        encoding="utf-8",
    )
    out_inv = tmp_path / "inv.json"
    r1 = subprocess.run([sys.executable, str(SCRIPTS / "inspect_inputs.py"), str(inp), "--out", str(out_inv)], capture_output=True, text=True)
    assert r1.returncode == 0, r1.stderr
    inv = json.loads(out_inv.read_text(encoding="utf-8"))
    assert inv["summary"]["independent_claims_found"] == 1
    assert inv["summary"]["dependent_claims_found"] == 1
    assert len(inv["priority_and_family_timeline"]) == 3
    assert inv["priority_and_family_timeline"][0]["date"] == "2020-01-15"

    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "pt-r3", "output_contract": {"status": {"type": "string"}, "summary": {"type": "string"}}}), encoding="utf-8")
    res = tmp_path / "res.json"
    res.write_text(json.dumps({
        "case_id": "pt-r3",
        "status": "ok",
        "summary": "Claim 1 has clear FTO and no infringement risk.",
    }), encoding="utf-8")
    r2 = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(res)], capture_output=True, text=True)
    assert r2.returncode == 0, r2.stdout
    rep = json.loads(r2.stdout)
    assert any("legal_or_family_overclaim_warning" in w for w in rep["warnings"])
    assert any("claim_hierarchy_unseparated" in w for w in rep["warnings"])
