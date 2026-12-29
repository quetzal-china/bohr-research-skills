import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def test_compare_studies_flags_missing_provenance_and_ambiguous_zero(tmp_path):
    rows = [
        {"id": "R1", "task": "cls", "metric": "F1", "value": 0},
        {"id": "R2", "task": "cls", "metric": "F1", "source_document_id": "d2", "locator": "T1", "value": 0.8},
    ]
    sp = tmp_path / "pm.json"
    sp.write_text(json.dumps(rows), encoding="utf-8")
    out = tmp_path / "out.json"
    p = subprocess.run([sys.executable, str(SCRIPTS / "compare_studies.py"), str(sp), "--out", str(out)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert rep["unanchored_rows"] == ["R1"]
    assert rep["ambiguous_zero_rows"] == ["R1"]
    assert any("missing_cell_provenance" in w for w in rep["warnings"])
    assert any("ambiguous_zero_vs_missing" in w for w in rep["warnings"])
