"""Round-4 adversarial hardening tests for manuscript-evidence."""
from __future__ import annotations

from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import crosscheck_claims as cc  # noqa: E402


def test_r4_abstract_drift_causal_novelty_and_bare_pvalue(tmp_path: Path):
    src = tmp_path / "sources"
    src.mkdir()
    (src / "data.txt").write_text("Observational cohort n = 120. Accuracy 84.2%.\n", encoding="utf-8")
    draft = tmp_path / "draft.md"
    draft.write_text(
        "# Abstract\n"
        "For the first ever time, our observational study proves treatment causes 91.5% improvement (p < 0.05).\n"
        "# Results\n"
        "In n = 120 participants, observed accuracy was 84.2%.\n",
        encoding="utf-8",
    )
    rep = cc.crosscheck(draft, src)
    assert "91.5%" in rep["abstract_numbers_absent_in_body"]
    assert len(rep["causal_overclaim_flags"]) == 1
    assert len(rep["ungrounded_novelty_flags"]) == 1
    assert len(rep["bare_pvalue_without_effect_or_n"]) == 1
