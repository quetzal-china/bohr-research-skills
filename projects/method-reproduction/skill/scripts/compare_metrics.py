"""Compare finite reported metrics with predeclared sourced tolerances."""

import argparse
from decimal import Decimal
import json
from pathlib import Path


def finite(value):
    if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
        raise ValueError("expected a number")
    number = Decimal(str(value))
    if not number.is_finite():
        raise ValueError("non-finite number")
    return number


def numeric_text(value):
    return str(value.normalize())


def compare(reference, observed):
    if not isinstance(reference, dict) or not reference or not isinstance(observed, dict):
        raise ValueError("expected a nonempty reference object and an observed object")
    comparisons = {}
    for key, spec in reference.items():
        if not isinstance(spec, dict) or not isinstance(spec.get("source"), str) or not spec["source"].strip():
            raise ValueError(f"{key}: reference needs a source")
        target = finite(spec["value"])
        absolute = finite(spec["atol"])
        relative = finite(spec["rtol"])
        if absolute < 0 or relative < 0:
            raise ValueError(f"{key}: tolerance must be nonnegative")
        limit = absolute + relative * abs(target)
        record = {"reference": numeric_text(target), "source": spec["source"],
                  "atol": numeric_text(absolute), "rtol": numeric_text(relative),
                  "limit": numeric_text(limit)}
        if key not in observed or observed[key] is None:
            comparisons[key] = {**record, "status": "missing"}
            continue
        try:
            estimate = finite(observed[key])
        except (ValueError, ArithmeticError) as error:
            comparisons[key] = {**record, "status": "invalid", "reason": str(error)}
            continue
        difference = abs(estimate - target)
        comparisons[key] = {**record, "status": "match" if difference <= limit else "mismatch",
                            "observed": numeric_text(estimate), "absolute_error": numeric_text(difference)}
    statuses = {row["status"] for row in comparisons.values()}
    status = "mismatch" if "mismatch" in statuses else "partial" if statuses != {"match"} else "match"
    return {"status": status, "comparisons": comparisons}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("observed", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    try:
        reference = json.loads(args.reference.read_text(encoding="utf-8"), parse_float=Decimal)
        observed = json.loads(args.observed.read_text(encoding="utf-8"), parse_float=Decimal)
        result = compare(reference, observed)
    except (OSError, ValueError, KeyError, ArithmeticError) as exc:
        result = {"status": "invalid_input", "reason": str(exc), "comparisons": {}}
    payload = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.out:
        args.out.write_text(payload, encoding="utf-8")
    else:
        print(payload, end="")
    return 1 if result["status"] == "invalid_input" else 0


if __name__ == "__main__":
    raise SystemExit(main())
