"""Round-3 tests for quality-evidence scripts/calibrate_quality.py."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skill" / "scripts" / "calibrate_quality.py"


def test_calibrate_quality_downgrade_gate_and_abstract_only_separation(tmp_path: Path) -> None:
    inp = tmp_path / "appraisals.json"
    inp.write_text(json.dumps({
        "studies": [
            {
                "id": "S1",
                "access": "full_text_pdf",
                "overall_rating": "high",
                "dimensions": {"design": "supported", "statistics": "observed"},  # critical flaw -> must downgrade!
            },
            {
                "id": "S2",
                "access": "abstract_only",
                "overall_rating": "low",
                "dimensions": {"blinding": "observed"},  # hard defect on abstract-only -> warn!
            },
            {
                "id": "S3",
                "access": "full_text_pdf",
                "overall_rating": "moderate",
                "dimensions": {"design": "supported", "sampling": "possible"},
            },
        ]
    }), encoding="utf-8")

    r = subprocess.run([sys.executable, str(SCRIPT), "--input", str(inp)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    rep = json.loads(r.stdout)
    assert rep["summary"]["total_studies"] == 3
    assert rep["summary"]["downgrade_violations"] == 1
    assert rep["summary"]["abstract_only_hard_defect_warnings"] == 1
    assert rep["summary"]["visibility_breakdown"]["full_text_verified"] == 2
    assert rep["summary"]["visibility_breakdown"]["abstract_only_pending"] == 1
