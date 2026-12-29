import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def test_verify_grounding_separates_supported_restricted_missing_conflict(tmp_path):
    spec = {
        "documents": [
            {"id": "d1", "access": "authorized", "text": "Group A reached 42.1 ppb."},
            {"id": "d2", "access": "authorized", "text": "Group A reached 55.0 ppb."},
            {"id": "d3", "access": "restricted", "text": "Secret value 99.9 ppb."},
        ],
        "claims": [
            {"id": "c1", "source_id": "d1", "quote": "reached 42.1 ppb"},
            {"id": "c2", "source_ids": ["d1", "d2"], "text": "42.1 vs 55.0", "value": 42.1},
            {"id": "c3", "source_id": "d3", "quote": "Secret value 99.9"},
            {"id": "c4", "source_id": "d1", "quote": "completely absent text"},
        ],
    }
    sp = tmp_path / "g.json"
    sp.write_text(json.dumps(spec), encoding="utf-8")
    out = tmp_path / "out.json"
    p = subprocess.run([sys.executable, str(SCRIPTS / "verify_grounding.py"), str(sp), "--out", str(out)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    by_id = {r["id"]: r["status"] for r in json.loads(out.read_text(encoding="utf-8"))["results"]}
    assert by_id == {"c1": "supported", "c2": "cross_doc_conflict", "c3": "acl_restricted", "c4": "missing_evidence"}
