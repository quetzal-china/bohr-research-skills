"""Recompute Longley OLS by two methods on the same NIST data and tolerance."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import platform
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skill" / "scripts"))
from compare_metrics import compare

SOURCE = "https://www.itl.nist.gov/div898/strd/lls/data/LINKS/DATA/Longley.dat"
EXPECTED_SHA256 = "fc4b0c824f8f0b834eb8e7d1c4c7e0b3cebdd7987bcb085e8f5e1007582480ea"
ATOL = "1e-12"
RTOL = "1e-10"


def read_nist(data):
    fingerprint = hashlib.sha256(data).hexdigest()
    if fingerprint != EXPECTED_SHA256:
        raise ValueError(f"source SHA-256 differs from the pinned version: {fingerprint}")
    text = data.decode("ascii")
    header = "Data:     y       x1      x2      x3       x4       x5     x6"
    certification, _, data_text = text.partition(header)
    rows = [list(map(float, row.split())) for row in data_text.splitlines() if row.strip()]
    if len(rows) != 16 or any(len(row) != 7 or not all(map(math.isfinite, row)) for row in rows):
        raise ValueError("unexpected Longley table shape or nonfinite source")
    estimates = dict(re.findall(r"(?m)^\s*(B[0-6])\s+(\S+)\s+\S+\s*$", certification))
    matches = {
        "residual_sd": r"Residual\s+Standard Deviation\s+(\S+)",
        "r_squared": r"R-Squared\s+(\S+)",
        "residual_ss": r"(?m)^Residual\s+9\s+(\S+)\s+\S+",
    }
    for key, pattern in matches.items():
        match = re.search(pattern, certification)
        if not match:
            raise ValueError(f"NIST certification metric unavailable: {key}")
        estimates[key] = match.group(1)
    if len(estimates) != 10:
        raise ValueError("NIST certification table is incomplete")
    rule = {key: {"value": value, "atol": ATOL, "rtol": RTOL,
                  "source": f"{SOURCE} — certified statistic {key}"}
            for key, value in estimates.items()}
    return [[1.0, *row[1:]] for row in rows], [row[0] for row in rows], rule


def dot(a, b):
    return math.fsum(x * y for x, y in zip(a, b))


def solve_upper(triangular, target):
    solution = [0.0] * len(triangular)
    for row in reversed(range(len(triangular))):
        tail = dot(triangular[row][row + 1:], solution[row + 1:])
        solution[row] = (target[row] - tail) / triangular[row][row]
    return solution


def normal_equations(design, response):
    columns = list(zip(*design))
    matrix = [[dot(left, right) for right in columns] for left in columns]
    target = [dot(column, response) for column in columns]
    for step in range(len(matrix)):
        pivot = max(range(step, len(matrix)), key=lambda i: abs(matrix[i][step]))
        matrix[pivot], matrix[step] = matrix[step], matrix[pivot]
        target[pivot], target[step] = target[step], target[pivot]
        for row in range(step + 1, len(matrix)):
            factor = matrix[row][step] / matrix[step][step]
            for col in range(step, len(matrix)):
                matrix[row][col] -= factor * matrix[step][col]
            target[row] -= factor * target[step]
    return solve_upper(matrix, target)


def householder_qr(design, response):
    matrix = [row.copy() for row in design]
    target = response.copy()
    width = len(matrix[0])
    for step in range(width):
        window = [row[step] for row in matrix[step:]]
        window[0] += math.copysign(math.hypot(*window), window[0])
        magnitude = math.hypot(*window)
        if magnitude == 0:
            raise ValueError("zero Householder direction")
        vector = [value / magnitude for value in window]
        for col in range(step, width):
            projection = 2 * dot(vector, [row[col] for row in matrix[step:]])
            for idx, value in enumerate(vector, start=step):
                matrix[idx][col] -= projection * value
        projection = 2 * dot(vector, target[step:])
        for idx, value in enumerate(vector, start=step):
            target[idx] -= projection * value
    return solve_upper(matrix[:width], target[:width])


def metrics(design, response, coefficients):
    mean = math.fsum(response) / len(response)
    total_ss = math.fsum((actual - mean) ** 2 for actual in response)
    residual_ss = math.fsum((actual - dot(row, coefficients)) ** 2 for row, actual in zip(design, response))
    return {
        **{f"B{i}": value for i, value in enumerate(coefficients)},
        "residual_ss": residual_ss,
        "residual_sd": math.sqrt(residual_ss / (len(response) - len(coefficients))),
        "r_squared": 1 - residual_ss / total_ss,
    }


def run(data):
    design, response, references = read_nist(data)
    methods = {}
    for method in (normal_equations, householder_qr):
        try:
            result = compare(references, metrics(design, response, method(design, response)))
            methods[method.__name__] = {"execution": "completed", **result}
        except (ValueError, ArithmeticError) as error:
            methods[method.__name__] = {"execution": "failed", "reason": str(error), "comparisons": {}}
    return {"source": SOURCE, "sha256": EXPECTED_SHA256,
            "environment": {"python": platform.python_version(), "system": platform.system(),
                            "arch": platform.machine(), "dependencies": "Python standard library"},
            "model": {"observations": len(response), "predictors": len(design[0])-1,
                      "intercept": True, "all_rows": True, "residual_dof": len(response)-len(design[0])},
            "methods": methods}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="original NIST Longley.dat downloaded from the pinned URL")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = run(args.data.read_bytes())
    if args.out:
        args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    for name, method in result["methods"].items():
        missed = [key for key, row in method["comparisons"].items() if row["status"] != "match"]
        matched = len(method["comparisons"]) - len(missed)
        print(f"{name}: {method['execution']} | {matched}/{len(method['comparisons'])} match | misses={missed}")
        if method["execution"] == "failed":
            print(method["reason"])
    return int(any(method["execution"] == "failed" for method in result["methods"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
