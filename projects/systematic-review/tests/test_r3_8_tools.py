import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def test_verify_prisma_conservation_and_grade_tension(tmp_path):
    spec = {
        "identified": 100,
        "duplicates_removed": 20,
        "screened": 80,
        "title_abstract_excluded": 50,
        "assessed_fulltext": 30,
        "fulltext_excluded": 18,
        "pending": 2,
        "included_reports": 10,
        "included_studies": 12,
        "status": "complete",
        "fulltext_exclusion_reasons": {"wrong_outcome": 10, "wrong_pop": 5},
        "rob_assessments": [{"overall": "high"}, {"overall": "serious"}],
        "grade_certainty": "high",
    }
    sp = tmp_path / "pr.json"
    sp.write_text(json.dumps(spec), encoding="utf-8")
    out = tmp_path / "out.json"
    p = subprocess.run([sys.executable, str(SCRIPTS / "verify_prisma.py"), str(sp), "--out", str(out)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert rep["all_conserved"] is False
    assert any("studies_exceed_reports" in w for w in rep["warnings"])
    assert any("pending_but_complete" in w for w in rep["warnings"])
    assert any("grade_vs_rob_tension" in w for w in rep["warnings"])
