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


def test_inspect_isolates_reference_only_dois_permission_errors_and_brief(tmp_path: Path, monkeypatch):
    case_dir = tmp_path / "case_root"
    mat = case_dir / "materials"
    mat.mkdir(parents=True)
    (case_dir / "case.json").write_text(json.dumps({
        "case_id": "ri-brief-01",
        "output_contract": {"properties": {"case_id": {"type": "string"}, "summary": {"type": "string"}}, "required": ["case_id"]},
    }), encoding="utf-8")
    (case_dir / "task.md").write_text("Compare cohort A vs B under budget <= 200k.\n", encoding="utf-8")
    body_pad = "Primary experiment methodology and observations. " * 12
    (mat / "study_a.txt").write_text(
        f"Title: Study A\nDOI: 10.1000/study.a\n{body_pad}\n\nReferences\n1. Shared Ref 10.1000/common.ref\n",
        encoding="utf-8",
    )
    (mat / "study_b.txt").write_text(
        f"Title: Study B\nDOI: 10.1000/study.b\n{body_pad}\n\nReferences\n1. Shared Ref 10.1000/common.ref\n",
        encoding="utf-8",
    )
    (mat / "locked.txt").write_text("secret", encoding="utf-8")

    orig_read_bytes = Path.read_bytes

    def _guarded_read_bytes(self: Path) -> bytes:
        if self.name == "locked.txt":
            raise PermissionError("access denied")
        return orig_read_bytes(self)

    monkeypatch.setattr(Path, "read_bytes", _guarded_read_bytes)
    rep = insp.inspect_inquiry_inputs(mat)
    assert rep["summary"]["shared_doi_families"] == 0
    assert rep["summary"]["shared_cited_dois"] == 1
    assert any(a["path"] == "locked.txt" and a["access"] == "permission_denied" for a in rep["unreadable_alerts"])
    assert rep["case_context"]["case_id"] == "ri-brief-01"
    brief = insp.format_brief(rep)
    assert "ri-brief-01" in brief and "CITATION_ONLY_SHARED_DOIS" in brief


def test_audit_output_union_types_optional_props_empty_signals_and_quote_exemption(tmp_path: Path):
    mat = tmp_path / "materials"
    mat.mkdir()
    (mat / "real.txt").write_text("Verified content.\n", encoding="utf-8")

    case_path = tmp_path / "case.json"
    case_path.write_text(json.dumps({
        "case_id": "ri-edge",
        "output_contract": {
            "properties": {
                "case_id": {"type": "string"},
                "optional_note": {"type": ["string", "null"]},
            },
            "required": ["case_id"],
        },
    }), encoding="utf-8")

    # Omitting optional_note, null union value, verbatim quote with XXX, and empty counter/family lists
    out = tmp_path / "res.json"
    out.write_text(json.dumps({
        "case_id": "ri-edge",
        "optional_note": None,
        "evidence": [{"evidence_id": "E1", "file": "ghost.txt", "quote": "See Section XXX, Methods"}],
        "claims": [{"id": "C1", "support_ids": ["E1", "E404"]}],
        "counterevidence": [],
        "family_sensitivity": [],
    }), encoding="utf-8")
    res = aud.audit_output(case_path, out, mat)
    assert res["status"] == "PASS", res
    wcodes = {w["code"] for w in res["warnings"]}
    assert {
        "possible_placeholder_in_quote",
        "dangling_evidence_id",
        "unmatched_source_file",
        "missing_counterevidence_mention",
        "missing_robustness_mention",
    } <= wcodes

    # Verify required_fields + fields merges enum/type checks
    case2 = tmp_path / "case2.json"
    case2.write_text(json.dumps({
        "case_id": "ri-merge",
        "output_contract": {
            "required_fields": ["case_id", "status"],
            "fields": {"case_id": {"type": "string"}, "status": {"type": "string", "enum": ["complete", "partial"]}},
        },
    }), encoding="utf-8")
    bad2 = tmp_path / "bad2.json"
    bad2.write_text(json.dumps({"case_id": "ri-merge", "status": "bogus"}), encoding="utf-8")
    res2 = aud.audit_output(case2, bad2)
    assert res2["status"] == "FAIL"
    assert any(f["code"] == "invalid_enum_value" and f["field"] == "status" for f in res2["fix_items"])

