"""Unit and fault-injection tests for literature-normalize inspect_inputs.py and audit_output.py."""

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


def test_inspect_inputs_detects_unit_case_lod_uncert_and_locale(tmp_path: Path) -> None:
    (tmp_path / "extracted.csv").write_text(
        "row_id,entity,value,unit\n"
        '1,SampleA,"1,25",mM\n'
        "2,SampleB,<0.05,MM\n"
        "3,SampleC,12.4 ± 0.8,mM\n"
        "4,SampleD,0,mM\n"
        "5,SampleE,NA,mM\n",
        encoding="utf-8",
    )
    res = _run(INSPECT, str(tmp_path))
    assert res.returncode == 0, res.stderr
    inv = json.loads(res.stdout)
    tbl = inv["tables"][0]
    assert tbl["row_count"] == 5
    assert any(c["lower"] == "mm" and set(c["variants"]) == {"mM", "MM"} for c in tbl["case_sensitive_unit_traps"])
    assert len(tbl["lod_or_censored_samples"]) == 1
    assert len(tbl["uncertainty_or_interval_samples"]) == 1
    assert len(tbl["comma_decimal_samples"]) == 1
    assert tbl["explicit_zero_counts_by_col"].get("value") == 1
    assert tbl["missing_counts_by_col"].get("value") == 1


def test_audit_output_contract_and_conservation_warnings(tmp_path: Path) -> None:
    case_p = tmp_path / "case.json"
    case_p.write_text(json.dumps({
        "case_id": "norm-01",
        "output_contract": ["case_id", "cleaned_records", "counts"],
    }), encoding="utf-8")

    out_p = tmp_path / "result.json"
    # 1. Valid output -> exit 0
    out_p.write_text(json.dumps({
        "case_id": "norm-01",
        "cleaned_records": [{"row_id": "1", "converted_value": 1.25, "target_unit": "mM", "formula": "x*1"}],
        "counts": {"raw_rows": 5, "accepted": 3, "duplicates": 1, "needs_review": 1},
    }), encoding="utf-8")
    r_ok = _run(AUDIT, "--case", str(case_p), "--output", str(out_p))
    assert r_ok.returncode == 0 and json.loads(r_ok.stdout)["errors"] == []

    # 2. Provable contract failures -> exit 1
    out_p.write_text(json.dumps({"case_id": "WRONG", "cleaned_records": [], "counts": {}}), encoding="utf-8")
    assert _run(AUDIT, "--case", str(case_p), "--output", str(out_p)).returncode == 1

    out_p.write_text(json.dumps({"case_id": "norm-01", "cleaned_records": []}), encoding="utf-8")
    assert _run(AUDIT, "--case", str(case_p), "--output", str(out_p)).returncode == 1

    out_p.write_text('{"case_id": "norm-01", "cleaned_records": [NaN], "counts": {}}', encoding="utf-8")
    assert _run(AUDIT, "--case", str(case_p), "--output", str(out_p)).returncode == 1

    out_p.write_text(json.dumps({"case_id": "norm-01", "cleaned_records": [{"note": "{{TBD}}"}], "counts": {}}), encoding="utf-8")
    assert _run(AUDIT, "--case", str(case_p), "--output", str(out_p)).returncode == 1

    # 3. Missing provenance/unit & conservation drift -> soft WARN (exit 0)
    out_p.write_text(json.dumps({
        "case_id": "norm-01",
        "cleaned_records": [{"value": 1.25}],
        "counts": {"raw_rows": 10, "accepted": 3, "duplicates": 1, "needs_review": 1},
    }), encoding="utf-8")
    r_warn = _run(AUDIT, "--case", str(case_p), "--output", str(out_p))
    assert r_warn.returncode == 0
    rep = json.loads(r_warn.stdout)
    assert any("row_conservation_mismatch" in w for w in rep["warnings"])
    assert any("provenance" in w for w in rep["warnings"])
