"""Unit and fault-injection tests for screening-priorities inspect_inputs.py and audit_output.py."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1] / "skill"
INSPECT = SKILL_DIR / "scripts" / "inspect_inputs.py"
AUDIT = SKILL_DIR / "scripts" / "audit_output.py"


def _run(script: Path, *args: str) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUTF8"] = "1"
    return subprocess.run(
        [sys.executable, "-X", "utf8", str(script), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=30,
        check=False,
    )


def test_inspect_inputs_detects_dupes_missing_abstract_and_budget(tmp_path: Path) -> None:
    (tmp_path / "case.json").write_text(json.dumps({"case_id": "scr-01", "top_k": 5}), encoding="utf-8")
    (tmp_path / "candidates.csv").write_text(
        "id,title,abstract,year,doi\n"
        "P1,Neural QE System,We submit a QE system.,2024,10.1000/qe.1\n"
        "P2,Neural QE System!,Duplicate export of P1.,2024,10.1000/qe.1\n"
        "P3,Preprint v2 Study,,2023,\n",
        encoding="utf-8",
    )
    res = _run(INSPECT, str(tmp_path))
    assert res.returncode == 0, res.stderr
    inv = json.loads(res.stdout)
    assert inv["total_raw_candidates"] == 3
    assert any(h["value"] == 5 for h in inv["budget_k_hints"])
    pool = inv["candidate_pools"][0]
    assert "10.1000/qe.1" in pool["duplicate_dois"]
    assert pool["missing_abstract_count"] == 1
    assert "P3" in pool["version_or_retraction_cue_ids"]


def test_audit_output_contract_and_soft_conservation_warnings(tmp_path: Path) -> None:
    case_p = tmp_path / "case.json"
    case_p.write_text(json.dumps({
        "case_id": "scr-01",
        "output_contract": ["case_id", "included", "excluded", "counts"],
    }), encoding="utf-8")

    out_p = tmp_path / "result.json"
    # 1. Valid output -> exit 0
    out_p.write_text(json.dumps({
        "case_id": "scr-01",
        "included": [{"id": "P1", "reason": "Direct primary QE submission, tie cutoff k=5 noted."}],
        "excluded": [{"id": "P3", "reason": "Excluded with counter-evidence."}],
        "counts": {"raw_total": 3, "representatives": 2, "aliases": 1},
    }), encoding="utf-8")
    r_ok = _run(AUDIT, "--case", str(case_p), "--output", str(out_p))
    assert r_ok.returncode == 0
    assert json.loads(r_ok.stdout)["errors"] == []

    # 2. Tampered case_id / missing key / NaN / placeholder -> exit 1
    out_p.write_text(json.dumps({"case_id": "BAD", "included": [], "excluded": [], "counts": {}}), encoding="utf-8")
    assert _run(AUDIT, "--case", str(case_p), "--output", str(out_p)).returncode == 1

    out_p.write_text(json.dumps({"case_id": "scr-01", "included": []}), encoding="utf-8")
    assert _run(AUDIT, "--case", str(case_p), "--output", str(out_p)).returncode == 1

    out_p.write_text('{"case_id": "scr-01", "included": [NaN], "excluded": [], "counts": {}}', encoding="utf-8")
    assert _run(AUDIT, "--case", str(case_p), "--output", str(out_p)).returncode == 1

    out_p.write_text(json.dumps({"case_id": "scr-01", "included": ["TBD"], "excluded": [], "counts": {}}), encoding="utf-8")
    assert _run(AUDIT, "--case", str(case_p), "--output", str(out_p)).returncode == 1

    # 3. Conservation mismatch + included/excluded overlap -> soft WARN (exit 0)
    out_p.write_text(json.dumps({
        "case_id": "scr-01",
        "included": [{"id": "P1"}],
        "excluded": [{"id": "P1"}],
        "counts": {"raw_total": 5, "representatives": 2, "aliases": 1},
    }), encoding="utf-8")
    r_warn = _run(AUDIT, "--case", str(case_p), "--output", str(out_p))
    assert r_warn.returncode == 0
    rep = json.loads(r_warn.stdout)
    assert any("included_excluded_overlap" in w for w in rep["warnings"])
    assert any("conservation_mismatch" in w for w in rep["warnings"])
