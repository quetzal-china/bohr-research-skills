"""Round-3 verification tests for document-structure two-column/continued-table/caption & section-order checks."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"


def test_r3_two_column_continued_table_and_section_order_soft_audit(tmp_path: Path) -> None:
    inp = tmp_path / "input"
    inp.mkdir()

    # Create a real 2-page two-column PDF using PyMuPDF if available
    try:
        import pymupdf as fitz  # type: ignore
        doc = fitz.open()
        for pg_i in range(2):
            page = doc.new_page(width=595, height=842)
            # Left column blocks
            page.insert_text((50, 140), "Left col para 1 with Fig. 1 reference.")
            page.insert_text((50, 260), "Left col para 2 equation (1)")
            # Right column blocks
            page.insert_text((320, 140), "Right col para 1 Table 1" + (" (continued)" if pg_i == 1 else ""))
            page.insert_text((320, 260), "Right col para 2 summary text.")
        doc.save(str(inp / "paper.pdf"))
        doc.close()
        has_pdf = True
    except Exception:
        has_pdf = False

    out_inv = tmp_path / "inv.json"
    r1 = subprocess.run([sys.executable, str(SCRIPTS / "inspect_inputs.py"), str(inp), "--out", str(out_inv)], capture_output=True, text=True)
    assert r1.returncode == 0, r1.stderr
    inv = json.loads(out_inv.read_text(encoding="utf-8"))
    if has_pdf:
        pdf_detail = inv["files"][0]
        assert pdf_detail["two_column_pages"] == [1, 2]
        assert len(pdf_detail["continued_tables_detected"]) >= 1
        assert "Table 1" in pdf_detail["captions_detected"]

    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "ds-r3", "output_contract": {"status": {"type": "string"}, "sections": {"type": "array"}, "tables": {"type": "array"}}}), encoding="utf-8")
    res = tmp_path / "res.json"
    res.write_text(json.dumps({
        "case_id": "ds-r3",
        "status": "ok",
        "page_count": 1,
        "sections": [{"title": "Methods", "page": 2}, {"title": "Intro", "page": 1}],
        "tables": [{"id": "T1", "rows": []}],
    }), encoding="utf-8")
    r2 = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(res), "--materials", str(inp)], capture_output=True, text=True)
    assert r2.returncode == 0, r2.stdout
    rep = json.loads(r2.stdout)
    assert rep["metrics"]["section_order_regressions"] == 1
    assert rep["metrics"]["empty_tables"] == 1
    if has_pdf:
        assert any("page_count_mismatch" in w for w in rep["warnings"])
        assert any("missing_pdf_captions" in w for w in rep["warnings"])
