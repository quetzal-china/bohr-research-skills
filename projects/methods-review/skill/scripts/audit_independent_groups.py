"""Audit two disjoint independent groups without pairing by row or repeat ID."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import mean, variance

from audit_paired_units import exact_text, read_measurements


def audit_independent(text, control, comparison, unit_evidence="", group_evidence="", welch_evidence=""):
    if not control.strip() or not comparison.strip() or control == comparison:
        raise ValueError("Specify two distinct, nonempty group labels")
    labels = (control, comparison)
    units, observations = read_measurements(text, label="group", allowed_labels=labels)
    if not units:
        raise ValueError("CSV contains no measurements")
    grouped = {group: [] for group in labels}
    unit_table = []
    crossed_units = []
    for unit, values in sorted(units.items()):
        groups = {group for group, _ in values}
        if len(groups) != 1:
            crossed_units.append(unit)
            continue
        group, = groups
        value = mean(values.values())
        grouped[group].append(value)
        unit_table.append({"unit": unit, "group": group, "repeat_count": len(values), "unit_mean": exact_text(value)})

    evidence_needed = []
    if not unit_evidence.strip():
        evidence_needed.append("Independent experimental-unit and technical-repeat mapping")
    if not group_evidence.strip():
        evidence_needed.append("Group assignment and disjointness evidence")
    if crossed_units:
        evidence_needed.append("Resolve unit IDs present in more than one group")
    if any(not values for values in grouped.values()):
        evidence_needed.append("At least one documented unit in both groups")
    report = {
        "status": "needs_review" if evidence_needed else "computed",
        "observations": observations, "candidate_units": len(units),
        "unit_table": unit_table, "crossed_units": crossed_units,
        "evidence": {"independent_unit": unit_evidence, "group_assignment": group_evidence, "welch_conditions": welch_evidence},
        "evidence_needed": evidence_needed,
    }
    if evidence_needed:
        return report

    left, right = (grouped[group] for group in labels)
    difference = mean(right) - mean(left)
    comparison_result = {
        "control": {"label": control, "n": len(left), "mean": exact_text(mean(left))},
        "comparison": {"label": comparison, "n": len(right), "mean": exact_text(mean(right))},
        "difference_comparison_minus_control": exact_text(difference),
        "standard_error": None, "welch_df": None, "welch_inference": None,
    }
    report["group_comparison"] = comparison_result
    if min(len(left), len(right)) < 2:
        report["inference_status"] = "insufficient_units_for_variance"
        return report

    left_component = variance(left) / len(left)
    right_component = variance(right) / len(right)
    variance_difference = left_component + right_component
    standard_error = math.sqrt(variance_difference)
    comparison_result["standard_error"] = standard_error
    if not standard_error:
        report["inference_status"] = "zero_observed_variance"
        return report

    denominator = left_component ** 2 / (len(left) - 1) + right_component ** 2 / (len(right) - 1)
    degrees = float(variance_difference ** 2 / denominator)
    comparison_result["welch_df"] = degrees

    if not welch_evidence.strip():
        report["inference_status"] = "welch_suitability_unconfirmed"
        return report
    try:
        from scipy.stats import t
    except ImportError:
        report["inference_status"] = "scipy_unavailable"
        return report
    estimate = float(difference)
    margin = float(t.ppf(0.975, degrees)) * standard_error
    p = float(2 * t.sf(abs(estimate / standard_error), degrees))
    comparison_result["welch_inference"] = {
        "confidence_level": 0.95, "confidence_interval": [estimate - margin, estimate + margin],
        "two_sided_p": p,
    }
    report["inference_status"] = "welch_computed"
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_file", type=Path)
    parser.add_argument("--control", required=True)
    parser.add_argument("--comparison", required=True)
    parser.add_argument("--unit-evidence", default="")
    parser.add_argument("--group-evidence", default="")
    parser.add_argument("--welch-evidence", default="")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    try:
        raw = args.csv_file.read_bytes()
        result = audit_independent(
            raw.decode("utf-8-sig"), args.control, args.comparison, args.unit_evidence,
            args.group_evidence, args.welch_evidence,
        )
        result["input_sha256"] = hashlib.sha256(raw).hexdigest()
        payload = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        if args.out:
            args.out.write_text(payload, encoding="utf-8")
        else:
            print(payload, end="")
    except (OSError, ValueError, OverflowError) as error:
        parser.exit(2, f"Input or output error: {error}\n")


if __name__ == "__main__":
    main()
