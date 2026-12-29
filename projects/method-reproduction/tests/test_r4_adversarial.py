import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def test_r4_inspect_inputs_flags_unseeded_random_hardcoded_path_and_gpu_cue(tmp_path):
    inp = tmp_path / "input"
    inp.mkdir()
    (inp / "train.py").write_text(
        "import numpy as np\n"
        "DATA = '/home/author/private/dataset.csv'\n"
        "device = 'cuda'\n"
        "x = np.random.normal(size=10)\n",
        encoding="utf-8",
    )
    out = tmp_path / "inv.json"
    proc = subprocess.run([sys.executable, str(SCRIPTS / "inspect_inputs.py"), str(inp), "--out", str(out)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    inv = json.loads(out.read_text(encoding="utf-8"))
    assert "train.py" in inv["summary"]["unseeded_random_files"]
    assert "train.py" in inv["summary"]["hardcoded_path_files"]
    assert "cuda" in inv["summary"]["hardware_cues"]
    assert any("unseeded_randomness" in w for w in inv["warnings"])
    assert any("hardcoded_paths_detected" in w for w in inv["warnings"])
    assert any("hardware_accelerator_cues" in w for w in inv["warnings"])


def test_r4_audit_flags_sign_flip_and_blocked_verified_conflict_warn_only(tmp_path):
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "mr-r4", "output_contract": {"status": {"type": "string"}, "metrics": {"type": "array"}}}), encoding="utf-8")
    out = tmp_path / "result.json"
    out.write_text(
        json.dumps({
            "case_id": "mr-r4",
            "status": "verified",
            "environment": {"python": "3.11", "platform": "linux-cpu", "seed": 42},
            "notes": "Raw data unavailable; missing dataset so synthetic only check ran.",
            "metrics": [
                {"name": "ate_slope", "reported": 0.42, "reproduced": -0.15, "atol": 0.05, "cause": "preprocessing split bug"},
            ],
        }),
        encoding="utf-8",
    )
    proc = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(out)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout
    rep = json.loads(proc.stdout)
    assert rep["metrics"]["direction_of_effect_flips"] == 1
    assert rep["metrics"]["status_blocked_conflict"] is True
    assert any("direction_of_effect_flipped" in w for w in rep["warnings"])
    assert any("status_blocked_conflict" in w for w in rep["warnings"])
