import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def test_design_power_carryover_batch_and_stopping_rule_flags(tmp_path):
    spec = {
        "crossover": True,
        "washout_or_reset": False,
        "batches": 3,
        "blocked_across_batches": False,
        "controls": {"negative": True, "positive": True},
        "randomized": True,
        "blinded": True,
        "independent_unit": "subject",
    }
    sp = tmp_path / "d.json"
    sp.write_text(json.dumps(spec), encoding="utf-8")
    out = tmp_path / "out.json"
    p = subprocess.run([sys.executable, str(SCRIPTS / "design_power.py"), str(sp), "--out", str(out)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    ws = json.loads(out.read_text(encoding="utf-8"))["warnings"]
    assert any("carryover_risk" in w for w in ws)
    assert any("batch_confounding_risk" in w for w in ws)
    assert any("missing_primary_endpoint" in w for w in ws)
    assert any("missing_stopping_rule" in w for w in ws)
