"""Round-3 tests for DAG lineage, sample-flow conservation, and replay checksum verification."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import audit_output as aud  # noqa: E402
import verify_pipeline as vp  # noqa: E402


def test_verify_pipeline_checks_dag_flow_checksums_and_csv(tmp_path: Path):
    raw_csv = tmp_path / "raw.csv"
    raw_csv.write_bytes(b"id,val\n1,10\n2,20\n3,30\n")
    art_csv = tmp_path / "clean.csv"
    art_csv.write_bytes(b"id,val\n1,10\n2,20\n")
    real_sha = hashlib.sha256(b"id,val\n1,10\n2,20\n").hexdigest()

    good_manifest = {
        "steps": [
            {"id": "ingest", "op": "load", "n_in": 3, "n_out": 3, "n_dropped": 0},
            {"id": "filter", "op": "filter", "depends_on": ["ingest"], "n_in": 3, "n_dropped": 1, "n_out": 2,
             "artifacts": [{"path": "clean.csv", "sha256": real_sha}]},
        ]
    }
    ok = vp.verify_pipeline(good_manifest, base_dir=tmp_path, raw_csv=raw_csv, value_col="val")
    assert ok["dag_acyclic"] is True
    assert ok["topological_order"] == ["ingest", "filter"]
    assert ok["checksums_verified"] == 1
    assert ok["warnings"] == []
    assert ok["independent_recomputation"]["mean"] == 20.0

    bad_manifest = {
        "steps": [
            {"id": "s1", "op": "filter", "depends_on": ["s2"], "n_in": 10, "n_dropped": 2, "n_out": 9},
            {"id": "s2", "op": "join", "depends_on": ["s1", "missing_step"], "n_in": 9, "n_out": 25,
             "artifacts": [{"path": "clean.csv", "sha256": "0" * 64}]},
        ]
    }
    bad = vp.verify_pipeline(bad_manifest, base_dir=tmp_path)
    assert bad["dag_acyclic"] is False
    joined = "\n".join(bad["warnings"])
    assert "dag_cycle_detected" in joined
    assert "dangling_dependency" in joined
    assert "sample_flow_mismatch" in joined
    assert "unexplained_join_inflation" in joined
    assert "checksum_mismatch" in joined

    # Warn-first audit_output returns exit 0 on valid contract while surfacing DAG warnings
    case_path = tmp_path / "case.json"
    case_path.write_text(json.dumps({"case_id": "ap-01", "output_contract": ["case_id", "steps"]}), encoding="utf-8")
    out_path = tmp_path / "result.json"
    out_path.write_text(json.dumps({"case_id": "ap-01", "unit": "row", "sha256": real_sha, "check": True, **bad_manifest}), encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, "-B", str(SCRIPTS / "audit_output.py"), "--case", str(case_path), "--output", str(out_path)],
        capture_output=True, text=True, encoding="utf-8",
    )
    assert proc.returncode == 0
    assert any("pipeline_lineage:" in w for w in json.loads(proc.stdout)["warnings"])
