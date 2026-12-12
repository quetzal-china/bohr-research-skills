"""Regression checks for experimental-unit counts and inferential gates."""
from pathlib import Path
import sys

import pytest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skill" / "scripts"))
from audit_paired_units import audit


HEADER = "unit,condition,repeat,value\n"


def build(values):
    return HEADER + "".join(
        f"{unit},{condition},{repeat},{value}\n"
        for unit, condition, repeat, value in values
    )


def test_known_exact_sign_probabilities_with_technical_reads():
    rows = []
    for unit, change in enumerate((-1, 1, 1, 1, 1, 1)):
        for repeat in range(4):
            rows.extend([(unit, "before", repeat, 0), (unit, "after", repeat, change)])
    result = audit(build(rows), "allocation log", "timing log")
    correct = result["independent_unit_summary"]
    invalid = result["invalid_repeat_level_sensitivity"]
    assert (correct["n_differences"], correct["two_sided_sign_p"]) == (6, "0.21875")
    assert (invalid["n_differences"], invalid["two_sided_sign_p"]) == (24, "0.00154387950897216796875")
    assert result["unit_table"][0]["mean_paired_change"] == "-1"


def test_missing_design_evidence_suppresses_inference():
    result = audit(build([("A", "before", 1, 0), ("A", "after", 1, 1)]))
    assert result["status"] == "needs_review"
    assert "independent_unit_summary" not in result
    assert len(result["evidence_needed"]) == 3


def test_unmatched_pairs_are_reported_without_dropping_rows():
    result = audit(build([
        ("A", "before", 1, 0), ("A", "after", 2, 1),
        ("B", "before", 1, 2), ("B", "after", 1, 3),
    ]), "allocation log", "repeat labels")
    assert result["observations"] == 4
    assert result["unit_table"][0]["before_only"] == ["1"]
    assert result["status"] == "needs_review"


def test_all_ties_return_no_p_and_no_pseudoreplication_comparison():
    result = audit(build([
        ("A", "before", 1, ".1"), ("A", "after", 1, ".10"),
        ("B", "before", 1, ".3"), ("B", "after", 1, ".300"),
    ]), "allocation log", "repeat labels")
    assert result["independent_unit_summary"]["ties"] == 2
    assert result["independent_unit_summary"]["two_sided_sign_p"] is None
    assert "invalid_repeat_level_sensitivity" not in result


@pytest.mark.parametrize(("row", "error"), [
    ("A,before,1,NaN\n", "finite decimal"),
    ("A,before,1,1\nA,before,1,2\n", "duplicates"),
])
def test_invalid_rows_have_diagnostic(row, error):
    with pytest.raises(ValueError, match=error):
        audit(HEADER + row)


def test_matches_published_nist_sign_test_example():
    # NIST TN 2106 §4.2.2 reports twenty paired differences and p = 0.0026.
    changes = [13, 7, 8, 1, -1, 7, 13, -6, 23, 1, 6, 2, 12, 12, -3, 7, 14, 3, 12, 1]
    rows = []
    for unit, change in enumerate(changes):
        rows.extend([(unit, "before", 1, 0), (unit, "after", 1, change)])
    result = audit(build(rows), "NIST TN 2106 §4.2.2", "One published contrast per pair")
    probability = result["independent_unit_summary"]["two_sided_sign_p"]
    assert round(float(probability), 4) == 0.0026
