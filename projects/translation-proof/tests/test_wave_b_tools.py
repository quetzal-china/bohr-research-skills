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


def test_audit_output_catches_bound_flip_dup_ids_and_unit_mismatch(tmp_path):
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

    bad = tmp_path / "bad.json"
    bad.write_text(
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
    r = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(bad)], capture_output=True, text=True)
    assert r.returncode == 1
    rep = json.loads(r.stdout)
    assert any("inequality bound flipped" in e for e in rep["errors"])
    assert any("duplicate segment IDs" in e for e in rep["errors"])
    assert any("number+unit" in w for w in rep["warnings"])
