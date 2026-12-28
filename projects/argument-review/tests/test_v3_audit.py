"""Tests for v3 direct-input manuscript inspector and direct-output verbatim quote/contract auditor."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import audit_output as aud  # noqa: E402
import inspect_manuscript as insp  # noqa: E402


def test_inspect_manuscript_indexes_sections_figures_cues_and_pdf_alerts(tmp_path: Path):
    mat = tmp_path / "materials"
    mat.mkdir()
    (mat / "paper.md").write_text(
        "# Abstract\nOur survey proves cycling reduces commute time for all residents (n = 120, p < 0.01).\n"
        "# Methods\nWe conducted a cross-sectional observational survey in one city.\n"
        "# Results\nSee Table 1 and Figure 2: observed change was −3.0 mm (16.5% reduction).\n"
        "# Limitations\nHowever, confounding by distance was not controlled.\n",
        encoding="utf-8",
    )
    (mat / "corrupt.pdf").write_bytes(b"not a pdf")
    (mat / "locked.pdf").write_bytes(b"%PDF-1.4\n1 0 obj << /Encrypt 2 0 R >> endobj\n%%EOF\n")

    rep = insp.inspect_manuscript(mat)
    assert rep["summary"]["readable_documents"] == 1
    assert rep["summary"]["unreadable_or_scanned_alerts"] == 2
    paper = next(d for d in rep["documents"] if d["path"] == "paper.md")
    headings = [s["heading"] for s in paper["structure"]["sections"]]
    assert any("Abstract" in h for h in headings) and any("Limitations" in h for h in headings)
    assert {"Table 1", "Figure 2"} <= set(paper["structure"]["figures_and_tables"])
    assert paper["structure"]["strong_claim_cues_count"] >= 1
    assert paper["structure"]["hedge_and_limitation_cues_count"] >= 1
    assert paper["structure"]["numeric_stat_lines_count"] >= 1


def test_audit_output_verifies_verbatim_quotes_and_blocks_sign_or_digit_drift(tmp_path: Path):
    mat = tmp_path / "materials"
    mat.mkdir()
    (mat / "paper.txt").write_text(
        "Methods: Observational survey in one city.\n"
        "Results: Mean change was −3.0 mm across 16.5 km routes.\n"
        "Discussion: Cycling proves lower commute times for all cities.\n",
        encoding="utf-8",
    )
    case_path = tmp_path / "case.json"
    case_path.write_text(json.dumps({
        "case_id": "arg-case-01",
        "output_contract": {
            "required_fields": ["case_id", "status", "findings", "uncertainties"],
            "fields": {
                "case_id": {"type": "string"},
                "status": {"type": "string", "enum": ["complete", "partial", "failed"]},
                "findings": {"type": "array"},
                "uncertainties": {"type": "array"},
            },
        },
    }), encoding="utf-8")

    good = tmp_path / "good.json"
    good.write_text(json.dumps({
        "case_id": "arg-case-01",
        "status": "complete",
        "findings": [{
            "id": "F1", "status": "issue", "kind": "证据不足", "severity": "高",
            "claim_quote": "Cycling proves lower commute times for all cities.",
            "evidence_quote": "Mean change was −3.0 mm across 16.5 km routes.",
            "revision": "In this single-city observational survey, cyclists reported a mean difference of −3.0 mm across 16.5 km routes.",
        }],
        "uncertainties": [],
    }), encoding="utf-8")
    ok = aud.audit_output(case_path, good, mat)
    assert ok["status"] == "PASS" and ok["quotes_verified"] == 2

    # Fault injection: sign dropped (−3.0 -> 3.0), partial digit (16.5 -> 6.5), fabricated quote, missing revision, missing contract key
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({
        "case_id": "arg-case-01",
        "status": "complete",
        "findings": [
            {"id": "F1", "status": "issue", "kind": "事实错误", "severity": "高",
             "claim_quote": "3.0 mm", "evidence_quote": "6.5 km"},
            {"id": "F2", "status": "issue", "kind": "证据不足", "severity": "中",
             "quote": "Completely fabricated sentence never in manuscript.", "revision": "Fix it."},
        ],
    }), encoding="utf-8")
    res = aud.audit_output(case_path, bad, mat)
    codes = {x["code"] for x in res["fix_items"]}
    warn_codes = {x["code"] for x in res["warnings"]}
    assert res["status"] == "FAIL"
    assert "missing_contract_field" in codes
    assert "unverified_verbatim_quote" in warn_codes
    assert "missing_actionable_revision" in warn_codes
    assert sum(1 for x in res["warnings"] if x["code"] == "unverified_verbatim_quote") == 3

    proc = subprocess.run(
        [sys.executable, "-B", str(SCRIPTS / "audit_output.py"),
         "--case", str(case_path), "--output", str(bad), "--materials", str(mat)],
        capture_output=True, text=True, encoding="utf-8",
    )
    assert proc.returncode == 1
