"""Unit and fault-injection tests for library-answers inspect_inputs.py and audit_output.py."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1] / "skill"
INSPECT = SKILL_DIR / "scripts" / "inspect_inputs.py"
AUDIT = SKILL_DIR / "scripts" / "audit_output.py"


def _run(script: Path, *args: str) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUTF8"] = "1"
    return subprocess.run(
        [sys.executable, "-X", "utf8", str(script), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=30,
        check=False,
    )


def test_inspect_inputs_detects_dupes_versions_acl_and_non_utf8(tmp_path: Path) -> None:
    (tmp_path / "acl_manifest.json").write_text(json.dumps({"restricted": ["secret.txt"]}), encoding="utf-8")
    (tmp_path / "paper_v1.txt").write_text("MultiNLI 86.7 (+5.6%) DOI: 10.1000/test.1", encoding="utf-8")
    (tmp_path / "paper_v2.txt").write_text("MultiNLI 86.7 (+4.6%) DOI: 10.1000/test.1", encoding="utf-8")
    (tmp_path / "copy_of_v1.txt").write_text("MultiNLI 86.7 (+5.6%) DOI: 10.1000/test.1", encoding="utf-8")
    (tmp_path / "garbled.txt").write_bytes(b"\xff\xfe\x80\x81")

    out_inv = tmp_path / "inv.json"
    res = _run(INSPECT, str(tmp_path), "--out", str(out_inv))
    assert res.returncode == 0, res.stderr
    inv = json.loads(out_inv.read_text(encoding="utf-8"))
    assert inv["total_files"] == 5
    assert "acl_manifest.json" in inv["acl_or_manifest_candidates"]
    assert any(set(g["paths"]) == {"paper_v1.txt", "copy_of_v1.txt"} for g in inv["exact_byte_duplicates"])
    assert any("paper_v1.txt" in g["paths"] and "paper_v2.txt" in g["paths"] for g in inv["same_stem_different_content"])
    assert any(u["path"] == "garbled.txt" for u in inv["unreadable_or_scanned"])


def test_audit_output_contract_pass_fail_and_soft_warn(tmp_path: Path) -> None:
    mat = tmp_path / "materials"
    mat.mkdir()
    (mat / "paper_v1.txt").write_text("BERT achieves 86.7 on MultiNLI matched split.", encoding="utf-8")

    case_p = tmp_path / "case.json"
    case_p.write_text(json.dumps({
        "case_id": "qa-01",
        "output_contract": {
            "type": "object",
            "required": ["case_id", "status", "answers"],
            "properties": {
                "case_id": {"type": "string"},
                "status": {"type": "string", "enum": ["ok", "partial", "insufficient_evidence"]},
                "answers": {"type": "array"},
            },
        },
    }), encoding="utf-8")

    # 1. Valid output -> exit 0
    out_p = tmp_path / "result.json"
    out_p.write_text(json.dumps({
        "case_id": "qa-01",
        "status": "ok",
        "answers": [{
            "claim": "MultiNLI score is 86.7",
            "file": "paper_v1.txt",
            "version": "v1",
            "quote": "BERT achieves 86.7 on MultiNLI matched split.",
            "conflict_note": "No conflict in single version.",
        }],
    }), encoding="utf-8")
    r_ok = _run(AUDIT, "--case", str(case_p), "--output", str(out_p), "--materials", str(mat))
    assert r_ok.returncode == 0, r_ok.stdout
    rep = json.loads(r_ok.stdout)
    assert rep["status"] == "pass" and rep["errors"] == []

    # 2. Tampered case_id -> exit 1
    out_p.write_text(json.dumps({"case_id": "WRONG", "status": "ok", "answers": []}), encoding="utf-8")
    assert _run(AUDIT, "--case", str(case_p), "--output", str(out_p)).returncode == 1

    # 3. Missing required key -> exit 1
    out_p.write_text(json.dumps({"case_id": "qa-01", "status": "ok"}), encoding="utf-8")
    assert _run(AUDIT, "--case", str(case_p), "--output", str(out_p)).returncode == 1

    # 4. Invalid NaN -> exit 1
    out_p.write_text('{"case_id": "qa-01", "status": "ok", "answers": [NaN]}', encoding="utf-8")
    assert _run(AUDIT, "--case", str(case_p), "--output", str(out_p)).returncode == 1

    # 5. Placeholder -> exit 1
    out_p.write_text(json.dumps({"case_id": "qa-01", "status": "ok", "answers": [{"text": "TODO fill"}]}), encoding="utf-8")
    assert _run(AUDIT, "--case", str(case_p), "--output", str(out_p)).returncode == 1

    # 6. Heuristic warnings ONLY (missing locator & unmatched quote) -> exit 0 (non-blocking)
    out_p.write_text(json.dumps({
        "case_id": "qa-01",
        "status": "ok",
        "answers": [{"claim": "Summary", "quote": "This phrase does not exist anywhere in text."}],
    }), encoding="utf-8")
    r_warn = _run(AUDIT, "--case", str(case_p), "--output", str(out_p), "--materials", str(mat))
    assert r_warn.returncode == 0
    rep_w = json.loads(r_warn.stdout)
    assert rep_w["status"] == "pass" and len(rep_w["warnings"]) >= 1
