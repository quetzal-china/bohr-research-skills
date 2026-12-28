import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def test_normalize_units_lod_asym_temp_and_eu(tmp_path):
    spec = {
        "records": [
            {"id": "1", "raw_value": "<0.5", "unit": "mM", "target_unit": "µM"},
            {"id": "2", "raw_value": "25 ± 1.5", "unit": "°C", "target_unit": "K"},
            {"id": "3", "raw_value": "1,25", "unit": "kJ", "target_unit": "J", "decimal_style": "eu"},
            {"id": "4", "raw_value": "1,234", "unit": "mg", "target_unit": "g"},
            {"id": "5", "raw_value": "10 +0.4/-0.2", "unit": "eV", "target_unit": "meV"},
            {"id": "6", "raw_value": "5", "unit": "mM", "target_unit": "kg"},
        ]
    }
    sp = tmp_path / "nu.json"
    sp.write_text(json.dumps(spec), encoding="utf-8")
    out = tmp_path / "out.json"
    p = subprocess.run([sys.executable, str(SCRIPTS / "normalize_units.py"), str(sp), "--out", str(out)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    by_id = {r["id"]: r for r in json.loads(out.read_text(encoding="utf-8"))["records"]}
    assert by_id["1"]["status"] == "censored" and by_id["1"]["operator"] == "<" and abs(by_id["1"]["value"] - 500.0) < 1e-6
    assert abs(by_id["2"]["value"] - 298.15) < 1e-6 and by_id["2"]["err_pm"] == 1.5
    assert abs(by_id["3"]["value"] - 1250.0) < 1e-6
    assert by_id["4"]["status"] == "needs_review"  # ambiguous comma
    assert abs(by_id["5"]["value"] - 10000.0) < 1e-3 and abs(by_id["5"]["err_plus"] - 400.0) < 1e-3
    assert by_id["6"]["status"] == "needs_review"  # incompatible dimension
