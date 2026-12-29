import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def test_bottleneck_consumable_shortfall_and_missing_fallback(tmp_path):
    spec = {
        "id": "v2",
        "tasks": [{"id": "T1", "duration": 2, "cost": 10}],
        "consumables": [
            {"name": "buffer_mL", "samples": 10, "per_sample": 5, "loss_rate": 0.2, "qc_units": 5, "available_stock": 50, "unit": "mL"}
        ],
    }
    sp = tmp_path / "c.json"
    sp.write_text(json.dumps(spec), encoding="utf-8")
    out = tmp_path / "out.json"
    p = subprocess.run([sys.executable, str(SCRIPTS / "bottleneck_analyzer.py"), str(sp), "--out", str(out)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert rep["feasible"] is False
    assert rep["consumable_checks"][0]["required"] == 65.0
    assert rep["consumable_checks"][0]["shortfall"] == 15.0
    assert any(b["kind"] == "consumable_shortfall" for b in rep["hard_blockers"])
    assert any(r["kind"] == "missing_fallback_plan" for r in rep["mitigable_risks"])
