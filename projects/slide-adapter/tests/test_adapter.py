import json
from pathlib import Path
import sys
from zipfile import ZipFile

import pymupdf
import pytest
from pptx import Presentation

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "skill"), str(ROOT / "tools")]

import slide_adapter as adapter
from demo import fixture


def test_target_layout_has_expected_placeholder_ids(tmp_path):
    fixture(tmp_path)
    view = adapter.inspect(tmp_path / "target-template.pptx")
    assert view["layouts"]["0:0"]["name"] == "Numerical Methods Cover"
    assert view["layouts"]["0:3"]["placeholders"][2]["idx"] == 2


@pytest.mark.parametrize("mutation,message", [
    ("seconds", "timing"), ("evidence", "Source quote"), ("preserve", "Preservation rule"),
])
def test_rejects_unverifiable_plan(tmp_path, mutation, message):
    case, path = fixture(tmp_path)
    plan = json.loads(path.read_text(encoding="utf-8"))
    if mutation == "seconds":
        plan["slides"][2]["seconds"] += 1
    if mutation == "evidence":
        plan["slides"][2]["sources"][0]["quote"] = "missing result"
    if mutation == "preserve":
        plan["preserve"][0]["quote"] = "missing result"
    adapter.write_json(path, plan)
    with pytest.raises(ValueError, match=message):
        adapter.build(case, path, tmp_path / "result")
    assert not (tmp_path / "result/presentation.pptx").exists()


def test_openxml_template_and_chart_workbook(tmp_path, monkeypatch):
    case, path = fixture(tmp_path)
    output = tmp_path / "result"

    def capture_emit(presentation, dummy_pdf):
        deck = Presentation(presentation)
        assert len(deck.slides) == 4
        assert deck.slides[2].slide_layout.name == "Two Content"
        assert deck.slides[2].notes_slide.notes_text_frame.text.startswith("Read the absolute errors")
        with ZipFile(presentation) as package:
            assert any(name.startswith("ppt/embeddings/") for name in package.namelist())
        dummy_pdf.touch()
        return "test double"

    monkeypatch.setattr(adapter, "export_pdf", capture_emit)
    monkeypatch.setattr(adapter, "rendered_checks", lambda *_: [])
    report = adapter.build(case, path, output)
    assert report["case_id"] == "DEMO-TRAPEZOIDS"
    original = adapter.lineage(tmp_path / "target-template.pptx")
    new = adapter.lineage(output / "presentation.pptx")
    assert {name: new[name] for name in original} == original


def test_real_pdf_checker_detects_omitted_text(tmp_path):
    path = tmp_path / "preview.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((32, 32), "The source value was 0.032")
        doc.save(path)
    report = adapter.rendered_checks(path, [{"rendered_text": ["0.032"], "picture_count": 0}])
    assert report[0]["visible_text_items"] == 1
    with pytest.raises(ValueError, match="missing visible text"):
        adapter.rendered_checks(path, [{"rendered_text": ["0.023"], "picture_count": 0}])


def test_explicit_partial_deliverable_reports_renderer_failure(tmp_path, monkeypatch):
    case, path = fixture(tmp_path / "inputs")
    out = tmp_path / "output"

    def unavailable(*_):
        raise ValueError("Renderer unavailable")

    monkeypatch.setattr(adapter, "export_pdf", unavailable)
    result = adapter.build(case, path, out, allow_pptx_only=True)
    assert result["status"] == "partial"
    assert result["export_artifact"] is None
    assert result["exceptions"] == [{"stage": "rendering", "message": "Renderer unavailable"}]
    assert (out / "presentation.pptx").is_file()
    assert not (out / "presentation.pdf").exists()
