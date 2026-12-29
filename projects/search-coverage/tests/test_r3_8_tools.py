import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def test_check_coverage_boolean_gaps_and_sensitivity(tmp_path):
    spec = {
        "queries": ["(tide AND coastal NOT river"],
        "databases": ["openalex"],
        "date_start": "2020-01-01",
        "M": 6,
        "U": 2,
        "K": 2,
        "N": 10,
    }
    sp = tmp_path / "cov.json"
    sp.write_text(json.dumps(spec), encoding="utf-8")
    out = tmp_path / "out.json"
    p = subprocess.run([sys.executable, str(SCRIPTS / "check_coverage.py"), str(sp), "--out", str(out)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert rep["sensitivity"]["conserved"] is True
    assert rep["sensitivity"]["primary_recall"] == 0.6
    assert rep["sensitivity"]["sensitivity_interval"] == [0.6, 0.8]
    assert any("unbalanced" in w for w in rep["warnings"])
    assert any("single_database" in w for w in rep["warnings"])
