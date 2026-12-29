"""Round-3 verification tests for reading-annotations (quote-to-span, duplicate-note clustering, concept links)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"


def test_r3_duplicate_note_clustering_concept_links_and_quote_verifier(tmp_path: Path) -> None:
    inp = tmp_path / "input"
    inp.mkdir()
    note_text = "Solid-state electrolyte impedance drops sharply after 400C annealing."
    (inp / "paperA_notes.md").write_text(f"#solid-state [[annealing]]\n\n{note_text}\nDOI: 10.1000/ra.1\n", encoding="utf-8")
    (inp / "paperB_notes.md").write_text(f"#solid-state [[annealing]]\n\n{note_text}\nDOI: 10.1000/ra.1\n", encoding="utf-8")

    out_inv = tmp_path / "inv.json"
    r1 = subprocess.run([sys.executable, str(SCRIPTS / "inspect_inputs.py"), str(inp), "--out", str(out_inv)], capture_output=True, text=True)
    assert r1.returncode == 0, r1.stderr
    inv = json.loads(out_inv.read_text(encoding="utf-8"))
    assert inv["summary"]["duplicate_note_clusters"] >= 1
    assert inv["summary"]["shared_concept_links"] >= 1
    assert inv["summary"]["shared_doi_links"] >= 1

    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "ra-r3", "output_contract": {"status": {"type": "string"}, "notes": {"type": "array"}}}), encoding="utf-8")
    res = tmp_path / "res.json"
    res.write_text(json.dumps({
        "case_id": "ra-r3",
        "status": "ok",
        "notes": [
            {"file": "paperA_notes.md", "page": 1, "quote": note_text, "concept": "solid-state", "sha256": "abc", "recovery": "none"},
            {"file": "paperB_notes.md", "page": 1, "quote": "This fabricated quote is not in any source file at all."},
        ],
    }), encoding="utf-8")

    r2 = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(res), "--materials", str(inp)], capture_output=True, text=True)
    assert r2.returncode == 0, r2.stdout
    rep = json.loads(r2.stdout)
    assert rep["metrics"]["quotes_checked"] == 2
    assert rep["metrics"]["quotes_verified"] == 1
    assert rep["metrics"]["quotes_unmatched"] == 1
    assert any("not matched verbatim" in w for w in rep["warnings"])
