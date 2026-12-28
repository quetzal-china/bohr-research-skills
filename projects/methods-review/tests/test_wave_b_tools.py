import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def test_inspect_inputs_scans_stat_cues(tmp_path):
    inp = tmp_path / "input"
    inp.mkdir()
    (inp / "paper.md").write_text("Paired t-test gave t = 2.4, df = 9, p = 0.04, n = 10.", encoding="utf-8")
    (inp / "case.json").write_text(json.dumps({"case_id": "mv-1", "output_contract": ["status"]}), encoding="utf-8")
    out = tmp_path / "inv.json"
    p = subprocess.run([sys.executable, str(SCRIPTS / "inspect_inputs.py"), str(inp), "--out", str(out)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    inv = json.loads(out.read_text(encoding="utf-8"))
    assert len(inv["summary"]["stat_cues_seen"]) >= 3


def test_audit_output_warn_first(tmp_path):
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "mv-1", "output_contract": {"status": {"type": "string"}}}), encoding="utf-8")
    ok = tmp_path / "ok.json"
    ok.write_text(json.dumps({"case_id": "mv-1", "status": "ok"}), encoding="utf-8")
    r_ok = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(ok)], capture_output=True, text=True)
    assert r_ok.returncode == 0, r_ok.stdout
    assert json.loads(r_ok.stdout)["warnings"]

    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"case_id": "wrong", "status": "ok"}), encoding="utf-8")
    r_bad = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(bad)], capture_output=True, text=True)
    assert r_bad.returncode == 1


def test_check_rigor_flags_multitest_df_and_leakage(tmp_path):
    doc = tmp_path / "ms.md"
    doc.write_text(
        "Paired trial (n = 8) analyzed by independent t-test (df = 25, p = 0.01, p = 0.02, p = 0.03). "
        "Data were normalized before the entire dataset was split.",
        encoding="utf-8",
    )
    out = tmp_path / "rigor.json"
    p = subprocess.run([sys.executable, str(SCRIPTS / "check_rigor.py"), str(doc), "--out", str(out)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    kinds = {f["kind"] for f in json.loads(out.read_text(encoding="utf-8"))["flags"]}
    assert "multiple_testing_unmentioned" in kinds
    assert "df_exceeds_or_mismatches_n" in kinds
    assert "paired_vs_independent_cue_cooccur" in kinds
    assert "potential_preprocessing_leakage" in kinds
