"""Round-4 adversarial edge-case tests for library-recovery."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import verify_recovery as vr  # noqa: E402


def test_r4_5_case_insensitive_collision_truncated_pdf_and_metadata_conflict(tmp_path: Path):
    src = tmp_path / "source"
    src.mkdir()
    (src / "a.txt").write_bytes(b"identical payload\n")
    (src / "b.txt").write_bytes(b"identical payload\n")
    (src / "trunc.pdf").write_bytes(b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n")  # missing %%EOF!
    sha = hashlib.sha256(b"identical payload\n").hexdigest()

    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({
        "actions": [
            {"before": "a.txt", "after": "lib/Report.txt", "sha256": sha, "version": "v1", "status": "copied"},
            {"before": "b.txt", "after": "lib/report.txt", "sha256": sha, "version": "v2", "status": "copied"},
            {"before": "trunc.pdf", "after": "lib/trunc.pdf", "status": "corrupted"},
        ]
    }), encoding="utf-8")

    rep = vr.verify_recovery(src, delivered_dir=None, plan_path=plan)
    assert rep["summary"]["case_insensitive_collisions"] == 1
    assert rep["summary"]["corrupted_pdf_count"] == 1
    assert rep["summary"]["metadata_conflicting_duplicates"] == 1
    joined = "\n".join(rep["warnings"])
    assert "case_insensitive_filesystem_collisions" in joined
    assert "truncated_or_corrupted_pdfs" in joined
    assert "byte_identical_metadata_conflicts" in joined
