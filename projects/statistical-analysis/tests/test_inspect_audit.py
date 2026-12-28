"""Unit and fault-injection tests for statistical-analysis inspect_inputs.py and audit_output.py."""

from __future__ import annotations

import json
import os
import sqlite3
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


def test_inspect_inputs_profiles_csv_zeros_repeated_ids_and_readonly_sqlite(tmp_path: Path) -> None:
    (tmp_path / "trial.csv").write_text(
        "subject_id,arm,score\n"
        "S1,A,0\n"
        "S1,B,5.5\n"
        "S2,A,NA\n"
        "S2,B,7.0\n",
        encoding="utf-8",
    )
    db_path = tmp_path / "trial.sqlite"
    conn = sqlite3.connect(str(db_path))
    conn.execute("CREATE TABLE obs (subject_id TEXT, arm TEXT, score REAL)")
    conn.executemany("INSERT INTO obs VALUES (?, ?, ?)", [("S1", "A", 0.0), ("S1", "B", 5.5), ("S2", "B", 7.0)])
    conn.commit()
    conn.close()

    res = _run(INSPECT, str(tmp_path))
    assert res.returncode == 0, res.stderr
    inv = json.loads(res.stdout)
    tbl = inv["csv_tables"][0]
    assert tbl["columns"]["score"]["zeros"] == 1
    assert tbl["columns"]["score"]["missing"] == 1
    assert any(c["column"] == "subject_id" for c in tbl["repeated_id_candidates"])
    assert inv["sqlite_databases"][0]["tables"]["obs"]["row_count"] == 3
    assert len(inv["reconciliation_notes"]) == 1


def test_audit_output_contract_and_statistical_sanity_warnings(tmp_path: Path) -> None:
    case_p = tmp_path / "case.json"
    case_p.write_text(json.dumps({
        "case_id": "stat-01",
        "output_contract": ["case_id", "contrasts", "assumptions"],
    }), encoding="utf-8")

    out_p = tmp_path / "result.json"
    # 1. Valid output -> exit 0
    out_p.write_text(json.dumps({
        "case_id": "stat-01",
        "contrasts": [{"name": "B-A", "estimate": 2.5, "ci_low": 0.4, "ci_high": 4.6, "p_value": 0.021}],
        "assumptions": "Checked Levene variance homogeneity and Shapiro normality.",
    }), encoding="utf-8")
    r_ok = _run(AUDIT, "--case", str(case_p), "--output", str(out_p))
    assert r_ok.returncode == 0 and json.loads(r_ok.stdout)["errors"] == []

    # 2. Provable contract failures -> exit 1
    out_p.write_text(json.dumps({"case_id": "BAD", "contrasts": [], "assumptions": ""}), encoding="utf-8")
    assert _run(AUDIT, "--case", str(case_p), "--output", str(out_p)).returncode == 1

    out_p.write_text(json.dumps({"case_id": "stat-01", "contrasts": []}), encoding="utf-8")
    assert _run(AUDIT, "--case", str(case_p), "--output", str(out_p)).returncode == 1

    out_p.write_text('{"case_id": "stat-01", "contrasts": [NaN], "assumptions": "ok"}', encoding="utf-8")
    assert _run(AUDIT, "--case", str(case_p), "--output", str(out_p)).returncode == 1

    out_p.write_text(json.dumps({"case_id": "stat-01", "contrasts": [], "assumptions": "FIXME"}), encoding="utf-8")
    assert _run(AUDIT, "--case", str(case_p), "--output", str(out_p)).returncode == 1

    # 3. Invalid p>1 and inverted CI -> soft WARN (exit 0)
    out_p.write_text(json.dumps({
        "case_id": "stat-01",
        "contrasts": [{"name": "B-A", "estimate": 10.0, "ci_low": 5.0, "ci_high": 1.0, "p_value": 1.4}],
        "assumptions": "ok",
    }), encoding="utf-8")
    r_warn = _run(AUDIT, "--case", str(case_p), "--output", str(out_p))
    assert r_warn.returncode == 0
    rep = json.loads(r_warn.stdout)
    assert any("outside [0, 1]" in w for w in rep["warnings"])
    assert any("inverted confidence interval" in w for w in rep["warnings"])
