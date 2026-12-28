import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def test_inspect_inputs_xml_dedup_and_missing_branch(tmp_path):
    xml_dir = tmp_path / "with_xml"
    (xml_dir / "artifacts").mkdir(parents=True)
    xml_text = '<article><body><disp-formula id="eq1"><math id="m1"><mfrac><msub><mi>x</mi><mn>0</mn></msub><mi>t</mi></mfrac></math></disp-formula></body></article>'
    (xml_dir / "artifacts" / "publisher-source.xml").write_text(xml_text, encoding="utf-8")
    (xml_dir / "artifacts" / "source-formulas.xml").write_text(xml_text, encoding="utf-8")
    (xml_dir / "case.json").write_text(json.dumps({"case_id": "eq-a", "output_contract": ["status", "formulas"]}), encoding="utf-8")
    out1 = tmp_path / "inv1.json"
    p1 = subprocess.run([sys.executable, str(SCRIPTS / "inspect_inputs.py"), str(xml_dir), "--out", str(out1)], capture_output=True, text=True)
    assert p1.returncode == 0, p1.stderr
    inv1 = json.loads(out1.read_text(encoding="utf-8"))
    assert inv1["branch"] == "has_mathml_xml"
    assert any("overlapping_formula_ids_across_xml" in w for w in inv1["warnings"])

    no_eq = tmp_path / "no_eq"
    no_eq.mkdir()
    (no_eq / "paper.md").write_text("Only summary metrics reported: accuracy = 0.82.", encoding="utf-8")
    out2 = tmp_path / "inv2.json"
    p2 = subprocess.run([sys.executable, str(SCRIPTS / "inspect_inputs.py"), str(no_eq), "--out", str(out2)], capture_output=True, text=True)
    assert p2.returncode == 0, p2.stderr
    assert json.loads(out2.read_text(encoding="utf-8"))["branch"] == "no_formula_representation_detected"


def test_verify_formula_dimensions_and_boundaries(tmp_path):
    spec = {
        "symbol_dims": {
            "v": [0, 1, -1, 0, 0, 0, 0],
            "x": [0, 1, 0, 0, 0, 0, 0],
            "t": [0, 0, 1, 0, 0, 0, 0],
            "m": [1, 0, 0, 0, 0, 0, 0],
        },
        "equations": [
            {"id": "ok_eq", "lhs": "v", "rhs": "x / t"},
            {"id": "bad_eq", "lhs": "v + m", "rhs": "x / t"},
        ],
        "evaluations": [
            {"label": "normal", "lhs": "x / t", "expected": 2.5, "values": {"x": 5.0, "t": 2.0}},
            {"label": "zero_div", "lhs": "x / t", "expected": 0.0, "values": {"x": 1.0, "t": 0.0}},
        ],
    }
    sp = tmp_path / "spec.json"
    sp.write_text(json.dumps(spec), encoding="utf-8")
    out = tmp_path / "verify.json"
    p = subprocess.run([sys.executable, str(SCRIPTS / "verify_formula.py"), str(sp), "--out", str(out)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert rep["dimensional_checks"][0]["status"] == "pass"
    assert rep["dimensional_checks"][1]["status"] == "error"
    assert rep["boundary_evaluations"][0]["status"] == "pass"
    assert rep["boundary_evaluations"][1]["status"] == "domain_error"


def test_audit_output_warn_first_and_contract_hard_fail(tmp_path):
    no_eq = tmp_path / "no_eq"
    no_eq.mkdir()
    (no_eq / "paper.md").write_text("No equations available.", encoding="utf-8")
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "eq-01", "output_contract": {"status": {"type": "string"}, "symbols": {"type": "array"}}}), encoding="utf-8")

    warn_out = tmp_path / "warn.json"
    warn_out.write_text(
        json.dumps({
            "case_id": "eq-01",
            "status": "complete",
            "symbols": [],
            "summary": "Fully reproduced the model.",
            "numeric_check": {"status": "insufficient_evidence", "computed_si": 0},
        }),
        encoding="utf-8",
    )
    rw = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(warn_out), "--materials", str(no_eq)], capture_output=True, text=True)
    assert rw.returncode == 0, rw.stdout
    rep = json.loads(rw.stdout)
    assert any("full_reproduction" in w for w in rep["warnings"])
    assert any("zero-filling" in w for w in rep["warnings"])

    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"case_id": "wrong", "status": "TODO"}), encoding="utf-8")
    rb = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(bad)], capture_output=True, text=True)
    assert rb.returncode == 1
