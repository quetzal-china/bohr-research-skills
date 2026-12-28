"""Round-5 FINAL warn-first adversarial tests for methods-review."""
from __future__ import annotations

import json
from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import audit_output as aud  # noqa: E402


def test_r5_warn_first_and_contract_error_separation(tmp_path: Path) -> None:
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "mr-r5", "output_contract": ["case_id", "findings"]}), encoding="utf-8")
    valid = tmp_path / "ok.json"
    valid.write_text(json.dumps({"case_id": "mr-r5", "findings": []}), encoding="utf-8")
    rep_ok = aud.audit(case, valid)
    assert rep_ok["status"] == "pass"
    assert rep_ok["errors"] == []
    assert rep_ok["warnings"]  # soft reminders for missing domain signals

    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"case_id": "wrong", "findings": []}), encoding="utf-8")
    rep_bad = aud.audit(case, bad)
    assert rep_bad["status"] == "fail"
    assert rep_bad["errors"]
