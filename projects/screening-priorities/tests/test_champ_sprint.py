"""Championship sprint tests for screening-priorities inspector and warn-first auditor."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"


def test_inspect_detects_reviewer_disagreements_and_near_duplicates(tmp_path: Path) -> None:
    inp = tmp_path / "input"
    inp.mkdir()
    (inp / "pool.csv").write_text(
        "id,title,abstract,year,doi,reviewer_1,reviewer_2,access\n"
        "p1,Neural Quality Estimation for Machine Translation Preprint,arXiv v1 draft,2023,,include,exclude,open\n"
        "p2,Neural Quality Estimation for Machine Translation Journal Edition,Published version,2024,10.1000/qe.1,include,include,paywall\n",
        encoding="utf-8",
    )
    out = tmp_path / "inv.json"
    r = subprocess.run([sys.executable, str(SCRIPTS / "inspect_inputs.py"), str(inp), "--out", str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    inv = json.loads(out.read_text(encoding="utf-8"))
    assert inv["total_reviewer_disagreements"] == 1
    pool = inv["candidate_pools"][0]
    assert pool["reviewer_disagreements"][0]["id"] == "p1"
    assert len(pool["near_duplicate_title_groups"]) == 1
    assert "p2" in pool["access_gap_cue_ids"]


def test_audit_warns_false_exclusion_and_rank_regression_exit_zero(tmp_path: Path) -> None:
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "sp-champ", "output_contract": ["case_id", "ranked", "excluded"]}), encoding="utf-8")
    res = tmp_path / "result.json"
    res.write_text(
        json.dumps({
            "case_id": "sp-champ",
            "ranked": [
                {"id": "p1", "rank": 2, "rationale": "Direct match on target task."},
                {"id": "p2", "rank": 1, "rationale": "Direct match with full data."},
            ],
            "excluded": [
                {"id": "p3", "rationale": "Missing abstract and paywall restricted."},
            ],
            "notes": "Tie cutoff at k=2 documented.",
        }),
        encoding="utf-8",
    )
    r = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(res)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
    rep = json.loads(r.stdout)
    assert rep["status"] == "pass"
    assert rep["metrics"]["false_exclusion_risks"] == 1
    assert rep["metrics"]["rank_order_issues"] == 1
    assert any("false_exclusion_missing_info" in w for w in rep["warnings"])
    assert any("non-monotonic rank" in w for w in rep["warnings"])
