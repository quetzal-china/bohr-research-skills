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


def test_r3_theme_font_override_aspect_ratio_and_source_anchors(tmp_path):
    import struct
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "sa-r3", "output_contract": {"status": {"type": "string"}}}), encoding="utf-8")
    res = tmp_path / "result.json"
    res.write_text(json.dumps({"case_id": "sa-r3", "status": "ok"}), encoding="utf-8")
    mat = tmp_path / "materials"
    mat.mkdir()
    (mat / "paper.md").write_text("As shown in Fig. 1 and Table 2, efficiency reached 94.2% at 300 K.", encoding="utf-8")

    # Minimal PNG header with 200x100 (aspect ratio 2.0) placed in 1:1 box (distorted!)
    png_hdr = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", 200, 100) + b"\x08\x02\x00\x00\x00" + b"\x00" * 4
    theme_xml = (
        '<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        '<a:themeElements><a:fontScheme name="Corp"><a:majorFont><a:latin typeface="Arial"/></a:majorFont>'
        '<a:minorFont><a:latin typeface="Calibri"/></a:minorFont></a:fontScheme></a:themeElements></a:theme>'
    )
    slide_xml = (
        '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<p:cSld><p:spTree>'
        '<p:sp><p:txBody><a:p><a:r><a:rPr><a:latin typeface="Comic Sans MS"/></a:rPr><a:t>Fig. 1 efficiency 94.2%</a:t></a:r></a:p></p:txBody></p:sp>'
        '<p:pic><p:blipFill><a:blip r:embed="rId1"/></p:blipFill><p:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="1000000" cy="1000000"/></a:xfrm></p:spPr></p:pic>'
        '</p:spTree></p:cSld></p:sld>'
    )
    rels_xml = '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="../media/image1.png"/></Relationships>'
    deck = tmp_path / "r3.pptx"
    with zipfile.ZipFile(deck, "w") as zf:
        zf.writestr("ppt/presentation.xml", '<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:sldSz cx="9144000" cy="6858000"/></p:presentation>')
        zf.writestr("ppt/theme/theme1.xml", theme_xml)
        zf.writestr("ppt/slides/slide1.xml", slide_xml)
        zf.writestr("ppt/slides/_rels/slide1.xml.rels", rels_xml)
        zf.writestr("ppt/media/image1.png", png_hdr)

    r = subprocess.run(
        [sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(res), "--pptx", str(deck), "--materials", str(mat)],
        capture_output=True, text=True,
    )
    assert r.returncode == 0, r.stdout
    rep = json.loads(r.stdout)
    assert "Comic Sans MS" in rep["metrics"]["off_theme_fonts"]
    assert rep["metrics"]["distorted_images"] == 1
    assert any("Table 2" in w for w in rep["warnings"])
