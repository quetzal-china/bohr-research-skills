import json
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def _make_pptx(path: Path, cx: int = 9144000, theme_color: str = "112233", text: str = "Clean slide") -> None:
    pres = (
        '<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
        f'<p:sldSz cx="{cx}" cy="6858000"/></p:presentation>'
    )
    theme = f'<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="{theme_color}"/>'
    layout = (
        '<p:sldLayout xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
        '<p:cSld name="Two Content"><p:spTree><p:sp><p:nvSpPr><p:nvPr><p:ph type="body" idx="2"/></p:nvPr></p:nvSpPr></p:sp></p:spTree></p:cSld>'
        '</p:sldLayout>'
    )
    slide = (
        '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        f'<p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>{text}</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>'
    )
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("ppt/presentation.xml", pres)
        zf.writestr("ppt/theme/theme1.xml", theme)
        zf.writestr("ppt/slideLayouts/slideLayout1.xml", layout)
        zf.writestr("ppt/slides/slide1.xml", slide)


def test_inspect_inputs_detects_aspect_ratio_shift(tmp_path):
    inp = tmp_path / "input"
    inp.mkdir()
    _make_pptx(inp / "source.pptx", cx=9144000)
    _make_pptx(inp / "target.pptx", cx=12192000)
    out = tmp_path / "inv.json"
    proc = subprocess.run([sys.executable, str(SCRIPTS / "inspect_inputs.py"), str(inp), "--out", str(out)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    inv = json.loads(out.read_text(encoding="utf-8"))
    assert any("aspect_ratio_change_detected" in w for w in inv["warnings"])


def test_audit_output_catches_template_lineage_drift(tmp_path):
    tpl = tmp_path / "template.pptx"
    _make_pptx(tpl, theme_color="ORIG")
    good_deck = tmp_path / "good.pptx"
    _make_pptx(good_deck, theme_color="ORIG")
    bad_deck = tmp_path / "bad.pptx"
    _make_pptx(bad_deck, theme_color="MUTATED", text="TBD")
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "sa-1", "output_contract": {"status": {"type": "string"}}}), encoding="utf-8")
    res = tmp_path / "result.json"
    res.write_text(json.dumps({"case_id": "sa-1", "status": "ok"}), encoding="utf-8")

    ok = subprocess.run(
        [sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(res), "--pptx", str(good_deck), "--template", str(tpl)],
        capture_output=True,
        text=True,
    )
    assert ok.returncode == 0, ok.stdout

    r = subprocess.run(
        [sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(res), "--pptx", str(bad_deck), "--template", str(tpl)],
        capture_output=True,
        text=True,
    )
    assert r.returncode == 1
    rep = json.loads(r.stdout)
    assert any("lineage" in e or "altered" in e for e in rep["errors"])
    assert any("placeholder" in e for e in rep["errors"])
