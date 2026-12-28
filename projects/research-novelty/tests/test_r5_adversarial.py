"""Round-5 FINAL warn-first adversarial tests for research-novelty."""
from __future__ import annotations

import json
from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import audit_output as aud  # noqa: E402


def test_r5_global_novelty_overclaim_warns_not_fails(tmp_path: Path) -> None:
    mat = tmp_path / "materials"
    mat.mkdir()
    (mat / "paper.txt").write_text("DOI: 10.1000/real1\nBaseline method.", encoding="utf-8")
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "rn-r5", "output_contract": ["case_id", "summary"]}), encoding="utf-8")
    out = tmp_path / "result.json"
    out.write_text(json.dumps({
        "case_id": "rn-r5",
        "summary": "This is globally novel and nobody has ever studied it; cites 10.1000/unknown9.",
    }), encoding="utf-8")
    rep = aud.audit(case, out, mat)
    assert rep["status"] == "pass"
    assert rep["errors"] == []
    assert any("global_novelty_overclaim_warning" in w for w in rep["warnings"])
    assert any("dois_not_verbatim_in_materials" in w for w in rep["warnings"])
