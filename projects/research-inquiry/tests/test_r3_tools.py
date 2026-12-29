"""Round-3 tests for research-inquiry scripts/evidence_matrix.py."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skill" / "scripts" / "evidence_matrix.py"


def test_evidence_matrix_confirmation_bias_single_family_and_dangling_ids(tmp_path: Path) -> None:
    inp = tmp_path / "inquiry.json"
    inp.write_text(json.dumps({
        "evidence": [
            {"id": "E1", "family": "fam_A", "quality": "high"},
            {"id": "E2", "family": "fam_A", "quality": "moderate"},
            {"id": "E3", "family": "fam_B", "quality": "high"},
        ],
        "claims": [
            {
                "id": "C1",
                "sub_question": "Does X improve Y?",
                "hypothesis": "X always improves Y",
                "supporting_evidence": ["E1", "E2"],  # both from fam_A + 0 contra + 0 gaps -> confirmation bias + single-family!
                "contradicting_evidence": [],
                "unresolved_gaps": [],
            },
            {
                "id": "C2",
                "sub_question": "Is Z robust?",
                "hypothesis": "Z is context dependent",
                "supporting_evidence": ["E1", "E3"],
                "contradicting_evidence": ["E_MISSING"],  # dangling ID!
                "unresolved_gaps": ["Missing long-term trial"],
            },
        ],
    }), encoding="utf-8")

    r = subprocess.run([sys.executable, str(SCRIPT), "--input", str(inp)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    rep = json.loads(r.stdout)
    assert rep["summary"]["one_sided_confirmation_bias_count"] == 1
    assert rep["summary"]["single_family_fragile_count"] == 1
    assert rep["summary"]["dangling_evidence_id_count"] == 1
    assert any("confirmation" in w or "one-sided" in w for w in rep["warnings"])
    assert any("single-family" in w for w in rep["warnings"])
    assert any("dangling_evidence_ids" in w for w in rep["warnings"])
