"""Tests for v3 direct-input evidence inspector and direct-output contract auditor."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

SKILL = Path(__file__).resolve().parents[1] / "skill"
sys.path.insert(0, str(SKILL))
import audit_output as aud  # noqa: E402
import inspect_evidence_inputs as insp  # noqa: E402


def test_inspect_evidence_inputs_detects_coverage_design_and_pdf_alerts(tmp_path: Path):
    mat = tmp_path / "materials"
    mat.mkdir()
    (mat / "full_algo.md").write_text(
        "# Abstract\nFine-tuning stability across random seed runs.\n"
        "# Methods\nWe evaluate training, validation, and test set splits across 10 random seed trials (n = 10, p < 0.01).\n"
        "DOI: 10.1000/seed.2021\n" + ("Additional protocol detail. " * 200),
        encoding="utf-8",
    )
    (mat / "abstract_only.txt").write_text(
        "Abstract: A randomized double-blind placebo trial (NCT01234567).\nDOI: 10.1000/seed.2021\n",
        encoding="utf-8",
    )
    (mat / "locked.pdf").write_bytes(b"%PDF-1.4\n1 0 obj << /Encrypt 2 0 R >> endobj\n%%EOF\n")

    rep = insp.inspect_evidence_inputs(mat)
    assert rep["summary"]["total_files"] == 3
    assert rep["summary"]["duplicate_or_multi_file_dois"] == 1
    assert rep["summary"]["limited_access_or_excerpt_files"] == 2
    by_path = {d["path"]: d for d in rep["documents"]}
    assert "algorithm_benchmark" in by_path["full_algo.md"]["design_cues"]
    assert by_path["full_algo.md"]["coverage_hint"] == "full_text_or_extended"
    assert by_path["abstract_only.txt"]["coverage_hint"] == "abstract_or_excerpt_only"
    assert "rct" in by_path["abstract_only.txt"]["design_cues"]
    assert "NCT01234567" in by_path["abstract_only.txt"]["preregistration_cues"]


def test_audit_output_pass_warn_and_hard_fail(tmp_path: Path):
    mat = tmp_path / "materials"
    mat.mkdir()
    (mat / "p1.txt").write_text("DOI: 10.1000/real.1\nTable 1 shows mean 72.1.\n", encoding="utf-8")

    case_path = tmp_path / "case.json"
    case_path.write_text(json.dumps({
        "case_id": "qe-01",
        "output_contract": {
            "required_fields": ["case_id", "status", "appraisals", "uncertainties"],
            "fields": {
                "case_id": {"type": "string"},
                "status": {"type": "string", "enum": ["complete", "partial", "failed"]},
                "appraisals": {"type": "array"},
                "uncertainties": {"type": "array"},
            },
        },
    }), encoding="utf-8")

    good = tmp_path / "good.json"
    good.write_text(json.dumps({
        "case_id": "qe-01",
        "status": "partial",
        "appraisals": [
            {"id": "A1", "doi": "10.1000/real.1", "judgment": "supported", "location": "p1.txt#L2", "quote": "Table 1 shows mean 72.1."},
        ],
        "uncertainties": ["Abstract-only for second paper"],
    }), encoding="utf-8")
    ok = aud.audit_output(case_path, good, mat)
    assert ok["status"] == "PASS" and ok["warning_count"] == 0

    # Soft warning (still PASS) when verdict lacks locator key
    warn_out = tmp_path / "warn.json"
    warn_out.write_text(json.dumps({
        "case_id": "qe-01",
        "status": "complete",
        "appraisals": [{"id": "A1", "judgment": "supported"}],
        "uncertainties": [],
    }), encoding="utf-8")
    w = aud.audit_output(case_path, warn_out, mat)
    assert w["status"] == "PASS" and any(x["code"] == "judgment_without_locator" for x in w["warnings"])

    # Hard fail on missing contract field + literal placeholder
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({
        "case_id": "wrong",
        "status": "complete",
        "appraisals": [{"id": "A1", "note": "TBD by reviewer"}],
    }), encoding="utf-8")
    res = aud.audit_output(case_path, bad, mat)
    codes = {x["code"] for x in res["fix_items"]}
    assert res["status"] == "FAIL"
    assert {"case_id_mismatch", "missing_contract_field", "literal_placeholder"} <= codes

    proc = subprocess.run(
        [sys.executable, "-B", str(SKILL / "audit_output.py"),
         "--case", str(case_path), "--output", str(bad), "--materials", str(mat)],
        capture_output=True, text=True, encoding="utf-8",
    )
    assert proc.returncode == 1


def test_quality_inspector_ref_doi_isolation_permission_brief_and_review_out(tmp_path: Path, monkeypatch):
    case_dir = tmp_path / "case_dir"
    mat = case_dir / "materials"
    mat.mkdir(parents=True)
    (case_dir / "case.json").write_text(json.dumps({
        "case_id": "qe-brief-1",
        "output_contract": {"properties": {"case_id": {"type": "string"}, "note": {"type": ["string", "null"]}}, "required": ["case_id"]},
    }), encoding="utf-8")
    pad = "Diagnostic sensitivity 92%, specificity 88%, reference standard biopsy, n = 120. " * 6
    (mat / "diag_a.txt").write_text(f"DOI: 10.1000/diag.a\n{pad}\n\nReferences\n10.1000/shared.ref\n", encoding="utf-8")
    (mat / "diag_b.txt").write_text(f"DOI: 10.1000/diag.b\n{pad}\n\nReferences\n10.1000/shared.ref\n", encoding="utf-8")
    (mat / "denied.txt").write_text("hidden", encoding="utf-8")

    orig_read = Path.read_bytes

    def _guard(self: Path) -> bytes:
        if self.name == "denied.txt":
            raise PermissionError("blocked")
        return orig_read(self)

    monkeypatch.setattr(Path, "read_bytes", _guard)
    rep = insp.inspect_evidence_inputs(mat)
    assert rep["summary"]["duplicate_or_multi_file_dois"] == 0
    assert rep["summary"]["shared_cited_dois"] == 1
    assert any(a["path"] == "denied.txt" and a["reason"] == "permission_denied" for a in rep["limited_access_alerts"])
    assert "diagnostic" in {d["path"]: d for d in rep["documents"]}["diag_a.txt"]["design_cues"]
    brief = insp.format_brief(rep)
    assert "qe-brief-1" in brief

    # Verify review.py accepts --out as documented
    rev_out = tmp_path / "rev_out.json"
    proc = subprocess.run(
        [sys.executable, "-B", str(SKILL / "review.py"), str(SKILL / "sample.json"), "--out", str(rev_out)],
        capture_output=True, text=True, encoding="utf-8",
    )
    assert proc.returncode == 0, proc.stderr
    assert rev_out.is_file()


def test_quality_auditor_union_types_quote_exemption_and_appraisal_soft_warnings(tmp_path: Path):
    case_path = tmp_path / "case.json"
    case_path.write_text(json.dumps({
        "case_id": "qe-edge",
        "output_contract": {
            "properties": {"case_id": {"type": "string"}, "optional_note": {"type": ["string", "null"]}},
            "required": ["case_id"],
        },
    }), encoding="utf-8")
    out = tmp_path / "res.json"
    out.write_text(json.dumps({
        "case_id": "qe-edge",
        "optional_note": None,
        "studies": [
            {
                "id": "S1",
                "overall_rating": "high",
                "dimensions": {"sampling": "unknown", "design": "supported"},
                "quote": "Table XXX lists baseline values",
            },
            {
                "id": "S2",
                "access": "abstract_only",
                "judgment": "observed",
                "location": "abstract#L1",
            },
        ],
    }), encoding="utf-8")
    res = aud.audit_output(case_path, out)
    assert res["status"] == "PASS", res
    wcodes = {w["code"] for w in res["warnings"]}
    assert {
        "critical_unknown_blocks_high_rating",
        "abstract_only_hard_defect",
        "possible_placeholder_in_quote",
    } <= wcodes

