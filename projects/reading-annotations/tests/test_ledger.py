import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skill/scripts"))
from ledger import build, digest, find, pdf


def case(tmp_path, text="An explicit bound.\fAn explicit bound."):
    src = tmp_path / "in"
    src.mkdir()
    path = src / "source.txt"
    path.write_text(text, encoding="utf-8")
    entry = {"path": path.name, "quote": "explicit bound", "sha256": digest(path),
             "note": "限定条件", "tags": ["复核"]}
    return src, path, entry


def index(src, *entries):
    marks = src.parent / "export.json"
    marks.write_text(json.dumps(entries), encoding="utf-8")
    return build(src, src.parent / "out", marks)


def test_page_ambiguity_and_alias(tmp_path):
    src, path, entry = case(tmp_path)
    (src / "alias.txt").write_bytes(path.read_bytes())
    result = index(src, entry, dict(entry, page=2), dict(entry, page=3))
    assert [a["anchor"] for a in result["annotations"]] == ["ambiguous", "anchored", "not_found"]
    assert len(list(find(result, ["限定", "复核", "alias.txt"]))) == 1
    assert len(list(find(result, ["限定"], True))) == 3
    assert result["annotations"][1]["matches"][0]["page"] == 2


def test_no_silent_relink_even_if_text_unchanged(tmp_path):
    src, path, entry = case(tmp_path, "An explicit bound.")
    path.write_text("An explicit bound. New caveat.", encoding="utf-8")
    result = index(src, entry, dict(entry, sha256=None))
    assert [a["anchor"] for a in result["annotations"]] == ["version_changed", "unbound_version"]
    assert not list(find(result, ["bound"]))
    assert result["annotations"][0]["matches"][0]["context"].endswith("caveat.")


def test_missing_invalid_and_overlapping(tmp_path):
    src, path, entry = case(tmp_path, "aaa")
    result = index(src, None, dict(entry, path="outside.txt"), dict(entry, quote="aa"), dict(entry, page=True))
    assert [a["anchor"] for a in result["annotations"]] == [
        "invalid_entry", "missing_or_unsupported_source", "ambiguous", "invalid_entry"]


def test_sources_and_existing_output_preserved(tmp_path):
    src, path, entry = case(tmp_path)
    with pytest.raises(ValueError):
        build(src, src / "output")
    index(src, entry)
    with pytest.raises(FileExistsError):
        build(src, tmp_path / "out")
    assert digest(path) == entry["sha256"]


def test_broken_file_keeps_other_notes(tmp_path):
    src, path, entry = case(tmp_path)
    (src / "bad.pdf").write_bytes(b"%PDF-broken")
    result = index(src, dict(entry, page=1))
    assert result["status"] == "partial"
    assert "bad.pdf" in result["review"]
    assert len(list(find(result, ["复核"]))) == 1


@pytest.mark.skipif(pdf is None, reason="Optional PyMuPDF")
def test_two_columns_and_unanchored_margin(tmp_path):
    src = tmp_path / "in"
    src.mkdir()
    with pdf.open() as doc:
        page = doc.new_page()
        page.insert_text((40, 80), "First column")
        page.insert_text((310, 80), "Do not include")
        page.insert_text((40, 100), "Only here")
        page.add_underline_annot(page.search_for("First column", quads=True) + page.search_for("Only here", quads=True))
        page.add_text_annot((60, 130), "Check method")
        doc.save(src / "marked.pdf")
    report = build(src, tmp_path / "out")
    anchored, margin = report["annotations"]
    assert anchored["quote"] == "First column Only here"
    assert len(anchored["vertices"]) == 8
    assert margin["note"] == "Check method" and margin["anchor"] == "visual_check"
    assert not list(find(report, ["Check method"]))


@pytest.mark.skipif(pdf is None, reason="Optional PyMuPDF")
def test_scan_and_locked_document(tmp_path):
    src = tmp_path / "in"
    src.mkdir()
    with pdf.open() as doc:
        doc.new_page()
        doc.save(src / "scan.pdf")
        doc.save(src / "locked.pdf", encryption=pdf.PDF_ENCRYPT_AES_256,
                 owner_pw="demo-owner", user_pw="demo-user")
    report = build(src, tmp_path / "out")
    assert [r["status"] for r in report["files"]] == ["encrypted", "check_image_pages"]


