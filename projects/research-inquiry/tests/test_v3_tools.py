"""Tests for v3 direct-input inquiry inspector and direct-output evidence-link/contract auditor."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

SKILL = Path(__file__).resolve().parents[1] / "skill"
sys.path.insert(0, str(SKILL))
import audit_output as aud  # noqa: E402
import inspect_inquiry_inputs as insp  # noqa: E402


def test_inspect_inquiry_inputs_detects_families_constraints_and_pdf_alerts(tmp_path: Path):
    mat = tmp_path / "materials"
    mat.mkdir()
    (mat / "paper_v1.txt").write_text("DOI: 10.1000/fam.1\narXiv:2301.00010v1\n", encoding="utf-8")
    (mat / "paper_v2.txt").write_text("DOI: 10.1000/fam.1\narXiv:2301.00010v2\n", encoding="utf-8")
    (mat / "protocol.md").write_text("Prospective constraint: budget <= 500, forbidden outside scope.\n", encoding="utf-8")
    (mat / "broken.pdf").write_bytes(b"not a pdf")

    rep = insp.inspect_inquiry_inputs(mat)
    s = rep["summary"]
    assert s["total_files"] == 4
    assert s["shared_doi_families"] == 1
    assert s["arxiv_version_families"] == 1
    assert s["constraint_or_protocol_files"] == 1
    assert s["unreadable_or_limited_files"] == 1


def test_audit_output_pass_and_dangling_evidence_fault_injection(tmp_path: Path):
    case_path = tmp_path / "case.json"
    case_path.write_text(json.dumps({
        "case_id": "ri-01",
        "output_contract": {
            "required_fields": ["case_id", "status", "claims", "evidence_matrix"],
            "fields": {
                "case_id": {"type": "string"},
                "status": {"type": "string", "enum": ["complete", "partial", "failed"]},
                "claims": {"type": "array"},
                "evidence_matrix": {"type": "array"},
            },
        },
    }), encoding="utf-8")

    good = tmp_path / "good.json"
    good.write_text(json.dumps({
        "case_id": "ri-01",
        "status": "complete",
        "evidence_matrix": [{"id": "E1", "quote": "Observed delta"}, {"id": "E2", "quote": "Counter result"}],
        "claims": [{
            "id": "C1", "support_ids": ["E1"], "counter_ids": ["E2"],
            "robustness": "leave-one-family-out sensitivity checked",
        }],
    }), encoding="utf-8")
    ok = aud.audit_output(case_path, good)
    assert ok["status"] == "PASS" and ok["warning_count"] == 0

    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({
        "case_id": "wrong",
        "status": "complete",
        "evidence_matrix": [{"id": "E1", "quote": "Observed delta"}],
        "claims": [{"id": "C1", "support_ids": ["E1", "E999"], "note": "TBD"}],
    }), encoding="utf-8")
    res = aud.audit_output(case_path, bad)
    codes = {x["code"] for x in res["fix_items"]}
    warn_codes = {x["code"] for x in res["warnings"]}
    assert res["status"] == "FAIL"
    assert {"case_id_mismatch", "literal_placeholder"} <= codes
    assert "dangling_evidence_id" in warn_codes

    proc = subprocess.run(
        [sys.executable, "-B", str(SKILL / "audit_output.py"),
         "--case", str(case_path), "--output", str(bad)],
        capture_output=True, text=True, encoding="utf-8",
    )
    assert proc.returncode == 1
