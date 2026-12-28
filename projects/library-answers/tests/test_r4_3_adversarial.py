import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def test_verify_grounding_acl_leak_and_abstention_advisories(tmp_path):
    spec = {
        "documents": [
            {"id": "pub", "access": "authorized", "text": "Only public count 12."},
            {"id": "priv", "access": "restricted", "text": "Confidential salary 99999."},
        ],
        "claims": [
            {"id": "leak", "source_id": "priv", "quote": "99999", "answer_contains_value": True},
            {"id": "unabstained", "source_id": "pub", "quote": "nonexistent fact", "abstained": False},
        ],
    }
    sp = tmp_path / "la.json"
    sp.write_text(json.dumps(spec), encoding="utf-8")
    out = tmp_path / "out.json"
    p = subprocess.run([sys.executable, str(SCRIPTS / "verify_grounding.py"), str(sp), "--out", str(out)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert rep["potential_acl_leaks"] == 1
    by_id = {r["id"]: r for r in rep["results"]}
    assert any("acl_leak" in a for a in by_id["leak"]["advisories"])
    assert any("should_abstain" in a for a in by_id["unabstained"]["advisories"])
