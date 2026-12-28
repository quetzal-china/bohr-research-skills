import json
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def _tiny_pptx(path: Path, text: str = "Valid finding", off_x: int = 100000, hidden: bool = False) -> None:
    pres_xml = (
        '<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<p:sldSz cx="9144000" cy="6858000"/>'
        '<p:sldIdLst><p:sldId id="257" r:id="rId2"/><p:sldId id="256" r:id="rId1"/></p:sldIdLst>'
        '</p:presentation>'
    )
    rels_xml = (
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide2.xml"/>'
        '</Relationships>'
    )
    show_attr = ' show="0"' if hidden else ""
    slide_xml = (
        f'<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        f'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"{show_attr}>'
        '<p:cSld><p:spTree><p:sp><p:spPr><a:xfrm>'
        f'<a:off x="{off_x}" y="100000"/><a:ext cx="2000000" cy="1000000"/>'
        '</a:xfrm></p:spPr><p:txBody><a:p><a:r><a:t>'
        f'{text}'
        '</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>'
    )
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("ppt/presentation.xml", pres_xml)
        zf.writestr("ppt/_rels/presentation.xml.rels", rels_xml)
        zf.writestr("ppt/slides/slide1.xml", slide_xml)
        zf.writestr("ppt/slides/slide2.xml", slide_xml)


def test_inspect_inputs_detects_order_mismatch_and_hidden_slide(tmp_path):
    inp = tmp_path / "input"
    inp.mkdir()
    _tiny_pptx(inp / "deck.pptx", hidden=True)
    (inp / "case.json").write_text(json.dumps({"case_id": "dk-1", "output_contract": ["status"]}), encoding="utf-8")
    out = tmp_path / "inv.json"
    proc = subprocess.run([sys.executable, str(SCRIPTS / "inspect_inputs.py"), str(inp), "--out", str(out)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    inv = json.loads(out.read_text(encoding="utf-8"))
    assert any("sldIdLst" in w for w in inv["warnings"])
    assert any("hidden" in w for w in inv["warnings"])


def test_audit_output_catches_overflow_placeholder_and_bad_pdf(tmp_path):
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "dk-1", "output_contract": {"status": {"type": "string"}}}), encoding="utf-8")
    res = tmp_path / "result.json"
    res.write_text(json.dumps({"case_id": "dk-1", "status": "ok"}), encoding="utf-8")
    good_pptx = tmp_path / "good.pptx"
    _tiny_pptx(good_pptx)
    ok = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(res), "--pptx", str(good_pptx)], capture_output=True, text=True)
    assert ok.returncode == 0, ok.stdout

    bad_pptx = tmp_path / "bad.pptx"
    _tiny_pptx(bad_pptx, text="TODO replace me", off_x=9000000)
    bad_pdf = tmp_path / "bad.pdf"
    bad_pdf.write_text("not a pdf", encoding="utf-8")
    r = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(res), "--pptx", str(bad_pptx), "--pdf", str(bad_pdf)], capture_output=True, text=True)
    assert r.returncode == 1
    rep = json.loads(r.stdout)
    assert any("placeholder" in e for e in rep["errors"])
    assert any("PDF" in e for e in rep["errors"])
    assert rep["metrics"]["off_canvas_shapes"] >= 1


def test_r3_text_overflow_chart_consistency_and_duplicate_notes(tmp_path):
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "dk-r3", "output_contract": {"status": {"type": "string"}}}), encoding="utf-8")
    res = tmp_path / "result.json"
    res.write_text(json.dumps({"case_id": "dk-r3", "status": "ok", "changes": [{"slide": 1}]}), encoding="utf-8")
    mat = tmp_path / "materials"
    mat.mkdir()
    (mat / "data.csv").write_text("metric,val\nacc,91.5\n", encoding="utf-8")

    # Build PPTX with tiny box (triggers EMU overflow), chart with drifted number 88.2, and copied notes
    long_text = "Detailed experimental observation that clearly overflows a tiny box. " * 12
    slide_xml = (
        '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        '<p:cSld><p:spTree><p:sp><p:spPr><a:xfrm>'
        '<a:off x="100000" y="100000"/><a:ext cx="1200000" cy="300000"/>'
        '</a:xfrm></p:spPr><p:txBody><a:p><a:r><a:rPr sz="2400"/><a:t>'
        f'{long_text}'
        '</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>'
    )
    chart_xml = '<c:chartSpace xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart"><c:v>88.2</c:v></c:chartSpace>'
    notes_xml = f'<p:notes xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:t>{long_text}</a:t></p:notes>'
    deck = tmp_path / "r3.pptx"
    with zipfile.ZipFile(deck, "w") as zf:
        zf.writestr("ppt/presentation.xml", '<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:sldSz cx="9144000" cy="6858000"/></p:presentation>')
        zf.writestr("ppt/slides/slide1.xml", slide_xml)
        zf.writestr("ppt/charts/chart1.xml", chart_xml)
        zf.writestr("ppt/notesSlides/notesSlide1.xml", notes_xml)

    r = subprocess.run(
        [sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(res), "--pptx", str(deck), "--materials", str(mat)],
        capture_output=True, text=True,
    )
    assert r.returncode == 0, r.stdout
    rep = json.loads(r.stdout)
    assert rep["metrics"]["text_overflow_boxes"] >= 1
    assert rep["metrics"]["duplicate_notes_slides"] >= 1
    assert rep["metrics"]["unmatched_table_chart_numbers"] >= 1
    assert any("unmatched_table_or_chart_numbers" in w for w in rep["warnings"])
