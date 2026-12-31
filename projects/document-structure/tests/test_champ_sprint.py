"""Championship sprint tests for document-structure chrome leakage, equation coverage, front/back matter & CID garble checks."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"


def test_chrome_leakage_equations_and_garbled_encoding_warn_first(tmp_path: Path) -> None:
    inp = tmp_path / "input"
    inp.mkdir()
    has_pdf = False
    try:
        import pymupdf as fitz  # type: ignore

        doc = fitz.open()
        for pno in range(3):
            pg = doc.new_page(width=595, height=842)
            pg.insert_text((50, 30), "Journal of Scientific Parsing Vol. 12")
            if pno == 0:
                pg.insert_text((50, 120), "Abstract\nWe evaluate layout order with equation (1)\n(1)")
            elif pno == 1:
                pg.insert_text((50, 120), "Body text with (cid:42) glyph and equation (2)\n(2)")
            else:
                pg.insert_text((50, 120), "References\n[1] Doe et al., 2024.")
        doc.save(str(inp / "multi.pdf"))
        doc.close()
        has_pdf = True
    except Exception:
        has_pdf = False

    out_inv = tmp_path / "inv.json"
    r1 = subprocess.run([sys.executable, str(SCRIPTS / "inspect_inputs.py"), str(inp), "--out", str(out_inv)], capture_output=True, text=True)
    assert r1.returncode == 0, r1.stderr
    if has_pdf:
        inv = json.loads(out_inv.read_text(encoding="utf-8"))
        f0 = inv["files"][0]
        assert f0["abstract_page"] == 1
        assert f0["references_start_page"] == 3
        assert f0["cid_garble_count"] >= 1
        assert "1" in f0["equation_numbers_detected"]

    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "ds-champ", "output_contract": ["case_id", "blocks"]}), encoding="utf-8")
    res = tmp_path / "result.json"
    res.write_text(
        json.dumps({
            "case_id": "ds-champ",
            "blocks": [
                {"page": 1, "type": "body", "text": "Journal of Scientific Parsing Vol. 12 leaked here with (cid:42)."},
            ],
        }),
        encoding="utf-8",
    )
    r2 = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(res), "--materials", str(inp)], capture_output=True, text=True)
    assert r2.returncode == 0, r2.stdout
    rep = json.loads(r2.stdout)
    assert rep["status"] == "pass"
    assert any("unflagged_garbled_encoding" in w for w in rep["warnings"])
    if has_pdf:
        assert any("running_chrome_leakage_in_body" in w for w in rep["warnings"])
        assert any("missing_equation_numbers" in w for w in rep["warnings"])
        assert any("missing_front_matter" in w for w in rep["warnings"])
        assert any("missing_back_matter" in w for w in rep["warnings"])


def test_one_shot_extract_dir_repeating_chrome_and_normalized_audit(tmp_path: Path) -> None:
    import pytest

    pymupdf = pytest.importorskip("pymupdf")
    inp = tmp_path / "input"
    inp.mkdir()
    doc = pymupdf.open()
    for pno in range(3):
        pg = doc.new_page(width=595, height=842)
        pg.insert_text((50, 30), "Nature Computational Methods Vol. 9")
        if pno == 0:
            pg.insert_text((50, 120), "Abstract")
            pg.insert_text((50, 145), "See Fig. 1 and Table 1 for details.")
        elif pno == 1:
            pg.insert_text((50, 120), "Table 1 (continued)")
            pg.insert_text((50, 150), "Body continuation on page 2.")
        else:
            pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 80, 100), False)
            pix.clear_with(245)
            pg.insert_image(pymupdf.Rect(20, 80, 560, 760), pixmap=pix)
    doc.save(str(inp / "canary.pdf"))
    doc.close()

    parsed_dir = tmp_path / "parsed"
    inv_path = tmp_path / "inv.json"
    r1 = subprocess.run(
        [sys.executable, "-B", str(SCRIPTS / "inspect_inputs.py"), str(inp), "--out", str(inv_path), "--extract-dir", str(parsed_dir)],
        capture_output=True,
        text=True,
    )
    assert r1.returncode == 0, r1.stderr
    inv = json.loads(inv_path.read_text(encoding="utf-8"))
    ext = inv["files"][0]["extracted"]
    assert Path(ext["structure_json"]).exists()
    assert Path(ext["summary_json"]).exists()
    assert Path(ext["reading_txt"]).exists()
    assert any("Nature Computational Methods" in h for h in ext["repeating_chrome"])
    summary = json.loads(Path(ext["summary_json"]).read_text(encoding="utf-8"))
    assert summary["self_check"]["reading_order_blocks_preserved"] is True
    assert 3 in summary["self_check"]["scanned_pages"]

    # Verify audit_output normalized Fig. 1 -> Figure 1 and warns on unlinked continued table + unflagged scanned page
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "ds-canary", "output_contract": ["case_id", "pages"]}), encoding="utf-8")
    res = tmp_path / "result.json"
    res.write_text(
        json.dumps({
            "case_id": "ds-canary",
            "page_count": 3,
            "abstract": "Summary",
            "pages": [
                {"page": 1, "blocks": [{"role": "body", "text": "Figure 1 and Table 1 and Nature Computational Methods Vol. 9"}]},
                {"page": 2, "blocks": [{"role": "body", "text": "Page 2 content"}]},
                {"page": 3, "blocks": []},
            ],
        }),
        encoding="utf-8",
    )
    r2 = subprocess.run(
        [sys.executable, "-B", str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(res), "--materials", str(inp)],
        capture_output=True,
        text=True,
    )
    assert r2.returncode == 0, r2.stdout
    rep = json.loads(r2.stdout)
    assert rep["status"] == "pass"
    # Fig. 1 matched via Figure 1 normalization => 0 missing captions!
    assert rep["metrics"]["missing_captions"] == 0
    assert any("running_chrome_leakage_in_body" in w for w in rep["warnings"])
    assert any("unlinked_continued_table" in w for w in rep["warnings"])
    assert any("unflagged_scanned_pages" in w for w in rep["warnings"])

    # Verify layout.py --overwrite + --summary + --time-budget
    layout_py = SCRIPTS.parent / "layout.py"
    out_blk = tmp_path / "b.json"
    out_sum = tmp_path / "s.json"
    out_blk.write_text("stale", encoding="utf-8")
    r3 = subprocess.run(
        [sys.executable, "-B", str(layout_py), "--engine", "pymupdf", "--overwrite", "--time-budget", "0.0", "--summary", str(out_sum), str(inp / "canary.pdf"), str(out_blk)],
        capture_output=True,
        text=True,
    )
    assert r3.returncode == 0, r3.stderr
    assert out_sum.exists()
    blk_data = json.loads(out_blk.read_text(encoding="utf-8"))
    assert any("table_extract_budget_exceeded" in p["review"] for p in blk_data["pages"])
