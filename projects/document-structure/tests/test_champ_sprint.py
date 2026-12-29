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
        import fitz  # type: ignore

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