def test_inventory_changes_and_filtering(tmp_path):
    from ledger import changes
    src, path, entry = case(tmp_path, "An explicit bound. Other work.")
    report = index(src, entry)
    assert list(changes(report, src)) == []
    assert not list(find(report, ["Other work"]))
    path.write_text("revised")
    assert dict(changes(report, src)) == {"source.txt": "changed"}
    path.rename(src / "replacement.txt")
    assert dict(changes(report, src)) == {"source.txt": "missing", "replacement.txt": "added"}


def test_search_ignores_missing_fields_and_separates_pages(tmp_path):
    src, path, entry = case(tmp_path, "41.8\f41.0")
    result = index(src, dict(entry, page=1, quote="41.0"), dict(entry, page=2, quote="41.0"))
    assert not list(find(result, ["null"]))
    assert not list(find(result, ["41.0"], page=1))
    assert len(list(find(result, ["41.0"], page=2))) == 1
    assert result["annotations"][0]["anchor"] == "not_found"
    md = (tmp_path / "out/notes.md").read_text(encoding="utf-8")
    assert "原记录 p1" in md and "仅供核查" in md and "pNone" not in md


@pytest.mark.skipif(pdf is None, reason="Optional PyMuPDF")
def test_pdf_alias_and_mixed_column_export(tmp_path):
    src = tmp_path / "in"
    src.mkdir()
    path = src / "real.pdf"
    with pdf.open() as doc:
        page = doc.new_page()
        page.insert_text((50, 70), "Left")
        page.insert_text((360, 70), "Right")
        page.add_highlight_annot(page.search_for("Left", quads=True))
        doc.save(path)
    (src / "a.txt").write_bytes(path.read_bytes())
    report = index(src, {"path": path.name, "sha256": digest(path), "page": 1,
                         "quote": "Left Right"})
    native, export = report["annotations"]
    assert native["path"] == "real.pdf" and native["quote"] == "Left"
    assert export["anchor"] == "check_pdf_reading_order"
    assert not list(find(report, ["Left Right"]))


@pytest.mark.skipif(pdf is None, reason="Optional PyMuPDF")
def test_same_column_line_wrap_with_visual_positions(tmp_path):
    src = tmp_path / "in"
    src.mkdir()
    path = src / "column.pdf"
    with pdf.open() as doc:
        page = doc.new_page()
        page.insert_text((45, 70), "First line of the left column\ncontinues on this line.")
        page.insert_text((315, 70), "Right column about other work.")
        doc.save(path)
    records = [dict(path=path.name, sha256=digest(path), page=1, quote=q)
               for q in ["left column continues", "this line. Right column"]]
    first, second = index(src, *records)["annotations"]
    assert first["anchor"] == "anchored"
    boxes = first["matches"][0]["line_boxes"]
    assert len(boxes) == 2 and all(box[2] < 300 for box in boxes)
    assert second["anchor"] == "check_pdf_reading_order"


@pytest.mark.skipif(pdf is None, reason="Optional PyMuPDF")
@pytest.mark.parametrize("cover", [True, False])
def test_opaque_cover_vs_background(tmp_path, cover):
    src = tmp_path / "in"
    src.mkdir()
    path = src / "reading.pdf"
    quote = "A clearly marked finding"
    with pdf.open() as doc:
        page = doc.new_page()
        page.insert_text((60, 90), quote)
        quad, = page.search_for(quote, quads=True)
        page.add_highlight_annot(quad)
        page.draw_rect(quad.rect, color=None, fill=(1, 1, 1), overlay=cover)
        doc.save(path)
    report = index(src, dict(path=path.name, sha256=digest(path), page=1, quote=quote))
    assert len(report["annotations"]) == 2
    assert {r["anchor"] for r in report["annotations"]} == {"check_visibility" if cover else "anchored"}
    assert len(list(find(report, ["marked"]))) == (0 if cover else 2)


@pytest.mark.skipif(pdf is None, reason="Optional PyMuPDF")
def test_copy_restriction_applies_to_alias_and_export(tmp_path):
    src = tmp_path / "in"
    src.mkdir()
    path = src / "restricted.pdf"
    with pdf.open() as doc:
        page = doc.new_page()
        page.insert_text((50, 90), "Index only the permitted source")
        page.add_highlight_annot(page.search_for("permitted", quads=True))
        doc.save(path, encryption=pdf.PDF_ENCRYPT_AES_256, owner_pw="test-owner", permissions=pdf.PDF_PERM_PRINT)
    (src / "a.txt").write_bytes(path.read_bytes())
    report = index(src, dict(path="a.txt", sha256=digest(path), page=1, quote="permitted"))
    assert {f["status"] for f in report["files"]} == {"copy_restricted", "byte_alias"}
    assert len(report["annotations"]) == 1
    assert not list(find(report, ["permitted"]))
