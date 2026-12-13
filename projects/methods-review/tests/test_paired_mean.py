"""Check the published SCA shoe wear contrast and mean-specific edge cases."""
import builtins
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skill" / "scripts"))
from audit_paired_units import audit

WEAR = (ROOT / "examples" / "sole_wear.csv").read_text(encoding="utf-8")


def test_sole_wear_published_paired_mean_and_distinct_sign_question():
    scipy = pytest.importorskip("scipy.stats")
    evidence = ("SCA 7.2 Table 1 wearer", "same wearer, A minus B")
    sign = audit(WEAR, *evidence)
    assert sign["independent_unit_summary"]["two_sided_sign_p"] == "0.109375"
    report = audit(WEAR, *evidence, paired_t_evidence="SCA 7.2 paired t replay")
    assert "independent_unit_summary" not in report
    result = report["paired_mean_test"]
    assert result["mean_change"] == "-0.41"
    assert result["df"] == 9
    test = result["inference"]
    assert round(test["t"], 3) == -3.349
    assert [round(x, 3) for x in test["confidence_interval"]] == [-0.687, -0.133]
    expected = scipy.ttest_rel(
        [13.2, 8.2, 10.9, 14.3, 10.7, 6.6, 9.5, 10.8, 8.8, 13.3],
        [14, 8.8, 11.2, 14.2, 11.8, 6.4, 9.8, 11.3, 9.3, 13.6],
    )
    assert test["two_sided_p"] == pytest.approx(expected.pvalue)


def test_equal_unit_weight_and_zero_retained():
    text = ("unit,condition,repeat,value\n"
            "A,before,1,2\nA,after,1,1\nA,before,2,2\nA,after,2,3\n"
            "B,before,1,1\nB,after,1,5\n")
    report = audit(text, "unit log", "repeat log", paired_t_evidence="paired analysis")
    result = report["paired_mean_test"]
    assert result["mean_change"] == "2"
    assert result["df"] == 1
    assert result["standard_error"] == 2
    assert "invalid_repeat_level_sensitivity" not in report
    constant = text.replace("B,after,1,5", "B,after,1,1")
    result = audit(constant, "units", "pairs", paired_t_evidence="model")["paired_mean_test"]
    assert result["status"] == "zero_observed_variance"
    assert result["inference"] is None


def test_no_fallback_when_evidence_or_scipy_missing(monkeypatch):
    for text, evidence in [(WEAR, " "), (WEAR.rsplit("10,before", 1)[0], "paired")]:
        report = audit(text, "units", "pairs", paired_t_evidence=evidence)
        assert report["status"] == "needs_review"
        assert "independent_unit_summary" not in report
        assert "paired_mean_test" not in report
    real_import = builtins.__import__

    def unavailable(name, *args, **kwargs):
        if name == "scipy.stats":
            raise ImportError
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", unavailable)
    report = audit(WEAR, "units", "pairs", paired_t_evidence="analysis")
    assert report["paired_mean_test"]["status"] == "scipy_unavailable"
    assert report["paired_mean_test"]["inference"] is None
    assert "independent_unit_summary" not in report
