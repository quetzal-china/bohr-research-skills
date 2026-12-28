"""Tests for v3 direct-input vault inspector and direct-output contract/hash auditor."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys

SKILL = Path(__file__).resolve().parents[1] / "skill"
sys.path.insert(0, str(SKILL))
import audit_output as aud  # noqa: E402
import inspect_vault_inputs as insp  # noqa: E402


def test_inspect_vault_inputs_aliases_collisions_empty_dirs_and_list_only(tmp_path: Path):
    src = tmp_path / "materials"
    (src / "v1").mkdir(parents=True)
    (src / "v2").mkdir(parents=True)
    (src / "empty_sub").mkdir()
    (src / "v1" / "paper.txt").write_text("version 1 DOI: 10.1000/abc.1\n", encoding="utf-8")
    (src / "v2" / "paper.txt").write_text("version 2 revised\n", encoding="utf-8")
    (src / "alias.txt").write_text("version 1 DOI: 10.1000/abc.1\n", encoding="utf-8")
    (src / "corrupt.pdf").write_bytes(b"not a pdf")
    (src / "locked.pdf").write_bytes(b"%PDF-1.4\n1 0 obj << /Encrypt 2 0 R >> endobj\n%%EOF\n")
    (src / "empty.txt").write_bytes(b"")

    rep = insp.inspect_vault_inputs(src)
    s = rep["summary"]
    assert s["regular_files"] == 6
    assert s["empty_directories"] == 1
    assert s["byte_alias_groups"] == 1
    assert s["same_name_different_bytes"] == 1
    assert "invalid_pdf_signature" in rep["anomalies_by_type"]
    assert "encrypted_pdf" in rep["anomalies_by_type"]
    assert "empty_file" in rep["anomalies_by_type"]

    lo = insp.inspect_vault_inputs(src, list_only=True)
    assert lo["list_only"] is True
    assert all("sha256" not in f for f in lo["files"])


def test_audit_output_pass_and_provable_fault_injection(tmp_path: Path):
    mat = tmp_path / "materials"
    mat.mkdir()
    (mat / "doc.txt").write_bytes(b"verified content\n")
    real_hash = hashlib.sha256(b"verified content\n").hexdigest()

    delivered = tmp_path / "delivered"
    delivered.mkdir()
    (delivered / "doc.txt").write_bytes(b"verified content\n")

    case_path = tmp_path / "case.json"
    case_path.write_text(json.dumps({
        "case_id": "rec-01",
        "output_contract": {
            "required_fields": ["case_id", "status", "files", "uncertainties"],
            "fields": {
                "case_id": {"type": "string"},
                "status": {"type": "string", "enum": ["complete", "partial", "failed"]},
                "files": {"type": "array"},
                "uncertainties": {"type": "array"},
            },
        },
    }), encoding="utf-8")

    good = tmp_path / "good.json"
    good.write_text(json.dumps({
        "case_id": "rec-01",
        "status": "complete",
        "files": [{"source_path": "doc.txt", "sha256": real_hash, "destination_path": "doc.txt", "status": "restored"}],
        "uncertainties": [],
    }), encoding="utf-8")
    assert aud.audit_output(case_path, good, mat, delivered)["status"] == "PASS"

    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({
        "case_id": "wrong",
        "status": "complete",
        "files": [
            {"source_path": "doc.txt", "sha256": "f" * 64, "destination_path": "missing.txt", "status": "restored"},
        ],
        "note": "TODO fill later",
    }), encoding="utf-8")
    res = aud.audit_output(case_path, bad, mat, delivered)
    codes = {x["code"] for x in res["fix_items"]}
    warn_codes = {x["code"] for x in res["warnings"]}
    assert res["status"] == "FAIL"
    assert {"case_id_mismatch", "missing_contract_field", "literal_placeholder",
            "missing_delivered_artifact"} <= codes
    assert "sha256_mismatch" in warn_codes

    proc = subprocess.run(
        [sys.executable, "-B", str(SKILL / "audit_output.py"),
         "--case", str(case_path), "--output", str(bad), "--materials", str(mat), "--delivered", str(delivered)],
        capture_output=True, text=True, encoding="utf-8",
    )
    assert proc.returncode == 1
