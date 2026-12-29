"""Championship sprint tests for paper-slides warn-first budget, matrix-safe regex, and per-slide tiny-font fix."""
from __future__ import annotations

import json
import subprocess
import sys
import zipfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"


def test_budget_mismatch_is_warn_first_and_matrix_notation_safe(tmp_path: Path) -> None:
    pres = '<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:sldSz cx="9144000" cy="6858000"/></p:presentation>'
    s1 = (
        '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><p:cSld><p:spTree>'
        '<p:sp><p:spPr><a:xfrm><a:off x="100000" y="100000"/><a:ext cx="3000000" cy="1000000"/></a:xfrm></p:spPr>'
        '<p:txBody><a:p><a:r><a:rPr sz="1000"/><a:t>Matrix [[1, 0], [0, 1]] problem method</a:t></a:r></a:p></p:txBody></p:sp>'
        '</p:spTree></p:cSld></p:sld>'
    )
    s2 = (
        '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><p:cSld><p:spTree>'
        '<p:sp><p:spPr><a:xfrm><a:off x="100000" y="100000"/><a:ext cx="3000000" cy="1000000"/></a:xfrm></p:spPr>'
        '<p:txBody><a:p><a:r><a:rPr sz="1800"/><a:t>Results limitations takeaways</a:t></a:r></a:p></p:txBody></p:sp>'
        '</p:spTree></p:cSld></p:sld>'
    )
    deck = tmp_path / "deck.pptx"
    with zipfile.ZipFile(deck, "w") as zf:
        zf.writestr("ppt/presentation.xml", pres)
        zf.writestr("ppt/slides/slide1.xml", s1)
        zf.writestr("ppt/slides/slide2.xml", s2)
        zf.writestr("ppt/notesSlides/notesSlide1.xml", "<p:notes/>")
        zf.writestr("ppt/notesSlides/notesSlide2.xml", "<p:notes/>")

    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "ps-champ", "output_contract": ["case_id", "pages"]}), encoding="utf-8")
    res = tmp_path / "res.json"
    res.write_text(json.dumps({"case_id": "ps-champ", "pages": [{"seconds": 60}, {"seconds": 60}]}), encoding="utf-8")

    r = subprocess.run(
        [sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(res), "--pptx", str(deck), "--budget-seconds", "180"],
        capture_output=True, text=True,
    )
    assert r.returncode == 0, r.stdout
    rep = json.loads(r.stdout)
    assert rep["status"] == "pass"
    assert any("time_budget_mismatch" in w for w in rep["warnings"])
    tiny_warns = [w for w in rep["warnings"] if "tiny font" in w]
    assert len(tiny_warns) == 1 and "slide1.xml" in tiny_warns[0]
