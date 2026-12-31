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
        import pymupdf as fitz  # type: ignore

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


def test_digest_title_dedup_clusters_and_new_warn_first_signals(tmp_path: Path) -> None:
    inp = tmp_path / "input"
    inp.mkdir()
    records = {
        "records": [
            {
                "id": "rec-preprint",
                "title": "Adaptive Graph Pruning for Molecular Property Prediction",
                "text": "arXiv preprint 2024. Contrary to earlier claims, pruning does not improve MAE on QM9.",
            },
            {
                "id": "rec-journal",
                "doi": "10.1000/agp-2025",
                "title": "Adaptive Graph Pruning for Molecular Property Prediction!",
                "text": "Journal version 2025. DOI 10.1000/agp-2025. Limitation: high compute overhead.",
            },
            {
                "id": "rec-dup",
                "doi": "10.1000/agp-2025",
                "title": "Duplicate index entry",
                "text": "Duplicate entry referencing 10.1000/agp-2025.",
            },
        ]
    }
    (inp / "corpus.json").write_text(json.dumps(records), encoding="utf-8")
    out_inv = tmp_path / "inv.json"
    out_digest = tmp_path / "corpus_digest.md"
    r1 = subprocess.run(
        [sys.executable, "-B", str(SCRIPTS / "inspect_inputs.py"), str(inp), "--out", str(out_inv), "--dump-digest", str(out_digest)],
        capture_output=True,
        text=True,
    )
    assert r1.returncode == 0, r1.stderr
    inv = json.loads(out_inv.read_text(encoding="utf-8"))
    assert inv["summary"]["dedup_cluster_count"] >= 2
    assert any(cl["reason"] == "matching_normalized_title" for cl in inv["dedup_clusters"])
    assert any(row["negative_or_conflict_cues"] for row in inv["prior_art_matrix_seed"])
    digest_text = out_digest.read_text(encoding="utf-8")
    assert "Deduplication & Version Clusters" in digest_text
    assert "Negative/Conflict:" in digest_text

    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "rn-digest", "output_contract": ["case_id", "summary"]}), encoding="utf-8")
    res = tmp_path / "result.json"
    res.write_text(
        json.dumps({"case_id": "rn-digest", "summary": "We conducted the experiment and confirmed novelty."}),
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
    assert any("global_novelty_overclaim_warning" in w for w in rep["warnings"])
    assert any("dedup_accounting_missing_warning" in w for w in rep["warnings"])
    assert rep["metrics"]["has_protocol_and_search_log"] is False
    assert rep["metrics"]["has_locator_or_quote_traceability"] is False
