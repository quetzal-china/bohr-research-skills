"""Round-4 adversarial hardening tests for paper-slides (section coverage, overlap, tiny font)."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import zipfile

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import audit_output as aud  # noqa: E402


def _make_overlap_pptx(path: Path):
    pres = '<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:sldSz cx="9144000" cy="6858000"/></p:presentation>'
    slide1 = (
        '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><p:cSld><p:spTree>'
        '<p:sp><p:spPr><a:xfrm><a:off x="500000" y="500000"/><a:ext cx="3000000" cy="1200000"/></a:xfrm></p:spPr>'
        '<p:txBody><a:p><a:r><a:rPr sz="2400"/><a:t>Problem and Method Overview</a:t></a:r></a:p></p:txBody></p:sp>'
        '<p:sp><p:spPr><a:xfrm><a:off x="700000" y="600000"/><a:ext cx="3000000" cy="1200000"/></a:xfrm></p:spPr>'
        '<p:txBody><a:p><a:r><a:rPr sz="1000"/><a:t>Results show 88.5% accuracy</a:t></a:r></a:p></p:txBody></p:sp>'
        '</p:spTree></p:cSld></p:sld>'
    )
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("ppt/presentation.xml", pres)
        zf.writestr("ppt/slides/slide1.xml", slide1)


def test_r4_section_coverage_overlap_and_tiny_font_are_warn_first(tmp_path: Path):
    pptx = tmp_path / "talk.pptx"
    _make_overlap_pptx(pptx)
    case_p = tmp_path / "case.json"
    case_p.write_text(json.dumps({"case_id": "ps-01", "output_contract": ["case_id", "slides"]}), encoding="utf-8")
    out_p = tmp_path / "result.json"
    out_p.write_text(json.dumps({"case_id": "ps-01", "slides": [{"id": 1, "seconds": 60}]}), encoding="utf-8")

    rep = aud.audit(case_p, out_p, pptx_path=pptx, budget_seconds=60)
    assert rep["status"] == "pass"  # warn-first!
    assert rep["metrics"]["overlapping_shape_pairs"] == 1
    assert rep["metrics"]["tiny_font_runs"] == 1
    assert rep["metrics"]["section_coverage"]["problem"] is True
    assert rep["metrics"]["section_coverage"]["limitations"] is False
    assert any("missing_recommended_talk_sections" in w for w in rep["warnings"])
