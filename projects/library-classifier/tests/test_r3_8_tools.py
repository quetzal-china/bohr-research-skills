import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def test_classify_helper_detects_conflicts_and_imbalance(tmp_path):
    spec = {
        "taxonomy": ["paper", "dataset"],
        "multi_label": False,
        "records": [
            {"id": "r1", "label": "paper", "sha256": "aaa", "year": 2023},
            {"id": "r2", "label": "dataset", "sha256": "aaa", "year": 2024},
            {"id": "r3", "labels": ["paper", "unknown"]},
            {"id": "r4", "label": ""},
            {"id": "r5", "doi": "10.1000/v", "sha256": "b1", "label": "paper"},
            {"id": "r6", "doi": "10.1000/v", "sha256": "b2", "label": "paper"},
        ],
    }
    sp = tmp_path / "rec.json"
    sp.write_text(json.dumps(spec), encoding="utf-8")
    out = tmp_path / "out.json"
    p = subprocess.run([sys.executable, str(SCRIPTS / "classify_helper.py"), str(sp), "--out", str(out)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert rep["sha_conflicts"]
    assert rep["doi_version_groups"]
    assert rep["unknown_tags"]
    assert rep["multi_label_violations"] == ["r3"]
    assert rep["unclassified_ids"] == ["r4"]
