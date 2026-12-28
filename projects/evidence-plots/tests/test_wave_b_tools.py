import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def test_inspect_inputs_reports_missing_by_col(tmp_path):
    inp = tmp_path / "input"
    inp.mkdir()
    (inp / "obs.csv").write_text("id,group,val\n1,A,3.2\n2,B,NA\n", encoding="utf-8")
    (inp / "case.json").write_text(json.dumps({"case_id": "ep-1", "output_contract": ["status"]}), encoding="utf-8")
    out = tmp_path / "inv.json"
    p = subprocess.run([sys.executable, str(SCRIPTS / "inspect_inputs.py"), str(inp), "--out", str(out)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    inv = json.loads(out.read_text(encoding="utf-8"))
    assert inv["summary"]["table_count"] == 1
    assert any("missing values" in w for w in inv["warnings"])


def test_audit_output_warn_first(tmp_path):
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "ep-1", "output_contract": {"status": {"type": "string"}}}), encoding="utf-8")
    ok = tmp_path / "ok.json"
    ok.write_text(json.dumps({"case_id": "ep-1", "status": "ok"}), encoding="utf-8")
    r_ok = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(ok)], capture_output=True, text=True)
    assert r_ok.returncode == 0, r_ok.stdout
    assert json.loads(r_ok.stdout)["warnings"]

    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"case_id": "ep-1", "status": "{{missing}}"}), encoding="utf-8")
    r_bad = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(bad)], capture_output=True, text=True)
    assert r_bad.returncode == 1


def test_preflight_figure_detects_truncated_and_colorblind(tmp_path):
    svg = tmp_path / "fig.svg"
    svg.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg">'
        '<rect fill="#d62728" height="20"/><rect fill="#2ca02c" height="30"/><rect fill="#2ca02c" height="40"/>'
        '<text>50</text><text>100</text></svg>',
        encoding="utf-8",
    )
    csv_f = tmp_path / "d.csv"
    csv_f.write_text("g,v\nA,50\nB,100\n", encoding="utf-8")
    out = tmp_path / "pf.json"
    p = subprocess.run([sys.executable, str(SCRIPTS / "preflight_figure.py"), str(svg), "--data", str(csv_f), "--out", str(out)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert rep["possible_truncated_bar_axis"] is True
    assert rep["red_green_pair_detected"] is True
    assert rep["csv_cross_check"]["exact_overlap_count"] == 2
