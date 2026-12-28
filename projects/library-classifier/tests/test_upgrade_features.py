"""Tests for v3 direct-input inspector, direct-output contract auditor, anomaly detection, and CLI dispatch."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import zipfile

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import audit_output as aud  # noqa: E402
import inspect_library as insp  # noqa: E402
import organize as org  # noqa: E402


def _make_docx(path: Path, text: str):
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>"
    )
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("word/document.xml", doc_xml)


def _make_blank_pdf(path: Path):
    path.write_bytes(
        b"%PDF-1.4\n1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >> endobj\n"
        b"trailer << /Size 4 /Root 1 0 R >>\n%%EOF\n"
    )


def test_inspect_library_detects_duplicates_versions_catalogs_and_anomalies(tmp_path: Path):
    src = tmp_path / "materials"
    (src / "a").mkdir(parents=True)
    (src / "b").mkdir(parents=True)

    preprint_body = "Graph Scaling Laws\nDOI: 10.5555/graph.2024\narXiv:2401.01234v1\nPreprint\nReferences\nDOI: 10.9999/cited\n"
    published_body = "Graph Scaling Laws\nDOI: 10.5555/graph.2024\nProceedings published final\n"
    (src / "a" / "paper.txt").write_text(preprint_body, encoding="utf-8")
    (src / "b" / "paper.txt").write_text(published_body, encoding="utf-8")
    (src / "copy_of_preprint.txt").write_text(preprint_body, encoding="utf-8")
    (src / "corrupt.pdf").write_bytes(b"not a pdf")
    (src / "locked.pdf").write_bytes(b"%PDF-1.4\n1 0 obj << /Encrypt 2 0 R >> endobj\n%%EOF\n")
    (src / "gbk_note.txt").write_bytes("中文科研笔记\n".encode("gbk"))
    (src / "empty.txt").write_bytes(b"")
    (src / "broken.json").write_text("{bad", encoding="utf-8")
    (src / "catalog.csv").write_text("file,project\npaper.txt,graph\n", encoding="utf-8")
    _make_docx(src / "memo.docx", "Version note DOI: 10.5555/graph.2024")
    _make_blank_pdf(src / "scan.pdf")

    report = insp.inspect_library(src)
    assert report["summary"]["regular_files"] == 11
    assert report["summary"]["exact_duplicate_clusters"] == 1
    assert set(report["exact_duplicate_clusters"][0]["files"]) == {"a/paper.txt", "copy_of_preprint.txt"}
    assert report["summary"]["same_name_different_bytes_groups"] == 1
    assert any(c["basis"] == "doi:10.5555/graph.2024" for c in report["potential_version_clusters"])

    by_path = {f["source_path"]: f for f in report["files"]}
    # References section DOI must NOT pollute front cues
    assert by_path["a/paper.txt"]["cues"]["dois"] == ["10.5555/graph.2024"]
    assert "corrupted_file" in by_path["corrupt.pdf"]["anomalies"]
    assert "encrypted_pdf" in by_path["locked.pdf"]["anomalies"]
    assert "mojibake_encoding" in by_path["gbk_note.txt"]["anomalies"]
    assert "empty_file" in by_path["empty.txt"]["anomalies"]
    assert "corrupted_file" in by_path["broken.json"]["anomalies"]
    assert any(c["source_path"] == "catalog.csv" and c["rows"] == 1 for c in report["catalogs"])

    # CLI dispatch via organize.py inspect works identically
    out_json = tmp_path / "inspect.json"
    proc = subprocess.run(
        [sys.executable, "-B", str(SCRIPTS / "organize.py"), "inspect", "--source", str(src), "--out", str(out_json)],
        capture_output=True, text=True, encoding="utf-8", check=True,
    )
    assert json.loads(proc.stdout)["exact_duplicate_clusters"] == 1
    assert out_json.is_file()


def test_audit_output_pass_and_fault_injection(tmp_path: Path):
    mat = tmp_path / "materials"
    mat.mkdir()
    (mat / "v1.txt").write_text("Preprint text\n", encoding="utf-8")
    (mat / "v2.txt").write_text("Published text\n", encoding="utf-8")
    (mat / "v1_dup.txt").write_text("Preprint text\n", encoding="utf-8")

    h_v1 = org.sha256(mat / "v1.txt")
    h_v2 = org.sha256(mat / "v2.txt")

    case_path = tmp_path / "case.json"
    case_path.write_text(json.dumps({
        "case_id": "lib-case-01",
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

    good_out = tmp_path / "result_good.json"
    good_out.write_text(json.dumps({
        "case_id": "lib-case-01",
        "status": "complete",
        "files": [
            {"source_path": "v1.txt", "sha256": h_v1, "exact_duplicate_of": None},
            {"source_path": "v1_dup.txt", "sha256": h_v1, "exact_duplicate_of": "v1.txt"},
            {"source_path": "v2.txt", "sha256": h_v2, "exact_duplicate_of": None},
        ],
        "uncertainties": [],
    }), encoding="utf-8")

    ok = aud.audit_output(case_path, good_out, mat)
    assert ok["status"] == "PASS" and ok["error_count"] == 0

    # Fault 1: missing contract field + wrong case_id + silent file drop + forged sha256 + false exact_duplicate
    bad_out = tmp_path / "result_bad.json"
    bad_out.write_text(json.dumps({
        "case_id": "wrong-id",
        "status": "complete",
        "files": [
            {"source_path": "v1.txt", "sha256": "0" * 64, "exact_duplicate_of": None},
            {"source_path": "v2.txt", "sha256": h_v2, "exact_duplicate_of": "v1.txt"},
        ],
    }), encoding="utf-8")
    bad = aud.audit_output(case_path, bad_out, mat)
    codes = {item["code"] for item in bad["fix_items"]}
    warn_codes = {item["code"] for item in bad["warnings"]}
    assert bad["status"] == "FAIL"
    assert {"case_id_mismatch", "missing_contract_field"} <= codes
    assert {"silent_file_drop", "sha256_mismatch", "false_exact_duplicate"} <= warn_codes

    # Fault 2: NaN rejected strictly via CLI exit code 1
    nan_out = tmp_path / "result_nan.json"
    nan_out.write_text('{"case_id": "lib-case-01", "status": "complete", "files": [], "uncertainties": [], "score": NaN}', encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, "-B", str(SCRIPTS / "organize.py"), "audit-output",
         "--case", str(case_path), "--output", str(nan_out), "--materials", str(mat)],
        capture_output=True, text=True, encoding="utf-8",
    )
    assert proc.returncode == 1
    assert json.loads(proc.stdout)["fix_items"][0]["code"] == "invalid_json"
