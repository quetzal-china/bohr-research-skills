"""Round-5 FINAL warn-first & regression-guard tests for reading-annotations."""
from __future__ import annotations

import json
from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import audit_output as aud  # noqa: E402


def test_r5_quiet_warn_first_no_concept_spam(tmp_path: Path) -> None:
    mat = tmp_path / "materials"
    mat.mkdir()
    (mat / "note.txt").write_text("Actual verbatim excerpt from source document.", encoding="utf-8")
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "ra-r5", "output_contract": {"case_id": {"type": "string"}, "notes": {"type": "array"}}}), encoding="utf-8")
    out = tmp_path / "result.json"
    out.write_text(json.dumps({
        "case_id": "ra-r5",
        "notes": [{"file": "note.txt", "page": 1, "sha256": "abc", "status": "missing_text"}],
    }), encoding="utf-8")
    rep = aud.audit(case, out, mat)
    assert rep["status"] == "pass"
    assert rep["errors"] == []
    assert not any("has_concept_or_link" in w for w in rep["warnings"])
    assert rep["metrics"]["quotes_checked"] == 0
