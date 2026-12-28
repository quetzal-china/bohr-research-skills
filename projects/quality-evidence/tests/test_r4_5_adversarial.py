"""Round-4 adversarial edge-case tests for quality-evidence."""
from __future__ import annotations

from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import calibrate_quality as cq  # noqa: E402


def test_r4_5_critical_flaw_ceiling_coi_bias_and_uncertainty_bands():
    payload = {
        "studies": [
            {
                "id": "S1", "access": "full_text", "overall_rating": "high",
                "critical_flaws": ["data_leakage", "no_control_arm"],
                "coi": "undisclosed",
                "dimensions": {"design": "supported", "statistics": "supported"},
            },
            {
                "id": "S2", "access": "abstract_only", "overall_rating": "low",
                "dimensions": {"design": "observed", "sampling": "unknown", "statistics": "unknown"},
            },
            {
                "id": "S3", "access": "full_text", "overall_rating": "high",
                "coi": "none",
                "dimensions": {"design": "supported", "statistics": "supported"},
            },
        ]
    }
    rep = cq.calibrate(payload)
    assert rep["summary"]["downgrade_violations"] == 1
    assert rep["summary"]["coi_bias_flags"] == 1
    assert rep["summary"]["abstract_only_hard_defect_warnings"] == 1
    assert rep["uncertainty_bands"] == {"S1": "moderate", "S2": "wide", "S3": "narrow"}
