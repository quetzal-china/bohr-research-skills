"""Championship sprint tests for slide-adapter bbox/palette inspection and semantic warn-first template lineage."""
from __future__ import annotations

import json
import subprocess
import sys
import zipfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"


def test_inspect_extracts_placeholder_bboxes_and_theme_colors(tmp_path: Path) -> None:
    inp = tmp_path / "input"
    inp.mkdir()
    pres = '<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:sldSz cx="12192000" cy="6858000"/></p:presentation>'
    theme = (
        '<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="UniBlue">'
        '<a:themeElements><a:clrScheme name="Uni"><a:accent1><a:srgbClr val="1B4F72"/></a:accent1></a:clrScheme>'
        '<a:fontScheme name="Uni"><a:majorFont><a:latin typeface="Arial"/></a:majorFont></a:fontScheme>'
        '</a:themeElements></a:theme>'
    )
    layout = (
        '<p:sldLayout xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        '<p:cSld name="Title and Content"><p:spTree><p:sp>'
        '<p:nvSpPr><p:nvPr><p:ph type="body" idx="1"/></p:nvPr></p:nvSpPr>'
        '<p:spPr><a:xfrm><a:off x="914400" y="1828800"/><a:ext cx="9144000" cy="4572000"/></a:xfrm></p:spPr>'
        '</p:sp></p:spTree></p:cSld></p:sldLayout>'
    )
    tpl = inp / "tpl.pptx"
    with zipfile.ZipFile(tpl, "w") as zf:
        zf.writestr("ppt/presentation.xml", pres)
        zf.writestr("ppt/theme/theme1.xml", theme)
        zf.writestr("ppt/slideLayouts/slideLayout1.xml", layout)
        zf.writestr("ppt/slides/slide1.xml", '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"/>')

    out = tmp_path / "inv.json"
    r = subprocess.run([sys.executable, str(SCRIPTS / "inspect_inputs.py"), str(inp), "--out", str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    inv = json.loads(out.read_text(encoding="utf-8"))
    f0 = inv["files"][0]
    assert "1B4F72" in f0["theme_colors_hex"]
    ph0 = f0["layouts"][0]["placeholders"][0]
    assert ph0["bbox_in"]["left_in"] == 1.0
    assert ph0["bbox_in"]["width_in"] == 10.0


def test_xml_reserialization_has_zero_drift_and_real_drift_warns_exit_zero(tmp_path: Path) -> None:
    pres = '<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:sldSz cx="9144000" cy="6858000"/></p:presentation>'
    layout = '<p:sldLayout xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:cSld name="Content"/></p:sldLayout>'
    slide = '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>Clean</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>'

    tpl = tmp_path / "tpl.pptx"
    with zipfile.ZipFile(tpl, "w") as zf:
        zf.writestr("ppt/presentation.xml", pres)
        zf.writestr("ppt/theme/theme1.xml", '<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="Corp"/>')
        zf.writestr("ppt/slideLayouts/slideLayout1.xml", layout)
        zf.writestr("ppt/slides/slide1.xml", slide)

    # Re-serialized XML (extra whitespace/attribute order) must produce ZERO drift!
    reserialized = tmp_path / "reserialized.pptx"
    with zipfile.ZipFile(reserialized, "w") as zf:
        zf.writestr("ppt/presentation.xml", pres)
        zf.writestr("ppt/theme/theme1.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<a:theme name="Corp" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" />')
        zf.writestr("ppt/slideLayouts/slideLayout1.xml", layout + "\n")
        zf.writestr("ppt/slides/slide1.xml", slide)

    # Mutated theme must warn softly with exit 0 (Lesson #13)!
    mutated = tmp_path / "mutated.pptx"
    with zipfile.ZipFile(mutated, "w") as zf:
        zf.writestr("ppt/presentation.xml", pres)
        zf.writestr("ppt/theme/theme1.xml", '<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="OtherTheme"/>')
        zf.writestr("ppt/slideLayouts/slideLayout1.xml", layout)
        zf.writestr("ppt/slides/slide1.xml", slide)

    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "sa-champ", "output_contract": ["case_id", "status"]}), encoding="utf-8")
    res = tmp_path / "result.json"
    res.write_text(json.dumps({"case_id": "sa-champ", "status": "ok"}), encoding="utf-8")

    r_ok = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(res), "--pptx", str(reserialized), "--template", str(tpl)], capture_output=True, text=True)
    assert r_ok.returncode == 0, r_ok.stdout
    assert json.loads(r_ok.stdout)["metrics"]["template_lineage_drift"] == []

    r_warn = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(res), "--pptx", str(mutated), "--template", str(tpl)], capture_output=True, text=True)
    assert r_warn.returncode == 0, r_warn.stdout
    rep_w = json.loads(r_warn.stdout)
    assert rep_w["status"] == "pass"
    assert any("template_lineage_drift" in w for w in rep_w["warnings"])
