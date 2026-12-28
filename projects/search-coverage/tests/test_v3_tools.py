"""Tests for v3 direct-input coverage inspector and direct-output M+U+K=N contract auditor."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import audit_output as aud  # noqa: E402
import inspect_coverage_inputs as insp  # noqa: E402


def test_inspect_coverage_inputs_surfaces_conflicts_retractions_and_gaps(tmp_path: Path):
    mat = tmp_path / "materials"
    mat.mkdir()
    (mat / "known_refs.json").write_text(json.dumps({
        "references": [
            {"id": "R1", "doi": "10.1000/hit.1", "title": "Paper One", "year": 2021},
            {"id": "R2", "doi": "10.1000/miss.2", "title": "Paper Two", "year": 2022, "retracted": True},
            {"id": "R3a", "doi": "10.1000/conflict.3", "title": "Alpha Version", "year": 2020},
            {"id": "R3b", "doi": "10.1000/conflict.3", "title": "Beta Disputed Title", "year": 2020},
            {"id": "R4", "title": "No Strong ID Study", "year": 2023},
        ]
    }), encoding="utf-8")
    (mat / "crossref.json").write_text(json.dumps({
        "message": {
            "total-results": 5,
            "items": [{"DOI": "10.1000/hit.1", "title": ["Paper One"], "published": {"date-parts": [[2021]]}}],
        }
    }), encoding="utf-8")
    (mat / "epmc_error.json").write_text(json.dumps({"http_status": 504, "error": "timeout"}), encoding="utf-8")

    rep = insp.inspect_coverage_inputs(mat)
    s = rep["summary"]
    assert s["reference_unique_dois"] == 3
    assert s["doi_overlap_count"] == 1
    assert s["reference_dois_absent_from_sources"] == 2
    assert s["conflicting_reference_dois"] == 1
    assert s["missing_strong_id_refs"] == 1
    assert s["retracted_refs"] == 1
    assert s["failed_or_invalid_sources"] == 1
    assert "10.1000/miss.2" in rep["absent_reference_dois"]


def test_audit_output_enforces_conservation_gain_and_contract(tmp_path: Path):
    mat = tmp_path / "materials"
    mat.mkdir()
    (mat / "refs.json").write_text(json.dumps({
        "references": [{"id": "A", "doi": "10.1000/a"}, {"id": "B", "doi": "10.1000/b"}]
    }), encoding="utf-8")

    case_path = tmp_path / "case.json"
    case_path.write_text(json.dumps({
        "case_id": "cov-case-01",
        "output_contract": {
            "required_fields": ["case_id", "status", "reference_count", "coverage", "omission"],
            "fields": {
                "case_id": {"type": "string"},
                "status": {"type": "string", "enum": ["complete_local_replay", "partial", "no_denominator"]},
                "reference_count": {"type": "integer"},
                "coverage": {"type": "number"},
                "omission": {"type": "number"},
            },
        },
    }), encoding="utf-8")

    good = tmp_path / "good.json"
    good.write_text(json.dumps({
        "case_id": "cov-case-01",
        "status": "partial",
        "reference_count": 4,
        "M": 2, "U": 1, "K": 1,
        "coverage": 0.5, "omission": 0.5,
        "baseline_hits": ["A"], "recovered": ["B"], "observed_gain": 0.25,
        "items": [{"doi": "10.1000/a"}],
    }), encoding="utf-8")
    assert aud.audit_output(case_path, good, mat)["status"] == "PASS"

    # Fault injection: M+U+K != N, wrong coverage ratio, recovered overlaps baseline, pending masked as complete, fake DOI
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({
        "case_id": "cov-case-01",
        "status": "complete_local_replay",
        "reference_count": 4,
        "M": 2, "U": 1, "K": 2,
        "coverage": 0.6667, "omission": 0.3333,
        "baseline_hits": ["A"], "recovered": ["A", "B"], "observed_gain": 0.5,
        "items": [{"doi": "10.9999/fake"}],
    }), encoding="utf-8")
    res = aud.audit_output(case_path, bad, mat)
    codes = {x["code"] for x in res["fix_items"]}
    assert res["status"] == "FAIL"
    assert {"conservation_violation", "coverage_ratio_mismatch", "omission_ratio_mismatch",
            "recovered_in_baseline", "observed_gain_mismatch", "pending_masked_as_complete",
            "unverified_doi"} <= codes

    proc = subprocess.run(
        [sys.executable, "-B", str(SCRIPTS / "audit_output.py"),
         "--case", str(case_path), "--output", str(bad), "--materials", str(mat)],
        capture_output=True, text=True, encoding="utf-8",
    )
    assert proc.returncode == 1
