"""Unit and fault-injection tests for literature-watch inspect_inputs.py and audit_output.py."""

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


def test_inspect_inputs_detects_cross_snapshot_doi_retraction_and_timeout(tmp_path: Path) -> None:
    (tmp_path / "snapshot_prev.json").write_text(json.dumps({
        "records": [{"id": "R1", "doi": "10.1000/w.1", "title": "Base Paper", "version": "v1", "date": "2024"}],
    }), encoding="utf-8")
    (tmp_path / "delta_batch.json").write_text(json.dumps({
        "status": "partial_timeout_504",
        "records": [
            {"id": "R1b", "doi": "10.1000/w.1", "title": "Base Paper", "version": "v2", "date": "2026-03-01"},
            {"id": "R2", "doi": "10.1000/w.2", "title": "Retraction Notice: Old Study", "date": "2026-03-02T12:00:00Z"},
        ],
    }), encoding="utf-8")

    res = _run(INSPECT, str(tmp_path))
    assert res.returncode == 0, res.stderr
    inv = json.loads(res.stdout)
    assert "10.1000/w.1" in inv["repeated_or_cross_snapshot_dois"]
    assert len(inv["correction_or_retraction_cues"]) >= 1
    assert len(inv["source_failures_or_truncations"]) >= 1
    assert inv["date_precision_distribution"].get("year_only", 0) >= 1


def test_audit_output_contract_and_source_failure_warning(tmp_path: Path) -> None:
    mat = tmp_path / "materials"
    mat.mkdir()
    (mat / "feed.json").write_text(json.dumps({"status": "timeout", "records": []}), encoding="utf-8")

    case_p = tmp_path / "case.json"
    case_p.write_text(json.dumps({
        "case_id": "watch-01",
        "alert_budget": 2,
        "output_contract": ["case_id", "alerts", "source_status"],
    }), encoding="utf-8")

    out_p = tmp_path / "result.json"
    # 1. Valid output -> exit 0
    out_p.write_text(json.dumps({
        "case_id": "watch-01",
        "alerts": [{"doi": "10.1000/w.2", "kind": "retraction"}],
        "source_status": {"feed": "timeout - cursor held for backfill window"},
    }), encoding="utf-8")
    assert _run(AUDIT, "--case", str(case_p), "--output", str(out_p), "--materials", str(mat)).returncode == 0

    # 2. Provable contract failures -> exit 1
    out_p.write_text(json.dumps({"case_id": "WRONG", "alerts": [], "source_status": {}}), encoding="utf-8")
    assert _run(AUDIT, "--case", str(case_p), "--output", str(out_p)).returncode == 1

    out_p.write_text(json.dumps({"case_id": "watch-01", "alerts": []}), encoding="utf-8")
    assert _run(AUDIT, "--case", str(case_p), "--output", str(out_p)).returncode == 1

    out_p.write_text('{"case_id": "watch-01", "alerts": [Infinity], "source_status": {}}', encoding="utf-8")
    assert _run(AUDIT, "--case", str(case_p), "--output", str(out_p)).returncode == 1

    out_p.write_text(json.dumps({"case_id": "watch-01", "alerts": [{"note": "TODO"}], "source_status": {}}), encoding="utf-8")
    assert _run(AUDIT, "--case", str(case_p), "--output", str(out_p)).returncode == 1

    # 3. Budget exceeded & undisclosed source timeout -> soft WARN (exit 0)
    out_p.write_text(json.dumps({
        "case_id": "watch-01",
        "alerts": [{"title": "A"}, {"title": "B"}, {"title": "C"}],
        "source_status": {"feed": "ok"},
    }), encoding="utf-8")
    r_warn = _run(AUDIT, "--case", str(case_p), "--output", str(out_p), "--materials", str(mat))
    assert r_warn.returncode == 0
    rep = json.loads(r_warn.stdout)
    assert any("alert_budget_exceeded" in w for w in rep["warnings"])
    assert any("input_source_failure_not_disclosed" in w for w in rep["warnings"])
