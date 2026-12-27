"""Comprehensive tests for multi-format extract-meta, anomaly detection, search CLI, reports, and idempotency."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import zipfile

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "skill" / "scripts" / "organize.py"
sys.path.insert(0, str(SCRIPT.parent))
import organize as org  # noqa: E402


def _make_docx(path: Path, title: str, creator: str, paragraphs: list[str]):
    core_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:dcterms="http://purl.org/dc/terms/">'
        f"<dc:title>{title}</dc:title>"
        f"<dc:creator>{creator}</dc:creator>"
        "<dcterms:created>2024-05-10T00:00:00Z</dcterms:created>"
        "<cp:keywords>Large Language Models; Retrieval Augmented Generation</cp:keywords>"
        "</cp:coreProperties>"
    )
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body}</w:body></w:document>"
    )
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("docProps/core.xml", core_xml)
        zf.writestr("word/document.xml", doc_xml)


def _make_pptx(path: Path, slide_lines: list[str]):
    runs = "".join(f"<a:t>{line}</a:t>" for line in slide_lines)
    slide_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        f"<p:cSld><p:spTree>{runs}</p:spTree></p:cSld></p:sld>"
    )
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("ppt/presentation.xml", "<p:presentation/>")
        zf.writestr("ppt/slides/slide1.xml", slide_xml)


def _make_blank_pdf(path: Path):
    # Minimal valid 1-page PDF with empty page content stream
    pdf = (
        b"%PDF-1.4\n"
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >> endobj\n"
        b"xref\n0 4\n0000000000 65535 f \n"
        b"0000000009 00000 n \n0000000058 00000 n \n0000000115 00000 n \n"
        b"trailer << /Size 4 /Root 1 0 R >>\nstartxref\n190\n%%EOF\n"
    )
    path.write_bytes(pdf)


def test_extract_meta_multiformat_and_catalog_crossref(tmp_path: Path):
    src = tmp_path / "src"
    src.mkdir()

    # 1. Markdown paper with own DOI + cited DOI after References (must NOT use cited DOI!)
    (src / "study_revised.md").write_text(
        "# Graph Neural Scaling Laws\n"
        "Authors: Alice Chen; Bob Li\n"
        "Year: 2024\n"
        "DOI: 10.5555/graph.2024.001\n"
        "Keywords: LLMs, Large Language Models, Graph Neural Networks\n"
        "Version: revised\n"
        "\nAbstract\nWe analyze scaling.\n"
        "\nReferences\n[1] Other work DOI: 10.9999/cited.wrong.999\n",
        encoding="utf-8",
    )

    # 2. Preprint text linked to companion BibTeX by arXiv
    (src / "preprint_v1.txt").write_text(
        "Attention Is All You Need\n"
        "arXiv:1706.03762v1 [cs.CL] 12 Jun 2017\n"
        "Abstract\nTransformers.\n",
        encoding="utf-8",
    )
    # Companion BibTeX with full authors + venue + project/tags
    (src / "refs.bib").write_text(
        "@article{vaswani2017,\n"
        "  title = {Attention Is All You Need},\n"
        "  author = {Ashish Vaswani and Noam Shazeer},\n"
        "  year = {2017},\n"
        "  eprint = {1706.03762v1},\n"
        "  keywords = {Transformers, Attention}\n"
        "}\n",
        encoding="utf-8",
    )

    # 3. Companion RIS + HTML matching RIS via DOI
    (src / "export.ris").write_text(
        "TY  - CONF\n"
        "TI  - Fast Retrieval Index\n"
        "AU  - Wang, Wei\n"
        "PY  - 2023\n"
        "JO  - Proceedings of SIGIR\n"
        "DO  - 10.1145/3539618.3591001\n"
        "KW  - Retrieval Augmented Generation\n"
        "ER  -\n",
        encoding="utf-8",
    )
    (src / "sigir_page.html").write_text(
        '<html><head>'
        '<meta name="citation_title" content="Fast Retrieval Index">'
        '<meta name="citation_doi" content="10.1145/3539618.3591001">'
        "</head><body><p>Conference paper page.</p></body></html>",
        encoding="utf-8",
    )

    # 4. Companion CSV catalog (Chinese headers) linked by relative path
    (src / "catalog.csv").write_text(
        "路径,项目,标题,作者,年份,类型,标签\n"
        "slides_deck.pptx,benchmarks,年度基准评测汇报,张伟,2025,slides,评测; 基准\n",
        encoding="utf-8",
    )
    _make_pptx(src / "slides_deck.pptx", ["年度基准评测汇报", "Benchmark Overview"])

    # 5. DOCX with core properties & body DOI
    _make_docx(
        src / "report.docx",
        title="Technical Report on Sparse Attention",
        creator="Lin, Mei",
        paragraphs=["Technical Report on Sparse Attention", "DOI: 10.1000/sparse.2024"],
    )

    # 6. Companion CSL-JSON catalog
    (src / "csl.json").write_text(
        json.dumps([{
            "title": "Dataset Card for Climate Sensors",
            "type": "dataset",
            "DOI": "10.5281/zenodo.1234567",
            "author": [{"given": "Dana", "family": "Park"}],
            "issued": {"date-parts": [[2022]]},
        }]),
        encoding="utf-8",
    )
    (src / "climate_readme.txt").write_text(
        "Dataset Card for Climate Sensors\nDOI: 10.5281/zenodo.1234567\n",
        encoding="utf-8",
    )

    meta, report = org.extract_metadata(src)

    # Verify Markdown extraction & no cited-DOI pollution & tag synonym normalization
    md = meta["study_revised.md"]
    assert md["doi"] == "10.5555/graph.2024.001"
    assert md["evidence"]["doi"] == "study_revised.md#line-4"
    assert md["version"] == "revised"
    assert md["tags"] == ["llm", "gnn"]
    assert md["first_author"] == "Chen"

    # Verify BibTeX cross-ref enriched authors on preprint_v1.txt
    pre = meta["preprint_v1.txt"]
    assert pre["arxiv"] == "1706.03762v1"
    assert pre["version"] == "v1"
    assert pre["kind"] == "preprint"
    assert pre["authors"] == ["Ashish Vaswani", "Noam Shazeer"]
    assert "refs.bib#bib:vaswani2017" in pre["evidence"]["authors"]

    # Verify HTML + RIS cross-ref
    html_rec = meta["sigir_page.html"]
    assert html_rec["doi"] == "10.1145/3539618.3591001"
    assert html_rec["year"] == 2023
    assert html_rec["venue"] == "Proceedings of SIGIR"
    assert "export.ris#ris:record-1" in html_rec["evidence"]["venue"]

    # Verify PPTX + Chinese CSV catalog cross-ref
    ppt = meta["slides_deck.pptx"]
    assert ppt["kind"] == "slides"
    assert ppt["project"] == "benchmarks"
    assert ppt["year"] == 2025
    assert "catalog.csv#row-2" in ppt["evidence"]["project"]

    # Verify DOCX XML extraction
    docx = meta["report.docx"]
    assert docx["title"] == "Technical Report on Sparse Attention"
    assert docx["doi"] == "10.1000/sparse.2024"
    assert docx["evidence"]["doi"] == "report.docx#p-2"
    assert docx["evidence"]["title"] == "report.docx#core.xml"
    assert set(docx["tags"]) == {"llm", "rag"}

    # Verify CSL-JSON cross-ref
    clim = meta["climate_readme.txt"]
    assert clim["kind"] == "dataset"
    assert clim["year"] == 2022
    assert "csl.json#/0" in clim["evidence"]["year"]

    # Ensure every extracted field passes organize.py enrich() with zero missing_evidence warnings
    out = tmp_path / "organized"
    meta_file = tmp_path / "draft_meta.json"
    org.write_json(meta_file, meta)
    organized = org.organize(src, out, meta_file, apply=True)
    for row in organized["files"]:
        assert not any(u.startswith("missing_evidence:") for u in row["uncertainty"]), row


def test_six_anomaly_types_detected_and_reported(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    src = tmp_path / "anomalies"
    src.mkdir()

    # 1. corrupted_file (bad PDF + broken docx + broken JSON)
    (src / "corrupt.pdf").write_bytes(b"not a pdf at all")
    (src / "corrupt.docx").write_bytes(b"not a zip archive")
    (src / "broken.json").write_text("{bad json", encoding="utf-8")

    # 2. encrypted_pdf
    (src / "locked.pdf").write_bytes(b"%PDF-1.4\n1 0 obj << /Encrypt 2 0 R >> endobj\n%%EOF\n")

    # 3. mojibake_encoding (raw GBK Chinese bytes + UTF-8 replacement char)
    (src / "gbk_note.txt").write_bytes("标题：中文科研笔记\n作者：李明\n".encode("gbk"))
    (src / "garbled_utf8.txt").write_text("标题：乱码测试 锟斤拷 \ufffd\n", encoding="utf-8")

    # 4. empty_file
    (src / "empty.txt").write_bytes(b"")

    # 5. scanned_no_text_layer (blank valid PDF; force probe result if neither fitz nor pdftotext installed)
    _make_blank_pdf(src / "scan_only.pdf")

    meta, report = org.extract_metadata(src)
    by_path = {f["source_path"]: f for f in report["files"]}

    assert "corrupted_file" in by_path["corrupt.pdf"]["anomalies"]
    assert "corrupted_file" in by_path["corrupt.docx"]["anomalies"]
    assert "corrupted_file" in by_path["broken.json"]["anomalies"]
    assert "encrypted_pdf" in by_path["locked.pdf"]["anomalies"]
    assert "mojibake_encoding" in by_path["gbk_note.txt"]["anomalies"]
    assert "mojibake_encoding" in by_path["garbled_utf8.txt"]["anomalies"]
    assert "empty_file" in by_path["empty.txt"]["anomalies"]
    # GBK file still decoded cleanly to extract Chinese metadata!
    assert meta["gbk_note.txt"]["title"] == "中文科研笔记"
    assert meta["gbk_note.txt"]["first_author"] == "李明"

    # Verify scanned_no_text_layer anomaly mapping
    assert "scanned_no_text_layer" in org.detect_file_anomalies(src / "scan_only.pdf", 200, "pdf_first_page_no_text")

    # 6. permission_denied handling in inventory()
    orig_stat = Path.stat

    def flaky_stat(self: Path, *args, **kwargs):
        if self.name == "empty.txt":
            raise PermissionError("simulated permission denied")
        return orig_stat(self, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", flaky_stat)
    inv = {row["source_path"]: row for row in org.inventory(src)}
    assert inv["empty.txt"]["status"] in {"permission_denied", "unreadable_file"}
    assert "permission_denied" in inv["empty.txt"]["anomalies"]


def test_search_cli_before_after_report_and_idempotency(tmp_path: Path):
    src = tmp_path / "lib_src"
    out = tmp_path / "lib_out"
    src.mkdir()

    v1 = (
        "Title: Modular Memory Networks\n"
        "Authors: Grace Hopper; Alan Turing\n"
        "Year: 2023\n"
        "DOI: 10.1234/mem.2023\n"
        "Keywords: memory, neural-network\n"
        "Version: v1\n"
        "Preprint draft.\n"
    )
    v2 = (
        "Title: Modular Memory Networks\n"
        "Authors: Grace Hopper; Alan Turing\n"
        "Year: 2023\n"
        "DOI: 10.1234/mem.2023\n"
        "Keywords: memory, neural-network\n"
        "Version: camera-ready\n"
        "Proceedings of ICML 2023.\n"
    )
    (src / "mem_v1.txt").write_text(v1, encoding="utf-8")
    (src / "mem_v1_copy.txt").write_text(v1, encoding="utf-8")
    (src / "mem_camera.txt").write_text(v2, encoding="utf-8")
    (src / "broken.pdf").write_bytes(b"corrupt")

    # Run apply with --auto-extract twice to verify idempotency
    r1 = org.organize(src, out, apply=True, auto_extract=True)
    assert r1["counts"] == {"copied": 4}
    assert r1["status"] == "complete"
    tree1 = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())

    r2 = org.organize(src, out, apply=True, auto_extract=True)
    assert r2["counts"] == {"already_present": 4}
    tree2 = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())
    assert tree1 == tree2

    # Verify before-after-report.md content
    report_md = (out / "before-after-report.md").read_text(encoding="utf-8")
    assert "## 3. Target Folder Tree (After)" in report_md
    assert "## 5. Exact Duplicate Clusters (SHA-256)" in report_md
    assert "## 6. Near-Duplicate & Version Clusters" in report_md
    assert "## 7. Anomalies, Uncertainties & Exception Handling" in report_md
    assert "corrupted_file" in report_md
    assert "doi:10.1234/mem.2023" in report_md

    # Verify search_index across facets
    idx = out / "library-index.json"
    exact_dups = org.search_index(idx, duplicate_group="exact")
    assert exact_dups["matched_count"] == 2
    assert {m["source_path"] for m in exact_dups["matches"]} == {"mem_v1.txt", "mem_v1_copy.txt"}

    near_dups = org.search_index(idx, duplicate_group="near")
    assert near_dups["matched_count"] == 3

    by_doi = org.search_index(idx, doi="https://doi.org/10.1234/MEM.2023", version="camera-ready")
    assert by_doi["matched_count"] == 1
    assert by_doi["matches"][0]["source_path"] == "mem_camera.txt"
    assert by_doi["matches"][0]["metadata"]["doi"]["source"] == "mem_camera.txt#line-4"

    by_tag_author = org.search_index(idx, tag="memory", author="Hopper", year="2023")
    assert by_tag_author["matched_count"] == 3

    by_anom = org.search_index(idx, anomaly="corrupted_file")
    assert by_anom["matched_count"] == 1
    assert by_anom["matches"][0]["source_path"] == "broken.pdf"

    by_query = org.search_index(idx, query="Modular Memory")
    assert by_query["matched_count"] == 3

    # Verify CLI subcommands end-to-end (extract-meta, search json & table, rollback)
    draft = tmp_path / "cli_meta.json"
    ext_proc = subprocess.run(
        [sys.executable, str(SCRIPT), "extract-meta", "--source", str(src), "--output", str(draft)],
        capture_output=True, text=True, encoding="utf-8", check=True,
    )
    ext_summary = json.loads(ext_proc.stdout)
    assert ext_summary["total_entries"] == 4
    assert ext_summary["anomaly_files"] >= 1
    assert draft.is_file()

    srch_proc = subprocess.run(
        [sys.executable, str(SCRIPT), "search", "--index", str(idx), "--anomaly", "any", "--format", "table"],
        capture_output=True, text=True, encoding="utf-8", check=True,
    )
    assert "broken.pdf" in srch_proc.stdout

    # Rollback after idempotent double-apply still cleanly removes all 4 managed copies
    rb = org.rollback(out)
    assert len(rb) == 4
    assert all(rec["status"] == "removed" for rec in rb)
    assert not any((out / "library").rglob("*.txt"))
    assert not any((out / "duplicates").rglob("*.txt"))
