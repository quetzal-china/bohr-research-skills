import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def test_score_screen_ranking_borderline_and_sensitivity(tmp_path):
    spec = {
        "budget_k": 2,
        "border_band": 0.1,
        "records": [
            {"id": "A", "scores": {"directness": 1.0, "object_match": 1.0, "evidence_completeness": 0.9, "method_fit": 0.9}},
            {"id": "B", "scores": {"directness": 0.8, "object_match": 0.7, "evidence_completeness": 0.7, "method_fit": 0.7}},
            {"id": "C", "scores": {"directness": 0.75, "object_match": 0.7, "evidence_completeness": 0.65, "method_fit": 0.7}},
            {"id": "D", "scores": {"directness": 0.1, "object_match": 0.1, "evidence_completeness": 0.1, "method_fit": 0.1}},
        ],
    }
    sp = tmp_path / "s.json"
    sp.write_text(json.dumps(spec), encoding="utf-8")
    out = tmp_path / "out.json"
    p = subprocess.run([sys.executable, str(SCRIPTS / "score_screen.py"), str(sp), "--out", str(out)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert rep["ranked"][0]["id"] == "A"
    assert "C" in rep["borderline_manual_review_ids"]
    assert rep["budget_sensitivity"]["k=2"] == ["A", "B"]
