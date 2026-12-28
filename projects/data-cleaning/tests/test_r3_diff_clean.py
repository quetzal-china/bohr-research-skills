"""Round-3 tests for automated data profiling and before/after lossless diff verification."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import audit_output as aud  # noqa: E402
import diff_clean as dc  # noqa: E402


def test_diff_clean_detects_mixed_formats_conflicts_conservation_and_zero_coercion(tmp_path: Path):
    raw = tmp_path / "raw.csv"
    raw.write_text(
        "id,date,conc,val\n"
        "S1,2024-01-05,12 mg/L,10.5\n"
        "S2,01/06/2024,50 ug/L,0\n"
        "S2,01/06/2024,55 ug/L,NA\n"
        "S3,2024-01-07,<0.5,12,5\n"
        "S4,2024-01-08,10 mg/L,20.0\n",
        encoding="utf-8",
    )
    clean = tmp_path / "clean.csv"
    clean.write_text(
        "id,date,conc,val\n"
        "S1,2024-01-05,12,10.5\n"
        "S2,2024-01-06,50,0\n"
        "S3,2024-01-07,,0\n",
        encoding="utf-8",
    )
    ledger = tmp_path / "ledger.jsonl"
    ledger.write_text(
        json.dumps({"id": "S1", "disposition": "kept"}) + "\n"
        + json.dumps({"id": "S2", "disposition": "kept"}) + "\n"
        + json.dumps({"id": "S2", "disposition": "conflict"}) + "\n"
        + json.dumps({"id": "S3", "disposition": "kept"}) + "\n",
        encoding="utf-8",
    )

    rep = dc.diff_clean(raw, clean, key_cols=["id"], ledger_path=ledger)
    assert rep["raw"]["column_profiles"]["date"].get("mixed_date_formats") is True
    assert rep["raw"]["column_profiles"]["conc"].get("mixed_embedded_units") is True
    assert rep["raw"]["column_profiles"]["conc"]["censored_lod_uloq"] == 1
    assert rep["raw"]["primary_key"]["conflicting_duplicate_groups"] == 1
    assert rep["reconciliation"]["row_conservation_ok"] is False
    assert any("true zero count increased" in a for a in rep["alerts"])

    # Warn-first audit_output keeps exit 0 when contract is valid, surfacing diff alerts as warnings
    case_path = tmp_path / "case.json"
    case_path.write_text(json.dumps({"case_id": "dc-01", "output_contract": ["case_id", "status"]}), encoding="utf-8")
    out_path = tmp_path / "result.json"
    out_path.write_text(json.dumps({"case_id": "dc-01", "status": "partial", "ledger": True, "missing": True, "rule": True}), encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, "-B", str(SCRIPTS / "audit_output.py"),
         "--case", str(case_path), "--output", str(out_path),
         "--raw", str(raw), "--clean", str(clean), "--ledger", str(ledger), "--key", "id"],
        capture_output=True, text=True, encoding="utf-8",
    )
    assert proc.returncode == 0
    payload = json.loads(proc.stdout)
    assert payload["metrics"]["diff_alerts"] >= 3
