"""Round-5 FINAL warn-first tests for library-classifier."""
from __future__ import annotations

import json
from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import audit_output as aud  # noqa: E402


def test_r5_domain_mismatch_warns_not_fails_when_contract_valid(tmp_path: Path) -> None:
    mat = tmp_path / "materials"
    mat.mkdir()
    (mat / "a.txt").write_text("alpha", encoding="utf-8")
    (mat / "b.txt").write_text("beta", encoding="utf-8")
    (mat / "c.txt").write_text("gamma", encoding="utf-8")
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "lc-r5", "output_contract": ["case_id", "files"]}), encoding="utf-8")
    out = tmp_path / "result.json"
    out.write_text(json.dumps({
        "case_id": "lc-r5",
        "files": [{"source_path": "a.txt", "sha256": "0" * 64, "exact_duplicate_of": "b.txt"}],
    }), encoding="utf-8")
    rep = aud.audit_output(case, out, mat)
    assert rep["status"] == "PASS"
    assert rep["error_count"] == 0
    warn_codes = {w["code"] for w in rep["warnings"]}
    assert {"silent_file_drop", "sha256_mismatch", "false_exact_duplicate"} <= warn_codes
