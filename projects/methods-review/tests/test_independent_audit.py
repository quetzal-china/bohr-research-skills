"""Audit disjoint groups and cross-check Welch values independently."""
import builtins
import math
from pathlib import Path
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skill" / "scripts"))
sys.path.insert(0, str(ROOT / "examples"))
from audit_independent_groups import audit_independent
from demo_independent import COMPARISON, CONTROL


def sample(control=CONTROL, comparison=COMPARISON):
    rows = ["unit,group,repeat,value"]
    for group, values in (("standard", control), ("candidate", comparison)):
        for index, value in enumerate(values, 1):
            offsets = (-1, 0, 1) if index % 2 else (0,)
            rows.extend(f"{group}-{index},{group},{repeat},{value + offset}" for repeat, offset in enumerate(offsets, 1))
    return "\n".join(rows)


def verified(text=None, check_welch=""):
    return audit_independent(text or sample(), "standard", "candidate", "unit log", "group log", check_welch)


def test_unequal_repeats_count_each_unit_once():
    result = verified()
    groups = result["group_comparison"]
    assert result["observations"] == 19
    assert groups["control"]["n"] == 4
    assert groups["comparison"]["n"] == 5
    assert groups["control"]["mean"] == "10.5"
    assert groups["comparison"]["mean"] == "13.6"
    assert groups["difference_comparison_minus_control"] == "3.1"
    assert groups["standard_error"] == pytest.approx(math.sqrt(1.4766666666666666))
    assert result["inference_status"] == "welch_suitability_unconfirmed"


def test_welch_output_against_scipy_ttest_ind():
    scipy = pytest.importorskip("scipy.stats")
    expected = scipy.ttest_ind(COMPARISON, CONTROL, equal_var=False)
    result = verified(check_welch="reviewed shape and independent design")
    groups = result["group_comparison"]
    observed = groups["welch_inference"]
    interval = expected.confidence_interval()
    assert groups["welch_df"] == pytest.approx(expected.df)
    assert observed["two_sided_p"] == pytest.approx(expected.pvalue)
    assert observed["confidence_interval"] == pytest.approx([interval.low, interval.high])


def test_missing_scipy_preserves_summary(monkeypatch):
    real_import = builtins.__import__

    def without_scipy(name, *args, **kwargs):
        if name == "scipy.stats":
            raise ImportError("Test environment without SciPy")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", without_scipy)
    result = verified(check_welch="reviewed shape and independent design")
    assert result["inference_status"] == "scipy_unavailable"
    assert result["group_comparison"]["welch_df"] > 0
    assert result["group_comparison"]["welch_inference"] is None


def test_crossed_ids_and_missing_metadata_block_calculation():
    rows = sample() + "\nstandard-1,candidate,3,15"
    result = audit_independent(rows, "standard", "candidate")
    assert result["crossed_units"] == ["standard-1"]
    assert len(result["evidence_needed"]) == 3
    assert "group_comparison" not in result


def test_zero_within_group_variances_and_singletons():
    constant = verified(sample((1, 1), (2, 2)))
    assert constant["group_comparison"]["standard_error"] == 0
    assert constant["inference_status"] == "zero_observed_variance"
    singleton = verified(sample((1,), (1, 2)))
    assert singleton["group_comparison"]["standard_error"] is None
    assert singleton["inference_status"] == "insufficient_units_for_variance"
