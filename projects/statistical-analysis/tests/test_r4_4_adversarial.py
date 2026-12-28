"""Round-4 adversarial edge-case tests for statistical-analysis/skill/scripts/verify_stats.py."""
from __future__ import annotations

from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import verify_stats as vs  # noqa: E402


def test_r4_paired_multiplicity_skew_hedges_ci_and_simpsons(tmp_path: Path) -> None:
    # 1. Small-n heavily skewed -> nonparametric recommendation + Hedges' g CI
    cmp = vs.compare_two_groups([1, 1, 2, 2, 3, 25], [2, 2, 3, 3, 4, 4], "A", "B")
    assert cmp["small_n_nonnormal_warning"] is True
    assert cmp["recommended_test"] == "mann_whitney_u_or_permutation"
    assert isinstance(cmp["hedges_g_ci95"], list) and len(cmp["hedges_g_ci95"]) == 2
    assert cmp["hedges_g_ci95"][0] <= cmp["hedges_g"] <= cmp["hedges_g_ci95"][1]

    # 2. Paired design + multiple comparisons warning
    csv_paired = tmp_path / "paired.csv"
    csv_paired.write_text(
        "unit_id,group,value\n"
        "u1,A,10\nu1,B,12\nu1,C,15\n"
        "u2,A,11\nu2,B,13\nu2,C,14\n"
        "u3,A,9\nu3,B,11\nu3,C,16\n",
        encoding="utf-8",
    )
    rep = vs.analyze_csv(csv_paired, "group", "value", unit_col="unit_id")
    assert rep["paired_design_check"]["paired_design_detected"] is True
    assert any("paired_design_detected" in w for w in rep["warnings"])
    assert any("multiple_comparisons_warning" in w for w in rep["warnings"])

    # 3. Simpson's paradox sign reversal
    csv_sp = tmp_path / "simpson.csv"
    rows = (
        # Stratum easy: A < B (80 vs 90), mostly A
        [("A", "easy", 80)] * 8 + [("B", "easy", 90)] * 2
        # Stratum hard: A < B (40 vs 50), mostly B
        + [("A", "hard", 40)] * 2 + [("B", "hard", 50)] * 8
    )
    csv_sp.write_text(
        "group,stratum,value\n" + "\n".join(f"{g},{s},{v}" for g, s, v in rows) + "\n",
        encoding="utf-8",
    )
    sp_rep = vs.analyze_csv(csv_sp, "group", "value", stratum_col="stratum")
    assert sp_rep["simpsons_paradox_check"]["simpsons_paradox_alert"] is True
    assert sp_rep["simpsons_paradox_check"]["pooled_diff"] > 0
    assert all(d < 0 for d in sp_rep["simpsons_paradox_check"]["stratum_diffs"].values())
    assert any("simpsons_paradox_alert" in w for w in sp_rep["warnings"])
