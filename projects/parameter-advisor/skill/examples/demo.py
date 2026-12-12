"""Compute real quadrature errors and audit the finite search."""

import argparse
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from optimize import solve


def quadrature(method, panels, function, end):
    step = end / panels
    if method == 0:
        return step * math.fsum(function((i + 0.5) * step) for i in range(panels))
    endpoints = 0.5 * (function(0.0) + function(end))
    return step * (endpoints + math.fsum(function(i * step) for i in range(1, panels)))


def make_spec():
    axis_source = "examples/demo.py, demonstration design in make_spec"
    response_source = "examples/demo.py, quadrature and analytic integral 1/5"
    panels = [4, 8, 16, 32, 64]
    rows = []
    for method in (0, 1):
        for n in panels:
            estimate = abs(quadrature(method, n, lambda x: x**4, 1.0) - 0.2)
            rows.append({
                "id": f"{('midpoint', 'trapezoid')[method]}-{n:02}",
                "parameters": {"method_id": method, "panels": n},
                "source": response_source,
                "resources": {"function_evaluations": n + method},
                "responses": {"absolute_error": {
                    "estimate": estimate, "interval": [estimate, estimate],
                    "basis": "computed", "source": response_source,
                }},
            })
    return {
        "case_id": "demo-x4-unit-interval",
        "scope": "benign_numerical",
        "axes": {
            "method_id": {"unit": "algorithm ID", "values": [0, 1], "source": axis_source},
            "panels": {"unit": "panels", "values": panels, "source": axis_source},
        },
        "resources": {"function_evaluations": {"unit": "calls", "max": 33, "source": axis_source}},
        "metrics": {"absolute_error": {
            "unit": "dimensionless", "direction": "min", "threshold": 0.001,
            "method": "absolute discrepancy from the analytic integral of x^4 on [0,1]",
            "source": response_source,
        }},
        "primary_metric": "absolute_error",
        "candidates": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    spec = make_spec()
    result = solve(spec)
    winner = result["recommendation"]
    params = winner["parameters"]
    # Independently evaluate closed-form midpoint / trapezoid errors for x^4.
    n = params["panels"]
    inverse_n_squared = 1 / n**2
    if params["method_id"] == 0:
        expected = inverse_n_squared / 6 - 7 * inverse_n_squared**2 / 240
    else:
        expected = inverse_n_squared / 3 - inverse_n_squared**2 / 30
    actual = winner["responses"]["absolute_error"]["estimate"]
    if not math.isclose(actual, expected, rel_tol=0, abs_tol=1e-15):
        raise RuntimeError("closed-form check failed")
    # Change the budget and independently re-run the entire grid audit.
    spec["resources"]["function_evaluations"]["max"] = 16
    tighter = solve(spec)
    print(json.dumps({
        "case": spec["case_id"], "grid_size": result["grid_size"], "counts": result["counts"],
        "selected": winner["id"], "absolute_error": actual, "formula_error": expected,
        "selected_with_16_calls": tighter["recommendation"]["id"],
        "pareto_ids": result["pareto_ids"],
    }, indent=2))
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        for name, obj in (("spec.json", make_spec()), ("result.json", result),
                          ("tight-budget-spec.json", spec), ("tight-budget-result.json", tighter)):
            (args.out / name).write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
