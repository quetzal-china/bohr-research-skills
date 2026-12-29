import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def test_check_arguments_causal_and_linkage(tmp_path):
    spec = {
        "claims": [
            {"id": "c1", "claim": "Drug X proves recovery and causes remission.", "evidence": "", "requires_citation": True},
            {"id": "c2", "claim": "Drug X may be associated with improvement.", "evidence": "Table 2"},
        ]
    }
    sp = tmp_path / "ar.json"
    sp.write_text(json.dumps(spec), encoding="utf-8")
    out = tmp_path / "out.json"
    p = subprocess.run([sys.executable, str(SCRIPTS / "check_arguments.py"), str(sp), "--out", str(out)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert rep["unlinked_claims"] == ["c1"]
    assert len(rep["causal_unhedged"]) == 1
    assert rep["missing_citations"] == ["c1"]
