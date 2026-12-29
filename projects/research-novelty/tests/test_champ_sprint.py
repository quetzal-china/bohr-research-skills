"""Championship sprint tests for research-novelty PDF extraction & warn-first steelman checks."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"


def test_inspect_and_audit_support_pdf_dois_and_steelman_check(tmp_path: Path) -> None:
    inp = tmp_path / "input"
    inp.mkdir()
    try:
        import fitz  # type: ignore

        doc = fitz.open()
        pg = doc.new_page()
        pg.insert_text(
            (50, 80),
            "DOI: 10.1038/s41586-024-00001-x\n"
            "Transformer baseline on QM9 benchmark reports MAE 0.021.\n"
            "Limitation: small sample and high overhead.",
        )
        doc.save(str(inp / "prior_work.pdf"))
        doc.close()
        has_pdf = True
    except Exception:
        has_pdf = False
        (inp / "prior_work.md").write_text(
            "DOI: 10.1038/s41586-024-00001-x Transformer baseline on QM9 reports MAE 0.021. Limitation: small sample.",
            encoding="utf-8",
        )

    out_inv = tmp_path / "inv.json"
    r1 = subprocess.run([sys.executable, str(SCRIPTS / "inspect_inputs.py"), str(inp), "--out", str(out_inv)], capture_output=True, text=True)
    assert r1.returncode == 0, r1.stderr
    inv = json.loads(out_inv.read_text(encoding="utf-8"))
    assert "10.1038/s41586-024-00001-x" in inv["summary"]["unique_dois"]
    assert inv["summary"]["prior_art_matrix_rows"] >= 1
    assert "baseline" in inv["prior_art_matrix_seed"][0]["baseline_cues"]

    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "rn-champ", "output_contract": ["case_id", "decision"]}), encoding="utf-8")
    res = tmp_path / "result.json"
    res.write_text(
        json.dumps({
            "case_id": "rn-champ",
            "decision": "proceed_with_pilot",
            "doi": "10.1038/s41586-024-00001-x",
            "notes": "Falsifiable hypothesis against strongest prior steelman baseline with prior-art matrix, feasibility pilot, and flip boundary.",
        }),
        encoding="utf-8",
    )
    r2 = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(res), "--materials", str(inp)], capture_output=True, text=True)
    assert r2.returncode == 0, r2.stdout
    rep = json.loads(r2.stdout)
    assert rep["status"] == "pass"
    assert rep["metrics"]["unverified_doi_count"] == 0, f"has_pdf={has_pdf}, rep={rep}"
    assert rep["metrics"]["has_steelman_or_closest_prior"] is True
