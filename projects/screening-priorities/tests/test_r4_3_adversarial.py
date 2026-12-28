import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def test_score_screen_detects_duplicates_cutoff_tie_and_missing_rationale(tmp_path):
    spec = {
        "budget_k": 2,
        "records": [
            {"id": "r1", "doi": "10.1000/dup", "scores": {"directness": 1.0, "object_match": 1.0, "evidence_completeness": 1.0, "method_fit": 1.0}, "rationale": "ok"},
            {"id": "r2", "doi": "10.1000/dup", "scores": {"directness": 0.5, "object_match": 0.5, "evidence_completeness": 0.5, "method_fit": 0.5}},
            {"id": "r3", "scores": {"directness": 0.5, "object_match": 0.5, "evidence_completeness": 0.5, "method_fit": 0.5}, "rationale": "tied"},
        ],
    }
    sp = tmp_path / "sc.json"
    sp.write_text(json.dumps(spec), encoding="utf-8")
    out = tmp_path / "out.json"
    p = subprocess.run([sys.executable, str(SCRIPTS / "score_screen.py"), str(sp), "--out", str(out)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert rep["tie_at_cutoff"] is True
    assert rep["duplicate_groups"]
    assert rep["missing_rationale_ids"] == ["r2"]
    assert any("duplicate_before_ranking" in w for w in rep["warnings"])
    assert any("tie_at_cutoff" in w for w in rep["warnings"])
