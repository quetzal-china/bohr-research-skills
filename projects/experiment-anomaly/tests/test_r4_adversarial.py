import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def test_r4_inspect_inputs_detects_saturation_control_failure_and_unit_jump(tmp_path):
    inp = tmp_path / "input"
    inp.mkdir()
    rows = [
        "sample,batch,signal",
        "blank_1,B1,0.1",
        "blank_2,B1,0.1",
        "blank_3,B2,8.5",
        "S1,B1,10.0",
        "S2,B1,10.2",
        "S3,B1,9.9",
        "S4,B1,10.1",
        "S5,B1,10000.0",
        "S6,B2,100.0",
        "S7,B2,100.0",
        "S8,B2,100.0",
        "S9,B2,100.0",
    ]
    # Note: S5 is 10000.0 (unit jump >>50x median ~10.2), ceiling rail test on a dedicated column too
    rows2 = [
        "sample,batch,signal,clipped_ch",
        "blank_1,B1,0.1,5.0",
        "blank_2,B1,0.1,6.0",
        "blank_3,B2,8.5,7.0",
        "S1,B1,10.0,10.0",
        "S2,B1,10.2,12.0",
        "S3,B1,9.9,255.0",
        "S4,B1,10.1,255.0",
        "S5,B1,10000.0,255.0",
        "S6,B2,10.3,255.0",
        "S7,B2,9.8,14.0",
    ]
    (inp / "assay.csv").write_text("\n".join(rows2) + "\n", encoding="utf-8")
    out = tmp_path / "inv.json"
    proc = subprocess.run([sys.executable, str(SCRIPTS / "inspect_inputs.py"), str(inp), "--out", str(out)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    inv = json.loads(out.read_text(encoding="utf-8"))
    scan = [f for f in inv["files"] if f["path"] == "assay.csv"][0]["anomaly_scan"]
    assert any(s["column"] == "clipped_ch" and s["rail"] == "ceiling" for s in scan["saturation_candidates"])
    assert any(u["column"] == "signal" and u["value"] == 10000.0 for u in scan["unit_jump_candidates"])
    assert any(c["control_label"] == "blank_3" for c in scan["control_failure_candidates"])
    assert any("saturation_clipping" in w for w in inv["warnings"])
    assert any("unit_error_jump" in w for w in inv["warnings"])
    assert any("control_blank_failure" in w for w in inv["warnings"])


def test_r4_audit_warns_missing_falsification_magnitude_and_planned_framing_exit_zero(tmp_path):
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "ea-r4", "output_contract": {"status": {"type": "string"}}}), encoding="utf-8")
    out = tmp_path / "result.json"
    out.write_text(
        json.dumps({
            "case_id": "ea-r4",
            "status": "ok",
            "summary": "Trend baseline observed; outlier threshold triggered at row 5; cause hypothesis is batch; verify next.",
        }),
        encoding="utf-8",
    )
    proc = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(out)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout
    rep = json.loads(proc.stdout)
    assert any("missing_falsification_or_excluding_evidence" in w for w in rep["warnings"])
    assert any("missing_magnitude_and_subset" in w for w in rep["warnings"])
    assert any("unmarked_followup_framing" in w for w in rep["warnings"])
