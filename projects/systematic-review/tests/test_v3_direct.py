"""Tests for v3 direct-input corpus inspector and direct-output PRISMA/contract auditor."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import audit_output as aud  # noqa: E402
import inspect_corpus as insp  # noqa: E402


def test_inspect_corpus_separates_dups_versions_multireport_and_pdf_alerts(tmp_path: Path):
    mat = tmp_path / "corpus"
    mat.mkdir()
    (mat / "scopus.csv").write_text(
        "id,title,year,doi,venue,notes\n"
        "S1,Neural PDE Solver,2023,10.1000/pde.1,Nature,Trial NCT01234567\n"
        "S2,Erratum: Neural PDE Solver,2024,10.1000/pde.err,Nature,\n",
        encoding="utf-8",
    )
    (mat / "arxiv.bib").write_text(
        "@misc{pde_v1,\n  title = {Neural PDE Solver},\n  year = {2022},\n  eprint = {2201.00001v1},\n}\n"
        "@misc{pde_v3,\n  title = {Neural PDE Solver},\n  year = {2023},\n  eprint = {2201.00001v3},\n}\n",
        encoding="utf-8",
    )
    (mat / "pubmed.ris").write_text(
        "TY  - JOUR\nID  - PM1\nTI  - Neural PDE Solver\nPY  - 2023\nDO  - 10.1000/PDE.1\nER  -\n"
        "TY  - JOUR\nID  - PM2\nTI  - Five-Year Follow-up\nPY  - 2025\nDO  - 10.1000/pde.5yr\nAB  - Follow-up of NCT01234567\nER  -\n",
        encoding="utf-8",
    )
    (mat / "broken.pdf").write_bytes(b"not pdf bytes")
    (mat / "locked.pdf").write_bytes(b"%PDF-1.4\n1 0 obj << /Encrypt 2 0 R >> endobj\n%%EOF\n")

    rep = insp.inspect_corpus(mat)
    s = rep["summary"]
    assert s["exact_doi_duplicate_clusters"] == 1
    assert s["arxiv_alternate_version_clusters"] == 1
    assert s["multi_report_same_study_cues"] >= 2
    assert s["pdf_access_alerts"] == 2


def test_audit_output_enforces_prisma_conservation_and_contract(tmp_path: Path):
    mat = tmp_path / "corpus"
    mat.mkdir()
    (mat / "refs.json").write_text(json.dumps([{"id": "R1", "doi": "10.1000/valid.1"}]), encoding="utf-8")

    case_path = tmp_path / "case.json"
    case_path.write_text(json.dumps({
        "case_id": "sr-case-01",
        "output_contract": {
            "required_fields": ["case_id", "status", "prisma", "evidence_matrix", "uncertainty"],
            "fields": {
                "case_id": {"type": "string"},
                "status": {"type": "string", "enum": ["completed", "partial", "empty", "missing_material"]},
                "prisma": {"type": "object"},
                "evidence_matrix": {"type": "array"},
                "uncertainty": {"type": "object"},
            },
        },
    }), encoding="utf-8")

    good = tmp_path / "good.json"
    good.write_text(json.dumps({
        "case_id": "sr-case-01",
        "status": "partial",
        "prisma": {
            "identified": 10, "duplicates_removed": 2, "alternate_version_records": 1,
            "screened": 7, "excluded_tiab": 2, "pending_tiab": 0,
            "sought_for_retrieval": 5, "not_retrieved": 1, "assessed": 4,
            "excluded_fulltext": 1, "pending_fulltext": 1,
            "included_reports": 2, "included_studies": 2,
        },
        "evidence_matrix": [{"id": "E1", "doi": "10.1000/valid.1"}],
        "uncertainty": {"coverage": "local", "bias": "low", "gaps": "1 pending"},
    }), encoding="utf-8")
    assert aud.audit_output(case_path, good, mat)["status"] == "PASS"

    # Lesson #13 warn-first: domain/PRISMA/DOI/RoB-GRADE issues produce soft-WARNs (exit 0) when contract is valid
    warn_only = tmp_path / "warn_only.json"
    warn_only.write_text(json.dumps({
        "case_id": "sr-case-01",
        "status": "completed",
        "prisma": {
            "identified": 10, "duplicates_removed": 1, "screened": 5,
            "excluded_tiab": 1, "sought_for_retrieval": 3,
            "assessed": 3, "excluded_fulltext": 1,
            "full_excluded_reports": ["P4"], "full_pending_reports": ["P4"],
            "included_reports": 2, "included_studies": 4,
        },
        "screening": [{"id": "P5", "access": "unavailable", "decision": "include"}],
        "synthesis_groups": [{"pooling_eligible": True, "pooled_estimate": {"k_studies": 1}}],
        "rob_assessments": [{"id": "S1", "overall": "high"}, {"id": "S2", "overall": "serious"}],
        "grade_certainty": "high",
        "evidence_matrix": [{"id": "E1", "doi": "10.9999/fabricated"}],
        "uncertainty": {"coverage": "local", "bias": "high", "gaps": "pending"},
    }), encoding="utf-8")
    wres = aud.audit_output(case_path, warn_only, mat)
    wcodes = {x["code"] for x in wres["warnings"]}
    assert wres["status"] == "PASS" and wres["error_count"] == 0
    assert {"prisma_identification_mismatch", "prisma_tiab_mismatch",
            "studies_exceed_reports", "pending_excluded_overlap", "pending_masked_as_completed",
            "unverified_fulltext_decision", "invalid_pooling_k", "grade_vs_rob_tension", "unverified_doi"} <= wcodes
    proc_w = subprocess.run(
        [sys.executable, "-B", str(SCRIPTS / "audit_output.py"),
         "--case", str(case_path), "--output", str(warn_only), "--materials", str(mat)],
        capture_output=True, text=True, encoding="utf-8",
    )
    assert proc_w.returncode == 0

    # Hard-FAIL (exit 1) ONLY on provable contract errors or literal placeholders
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({
        "case_id": "sr-case-01",
        "status": "completed",
        "prisma": {"identified": 1},
        "evidence_matrix": [{"id": "E1", "note": "TBD"}],
    }), encoding="utf-8")
    res = aud.audit_output(case_path, bad, mat)
    codes = {x["code"] for x in res["fix_items"]}
    assert res["status"] == "FAIL"
    assert {"missing_contract_field", "literal_placeholder"} <= codes

    proc = subprocess.run(
        [sys.executable, "-B", str(SCRIPTS / "audit_output.py"),
         "--case", str(case_path), "--output", str(bad), "--materials", str(mat)],
        capture_output=True, text=True, encoding="utf-8",
    )
    assert proc.returncode == 1
