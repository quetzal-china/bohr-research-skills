"""Round-4 adversarial edge-case tests for citation-audit/skill/scripts/check_citations.py."""
from __future__ import annotations

from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import check_citations as cc  # noqa: E402


def test_r4_retracted_typo_volpage_title_mismatch_and_overclaim(tmp_path: Path) -> None:
    src_dir = tmp_path / "sources"
    src_dir.mkdir()
    (src_dir / "p1.txt").write_text(
        "DOI: 10.1000/retracted1\n"
        "RETRACTED: Notice of Retraction.\n"
        "Author: Zhang, L. (2020). Catalytic oxidation of methane over copper zeolites. "
        "Journal of Catalysis, 385(2), 110-120.\n",
        encoding="utf-8",
    )
    (src_dir / "p2.txt").write_text(
        "DOI: 10.1000/mismatch2\n"
        "Author: Smith, J. (2022). Deep learning for protein folding predictions in silico. "
        "Nature Methods, 19(4), 401-410.\n",
        encoding="utf-8",
    )
    ms = tmp_path / "draft.md"
    ms.write_text(
        "This reaction conclusively proves methane activation [1].\n"
        "Protein structure always converges [2].\n\n"
        "# References\n"
        "[1] Zhnag, L. (2021). Catalytic oxidation of methane over copper zeolites. J Catal 385(2), 999-1005. doi:10.1000/retracted1\n"
        "[2] Smith, J. (2022). Randomized clinical trial of sodium restriction in hypertension. Nat Med 19(4), 401-410. doi:10.1000/mismatch2\n",
        encoding="utf-8",
    )
    rep = cc.check_citations(ms, sources_dir=src_dir)
    assert rep["summary"]["retracted_alerts_count"] >= 1
    assert rep["summary"]["overclaim_cues_count"] == 2
    dims = {f["dimension"] for f in rep["fidelity_flags"]}
    assert "year" in dims
    assert "author" in dims
    assert "volume_or_page" in dims
    assert "title_doi_mismatch" in dims
    assert rep["verdict_taxonomy_summary"].get("retracted_alert", 0) >= 1
    assert any("retracted_reference_alerts" in w for w in rep["warnings"])
