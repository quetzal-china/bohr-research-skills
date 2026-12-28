"""Tests for v3 direct-input source inspector and direct-output contract/provenance auditor."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import audit_output as aud  # noqa: E402
import inspect_sources as insp  # noqa: E402


def test_inspect_sources_detects_adapters_truncation_retraction_and_overlap(tmp_path: Path):
    mat = tmp_path / "materials"
    mat.mkdir()
    (mat / "crossref.json").write_text(json.dumps({
        "message": {
            "total-results": 25,
            "items": [
                {"DOI": "10.1000/shared.1", "title": ["Shared Paper"], "URL": "https://arxiv.org/abs/2301.00001v1"},
                {"DOI": "10.1000/cr.only", "title": ["Crossref Only"]},
            ],
        }
    }), encoding="utf-8")
    (mat / "epmc.json").write_text(json.dumps({
        "hitCount": 1,
        "resultList": {"result": [
            {"doi": "10.1000/SHARED.1", "pmid": "12345678", "pmcid": "PMC9990001", "title": "Shared Paper"},
        ]},
    }), encoding="utf-8")
    (mat / "openalex.json").write_text(json.dumps({
        "meta": {"count": 1},
        "results": [{
            "id": "https://openalex.org/W1234567890",
            "doi": "https://doi.org/10.1000/shared.1",
            "title": "Shared Paper",
            "is_retracted": True,
            "primary_location": {"landing_page_url": "https://arxiv.org/abs/2301.00001v2"},
        }],
    }), encoding="utf-8")
    (mat / "failed_source.json").write_text(json.dumps({
        "http_status": 404, "error": "Not Found",
    }), encoding="utf-8")

    rep = insp.inspect_sources(mat)
    s = rep["summary"]
    assert s["total_files"] == 4
    assert s["total_unique_dois"] == 2
    assert s["multi_source_dois"] == 1
    assert s["single_source_dois"] == 1
    assert s["truncated_snapshots"] == 1
    assert s["error_or_invalid_snapshots"] == 1
    assert s["retracted_observations"] == 1
    assert s["arxiv_revision_split_alerts"] == 1


def test_audit_output_pass_and_fault_injection(tmp_path: Path):
    mat = tmp_path / "materials"
    mat.mkdir()
    (mat / "epmc.json").write_text(json.dumps({
        "hitCount": 1,
        "resultList": {"result": [{"doi": "10.1000/real.1", "pmcid": "PMC1234567", "title": "Real"}]},
    }), encoding="utf-8")

    case_path = tmp_path / "case.json"
    case_path.write_text(json.dumps({
        "case_id": "fed-case-01",
        "output_contract": {
            "required_fields": ["case_id", "status", "works", "coverage", "uncertainty"],
            "fields": {
                "case_id": {"type": "string"},
                "status": {"type": "string", "enum": ["complete", "partial", "empty"]},
                "works": {"type": "array"},
                "coverage": {"type": "object"},
                "uncertainty": {"type": "object"},
            },
        },
    }), encoding="utf-8")

    good = tmp_path / "good.json"
    good.write_text(json.dumps({
        "case_id": "fed-case-01",
        "status": "complete",
        "works": [{"doi": "10.1000/real.1", "pmcid": "PMC1234567"}],
        "coverage": {"input_rows": 2, "unique_works": 1, "merged_rows": 1},
        "uncertainty": {},
    }), encoding="utf-8")
    assert aud.audit_output(case_path, good, mat)["status"] == "PASS"

    # Fault injection: fabricated DOI + PMCID, dedup math mismatch, hidden failed query, missing key
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({
        "case_id": "fed-case-01",
        "status": "complete",
        "works": [{"doi": "10.9999/hallucinated", "pmcid": "PMC7654321"}],
        "coverage": {"input_rows": 1, "unique_works": 3, "merged_rows": 0},
        "query_log": [{"id": "q2", "outcome": "unavailable"}],
    }), encoding="utf-8")
    res = aud.audit_output(case_path, bad, mat)
    codes = {x["code"] for x in res["fix_items"]}
    assert res["status"] == "FAIL"
    assert {"missing_contract_field", "dedup_count_violation", "dedup_arithmetic_mismatch",
            "status_hides_source_gap", "unverified_doi", "unverified_pmcid"} <= codes

    # CLI exits 1 on FAIL
    proc = subprocess.run(
        [sys.executable, "-B", str(SCRIPTS / "audit_output.py"),
         "--case", str(case_path), "--output", str(bad), "--materials", str(mat)],
        capture_output=True, text=True, encoding="utf-8",
    )
    assert proc.returncode == 1
