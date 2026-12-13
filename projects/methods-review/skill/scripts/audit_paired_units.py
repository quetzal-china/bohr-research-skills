"""Audit experimental units for a two-condition paired repeat design."""
import argparse
import csv
from collections import defaultdict
from decimal import Decimal, DecimalException
from fractions import Fraction
import hashlib
import io
import json
import math
from pathlib import Path
from statistics import mean, median, variance


def read_measurements(text, *, label="condition", allowed_labels=("before", "after")):
    reader = csv.DictReader(io.StringIO(text, newline=""))
    required = {"unit", label, "repeat", "value"}
    if not reader.fieldnames or set(reader.fieldnames) != required or len(reader.fieldnames) != 4:
        raise ValueError(f"CSV header must contain unit, {label}, repeat and value")
    units = defaultdict(dict)
    count = 0
    for count, row in enumerate(reader, start=1):
        if None in row or any(row[key] is None or not row[key].strip() for key in required):
            raise ValueError(f"CSV line {reader.line_num} has an empty or extra field")
        unit, condition, repeat = (row[key].strip() for key in ("unit", label, "repeat"))
        if condition not in allowed_labels:
            raise ValueError(f"CSV line {reader.line_num} has unsupported {label} {condition!r}")
        key = (condition, repeat)
        if key in units[unit]:
            raise ValueError(f"CSV line {reader.line_num} duplicates {unit}/{condition}/{repeat}")
        try:
            value = Fraction(Decimal(row["value"]))
        except (DecimalException, ValueError, OverflowError) as error:
            raise ValueError(f"CSV line {reader.line_num} requires a finite decimal value") from error
        units[unit][key] = value
    return units, count


def exact_text(number):
    return str(Decimal(number.numerator) / Decimal(number.denominator))


def summarize(differences):
    positive = sum(value > 0 for value in differences)
    negative = sum(value < 0 for value in differences)
    informative = positive + negative
    if informative:
        # Build binomial coefficients by recurrence, keeping the tail count exact.
        term = tail = 1
        for index in range(1, min(positive, negative) + 1):
            term = term * (informative - index + 1) // index
            tail += term
        probability = min(Fraction(1), Fraction(2 * tail, 1 << informative))
    else:
        probability = None
    return {
        "n_differences": len(differences), "positive": positive, "negative": negative,
        "ties": len(differences) - informative, "mean_change": exact_text(mean(differences)),
        "median_change": exact_text(median(differences)),
        "two_sided_sign_p": exact_text(probability) if probability is not None else None,
    }


def paired_mean(differences):
    """One change per independent unit, including zero changes."""
    n = len(differences)
    estimate = mean(differences)
    se = math.sqrt(variance(differences) / n)
    result = {
        "n_differences": n, "mean_change": exact_text(estimate),
        "standard_error": se, "df": n - 1, "inference": None,
    }
    if not se:
        result["status"] = "zero_observed_variance"
        return result
    try:
        from scipy.stats import t
    except ImportError:
        result["status"] = "scipy_unavailable"
        return result
    delta = float(estimate)
    statistic = delta / se
    margin = float(t.ppf(0.975, n - 1)) * se
    result["status"] = "paired_t_computed"
    result["inference"] = {
        "t": statistic, "two_sided_p": float(2 * t.sf(abs(statistic), n - 1)),
        "confidence_level": 0.95, "confidence_interval": [delta - margin, delta + margin],
    }
    return result


def audit(text, unit_evidence="", repeat_evidence="", *, paired_t_evidence=None):
    units, n_rows = read_measurements(text)
    if not units:
        raise ValueError("CSV contains no measurements")
    counts = []
    paired = {}
    for unit, values in sorted(units.items()):
        before = {repeat for condition, repeat in values if condition == "before"}
        after = {repeat for condition, repeat in values if condition == "after"}
        counts.append({
            "unit": unit, "n_before": len(before), "n_after": len(after),
            "before_only": sorted(before - after), "after_only": sorted(after - before),
        })
        paired[unit] = [
            values["after", repeat] - values["before", repeat]
            for repeat in sorted(before & after)
        ]
    missing_evidence = []
    if not unit_evidence.strip():
        missing_evidence.append("Independent experimental-unit assignment or sampling record")
    if not repeat_evidence.strip():
        missing_evidence.append("Repeat and condition linkage showing how each pair was formed")
    if any(row["before_only"] or row["after_only"] for row in counts):
        missing_evidence.append("Missing or unmatched technical repeats and handling plan")
    if len(units) < 2:
        missing_evidence.append("At least two independent paired units")
    if paired_t_evidence is not None and not paired_t_evidence.strip():
        missing_evidence.append("Documented paired mean analysis and assumptions")
    report = {
        "status": "needs_review" if missing_evidence else "computed",
        "observations": n_rows, "candidate_units": len(units), "unit_table": counts,
        "evidence": {"independent_unit": unit_evidence, "repeat_pairing": repeat_evidence},
        "evidence_needed": missing_evidence,
    }
    if paired_t_evidence is not None:
        report["evidence"]["paired_t"] = paired_t_evidence
    if missing_evidence:
        return report
    per_unit = [mean(differences) for differences in paired.values()]
    for row, change in zip(counts, per_unit):
        row["mean_paired_change"] = exact_text(change)
    if paired_t_evidence is not None:
        report["paired_mean_test"] = paired_mean(per_unit)
        return report
    report["independent_unit_summary"] = summarize(per_unit)
    repeats = [change for differences in paired.values() for change in differences]
    if len(repeats) > len(per_unit):
        report["invalid_repeat_level_sensitivity"] = summarize(repeats)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_file", type=Path)
    parser.add_argument("--unit-evidence", default="", help="Exact source locator supporting independent unit IDs")
    parser.add_argument("--repeat-evidence", default="", help="Exact source locator supporting technical-repeat pairing")
    parser.add_argument("--paired-t-evidence", help="Select paired mean t check only. Cite analysis and assumptions.")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    try:
        raw = args.csv_file.read_bytes()
        result = audit(raw.decode("utf-8-sig"), args.unit_evidence, args.repeat_evidence,
                       paired_t_evidence=args.paired_t_evidence)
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
