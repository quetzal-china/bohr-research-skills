import json
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def _make_deck(path: Path, text: str = "Key claim", with_notes: bool = True) -> None:
    pres = '<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:sldSz cx="9144000" cy="6858000"/></p:presentation>'
    slide = (
        '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        f'<p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>{text}</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>'
    )
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("ppt/presentation.xml", pres)
        zf.writestr("ppt/slides/slide1.xml", slide)
        if with_notes:
            zf.writestr("ppt/notesSlides/notesSlide1.xml", "<p:notes/>")


def test_inspect_inputs_warns_refs_without_images(tmp_path):
    inp = tmp_path / "input"
    inp.mkdir()
    (inp / "paper.md").write_text("See Fig. 1 and Table 2 for core metrics.", encoding="utf-8")
    _make_deck(inp / "tpl.pptx")
    out = tmp_path / "inv.json"
    proc = subprocess.run([sys.executable, str(SCRIPTS / "inspect_inputs.py"), str(inp), "--out", str(out)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    inv = json.loads(out.read_text(encoding="utf-8"))
    assert any("refs_without_standalone_images" in w for w in inv["warnings"])


def test_audit_output_catches_budget_placeholder_and_missing_notes(tmp_path):
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "ps-1", "output_contract": {"status": {"type": "string"}, "pages": {"type": "array"}}}), encoding="utf-8")
    good_res = tmp_path / "good.json"
    good_res.write_text(json.dumps({"case_id": "ps-1", "status": "ok", "pages": [{"seconds": 120}, {"seconds": 180}]}), encoding="utf-8")
    good_pptx = tmp_path / "good.pptx"
    _make_deck(good_pptx, with_notes=True)
    ok = subprocess.run(
        [sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(good_res), "--pptx", str(good_pptx), "--budget-seconds", "300"],
        capture_output=True,
        text=True,
    )
    assert ok.returncode == 0, ok.stdout

    bad_res = tmp_path / "bad.json"
    bad_res.write_text(json.dumps({"case_id": "ps-1", "status": "ok", "pages": [{"seconds": 100}]}), encoding="utf-8")
    bad_pptx = tmp_path / "bad.pptx"
    _make_deck(bad_pptx, text="[[missing]]", with_notes=False)
    r = subprocess.run(
        [sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(bad_res), "--pptx", str(bad_pptx), "--budget-seconds", "300"],
        capture_output=True,
        text=True,
    )
    assert r.returncode == 1
    rep = json.loads(r.stdout)
    assert any("placeholder" in e for e in rep["errors"])
    assert any("time_budget_mismatch" in w for w in rep["warnings"])
    assert any("missing_speaker_notes" in w for w in rep["warnings"])


def test_r3_paper_coverage_ungrounded_numbers_and_pacing(tmp_path):
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "ps-r3", "output_contract": {"status": {"type": "string"}, "pages": {"type": "array"}}}), encoding="utf-8")
    res = tmp_path / "res.json"
    fast_notes = "word " * 120
    res.write_text(json.dumps({"case_id": "ps-r3", "status": "ok", "pages": [{"seconds": 20, "notes": fast_notes}]}), encoding="utf-8")
    mat = tmp_path / "materials"
    mat.mkdir()
    (mat / "paper.md").write_text("Fig. 1 and Table 2 report accuracy of 88.5%.", encoding="utf-8")
    deck = tmp_path / "deck.pptx"
    _make_deck(deck, text="Fig. 1 achieved 99.9% accuracy", with_notes=True)

    r = subprocess.run(
        [sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(res), "--pptx", str(deck), "--budget-seconds", "20", "--materials", str(mat)],
        capture_output=True, text=True,
    )
    assert r.returncode == 0, r.stdout
    rep = json.loads(r.stdout)
    assert rep["metrics"]["source_fig_table_refs"] == 2
    assert rep["metrics"]["covered_fig_table_refs"] == 1
    assert any("Table 2" in w for w in rep["warnings"])
    assert any("ungrounded_slide_numbers" in w for w in rep["warnings"])
    assert any("speaking pace" in w for w in rep["warnings"])
