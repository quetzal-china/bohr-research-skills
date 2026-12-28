"""Round-4 adversarial hardening tests for deck-revisions (PPTX overlap, hierarchy, comments, closure)."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import zipfile

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import audit_output as aud  # noqa: E402


def _make_adversarial_pptx(path: Path):
    pres = '<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:sldSz cx="9144000" cy="6858000"/></p:presentation>'
    # Two overlapping shapes + tiny 10pt body + 14pt title <= 16pt body hierarchy inversion
    slide1 = (
        '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><p:cSld><p:spTree>'
        '<p:sp><p:nvSpPr><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr>'
        '<p:spPr><a:xfrm><a:off x="500000" y="500000"/><a:ext cx="4000000" cy="1000000"/></a:xfrm></p:spPr>'
        '<p:txBody><a:p><a:r><a:rPr sz="1400"/><a:t>Small Title</a:t></a:r></a:p></p:txBody></p:sp>'
        '<p:sp><p:nvSpPr><p:nvPr/></p:nvSpPr>'
        '<p:spPr><a:xfrm><a:off x="600000" y="600000"/><a:ext cx="4000000" cy="1000000"/></a:xfrm></p:spPr>'
        '<p:txBody><a:p><a:r><a:rPr sz="1600"/><a:t>Overlapping Big Body</a:t></a:r>'
        '<a:r><a:rPr sz="1000"/><a:t> tiny footnote</a:t></a:r></a:p></p:txBody></p:sp>'
        '</p:spTree></p:cSld></p:sld>'
    )
    comments = (
        '<p:cmLst xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
        '<p:cm authorId="0"><p:text>Please fix overlap</p:text></p:cm></p:cmLst>'
    )
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("ppt/presentation.xml", pres)
        zf.writestr("ppt/slides/slide1.xml", slide1)
        zf.writestr("ppt/comments/comment1.xml", comments)


def test_r4_overlap_hierarchy_tiny_font_comments_and_unmapped_revisions(tmp_path: Path):
    pptx = tmp_path / "deck.pptx"
    _make_adversarial_pptx(pptx)
    case_p = tmp_path / "case.json"
    case_p.write_text(json.dumps({"case_id": "dr-01", "output_contract": ["case_id", "revisions"]}), encoding="utf-8")
    out_p = tmp_path / "result.json"
    out_p.write_text(json.dumps({
        "case_id": "dr-01",
        "revisions": [{"comment": "Fix slide title"}],
    }), encoding="utf-8")

    rep = aud.audit(case_p, out_p, pptx_path=pptx)
    assert rep["status"] == "pass"  # strictly warn-first!
    assert rep["metrics"]["overlapping_shape_pairs"] == 1
    assert rep["metrics"]["tiny_font_runs"] >= 1
    assert rep["metrics"]["hierarchy_inversion_slides"] == 1
    assert rep["metrics"]["unresolved_pptx_comments"] == 1
    joined = "\n".join(rep["warnings"])
    assert "unmapped_reviewer_items" in joined
    assert "pptx_native_comments_present" in joined
