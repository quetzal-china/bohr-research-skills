"""Round-3 tests for bidirectional citation closure and 4-way fidelity scanning."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import check_citations as cc  # noqa: E402


def test_check_citations_bidirectional_closure_and_four_way_fidelity(tmp_path: Path):
    src_dir = tmp_path / "sources"
    src_dir.mkdir()
    (src_dir / "paper1.txt").write_text(
        "Title: Correlational Study\nAuthor: Jane Smith\nYear: 2021\nDOI: 10.1000/s1.2021\n",
        encoding="utf-8",
    )
    ms = tmp_path / "draft.md"
    ms.write_text(
        "# Introduction\n"
        "Prior work proves that X causes Y in all cases [1, 3].\n"
        "See also [2].\n"
        "\n# References\n"
        "[1] Jones, A. (2019). Correlational Study. DOI: 10.1000/s1.2021\n"
        "[2] Lee, B. (2020). Valid Ref. DOI: 10.9999/unseen.2020\n"
        "[4] Unused, C. (2022). Never Cited. DOI: 10.1000/s1.2021\n",
        encoding="utf-8",
    )

    rep = cc.check_citations(ms, sources_dir=src_dir)
    assert rep["orphan_in_text_citations"] == [3]
    assert rep["uncited_bibliography_entries"] == [4]
    assert rep["duplicate_bibliography_dois"] == ["10.1000/s1.2021"]
    dims = {f["dimension"] for f in rep["fidelity_flags"]}
    assert {"author", "year", "doi"} <= dims
    assert rep["summary"]["overclaim_cues_count"] == 1

    # Warn-first audit_output keeps exit 0 while surfacing closure warnings
    case_path = tmp_path / "case.json"
    case_path.write_text(json.dumps({"case_id": "ca-01", "output_contract": ["case_id", "findings"]}), encoding="utf-8")
    out_path = tmp_path / "result.json"
    out_path.write_text(json.dumps({
        "case_id": "ca-01",
        "findings": [{"verdict": "mismatch", "severity": "major", "excerpt": "Prior work proves", "revision": "Soften."}],
    }), encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, "-B", str(SCRIPTS / "audit_output.py"),
         "--case", str(case_path), "--output", str(out_path), "--materials", str(src_dir), "--manuscript", str(ms)],
        capture_output=True, text=True, encoding="utf-8",
    )
    assert proc.returncode == 0
    payload = json.loads(proc.stdout)
    assert payload["metrics"]["orphan_in_text_count"] == 1
    assert any("citation_closure:" in w for w in payload["warnings"])
