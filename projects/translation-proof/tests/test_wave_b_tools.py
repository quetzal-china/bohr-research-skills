import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def test_inspect_inputs_detects_xml_scripts_and_dup_segment_ids(tmp_path):
    inp = tmp_path / "input"
    inp.mkdir()
    (inp / "source.json").write_text(
        json.dumps({"segments": [{"id": "s1", "source": "Not all samples <10%."}, {"id": "s1", "source": "Dup"}]}),
        encoding="utf-8",
    )
    (inp / "article.xml").write_text("<p>10<sup>4</sup> <inline-formula>x</inline-formula></p>", encoding="utf-8")
    out = tmp_path / "inv.json"
    proc = subprocess.run([sys.executable, str(SCRIPTS / "inspect_inputs.py"), str(inp), "--out", str(out)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    inv = json.loads(out.read_text(encoding="utf-8"))
    assert any("duplicate segment IDs" in w for w in inv["warnings"])
    assert any("sub/sup/formulas" in w for w in inv["warnings"])


def test_audit_output_warn_first_domain_and_hard_fail_contract(tmp_path):
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "tr-1", "output_contract": {"status": {"type": "string"}, "segments": {"type": "array"}}}), encoding="utf-8")
    good = tmp_path / "good.json"
    good.write_text(
        json.dumps({
            "case_id": "tr-1",
            "status": "ok",
            "glossary": [{"en": "flux", "zh": "通量"}],
            "segments": [{"id": "p1", "source": "Rate was 5.2 μm and <10%.", "zh": "速率为 5.2 μm 且 <10%。", "locator": "p.1"}],
        }),
        encoding="utf-8",
    )
    ok = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(good)], capture_output=True, text=True)
    assert ok.returncode == 0, ok.stdout

    # Domain issues (flipped bound, dup IDs, unit mismatch) stay soft-WARN (exit 0) per warn-first contract
    warn_case = tmp_path / "warn_case.json"
    warn_case.write_text(
        json.dumps({
            "case_id": "tr-1",
            "status": "ok",
            "segments": [
                {"id": "p1", "source": "Value was 5.2 μm and <10%.", "zh": "值为 5.2 mm 且 >10%。"},
                {"id": "p1", "source": "Another", "zh": "另一句"},
            ],
        }),
        encoding="utf-8",
    )
    r = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(warn_case)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
    rep = json.loads(r.stdout)
    assert any("inequality bound flipped" in w for w in rep["warnings"])
    assert any("duplicate segment IDs" in w for w in rep["warnings"])
    assert any("number+unit" in w for w in rep["warnings"])

    # Provable contract error (case_id mismatch + placeholder) triggers exit 1
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"case_id": "wrong", "status": "TODO", "segments": []}), encoding="utf-8")
    r_bad = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(bad)], capture_output=True, text=True)
    assert r_bad.returncode == 1
    rep_bad = json.loads(r_bad.stdout)
    assert any("case_id mismatch" in e for e in rep_bad["errors"])
    assert any("placeholder" in e for e in rep_bad["errors"])


def test_r3_glossary_drift_pm_pvalue_swapped_interval_and_xref(tmp_path):
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "tr-r3", "output_contract": {"status": {"type": "string"}, "segments": {"type": "array"}}}), encoding="utf-8")
    out = tmp_path / "out.json"
    out.write_text(
        json.dumps({
            "case_id": "tr-r3",
            "status": "ok",
            "glossary": [{"en": "flux", "zh": "通量"}],
            "segments": [{
                "id": "s1",
                "source": "The flux was 12.4 ± 0.8 (p = 0.003, CI [10, 15], Fig. 2 [7]).",
                "zh": "该流量为 12.4 ± 0.9（p = 0.03，区间 [15, 10]，图 3 [8]）。",
                "locator": "p.2",
            }],
        }),
        encoding="utf-8",
    )
    r = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
    rep = json.loads(r.stdout)
    assert rep["metrics"]["glossary_drift_count"] == 1
    assert rep["metrics"]["pm_or_ci_mismatches"] >= 3
    assert rep["metrics"]["xref_mismatches"] >= 2
    assert any("glossary_drift" in w for w in rep["warnings"])
    assert any("interval endpoints swapped" in w for w in rep["warnings"])
