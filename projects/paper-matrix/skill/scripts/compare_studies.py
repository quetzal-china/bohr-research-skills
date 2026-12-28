#!/usr/bin/env python3
"""Cross-study comparability & contradiction detector for paper-matrix (stdlib-only).

Separates non-comparable condition mismatches (task/metric/unit/split/baseline/budget)
from potential genuine scientific contradictions among comparable studies.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

COMPARE_AXES = ("task", "metric", "unit", "dataset", "split", "baseline", "budget")


def _norm(val: Any) -> str:
    return str(val).strip().lower() if val not in (None, "") else ""


def compare_studies(rows: list[dict[str, Any]]) -> dict[str, Any]:
    pairs: list[dict[str, Any]] = []
    counts = {"comparable_consistent": 0, "potential_genuine_contradiction": 0, "incomparable_condition_mismatch": 0, "insufficient_metadata": 0}

    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            a, b = rows[i], rows[j]
            aid = str(a.get("id") or a.get("source_document_id") or f"row_{i}")
            bid = str(b.get("id") or b.get("source_document_id") or f"row_{j}")
            mismatches: dict[str, list[str]] = {}
            missing_axes: list[str] = []
            for axis in COMPARE_AXES:
                va, vb = _norm(a.get(axis)), _norm(b.get(axis))
                if va and vb:
                    if va != vb:
                        mismatches[axis] = [str(a.get(axis)), str(b.get(axis))]
                elif va != vb:
                    missing_axes.append(axis)

            da = _norm(a.get("direction") or a.get("outcome_direction"))
            db = _norm(b.get("direction") or b.get("outcome_direction"))
            opposite = bool(da and db and {da, db} in ({"positive", "negative"}, {"better", "worse"}, {"increase", "decrease"}, {"supports", "refutes"}))

            if mismatches:
                verdict = "incomparable_condition_mismatch"
            elif missing_axes:
                verdict = "insufficient_metadata"
            elif opposite:
                verdict = "potential_genuine_contradiction"
            else:
                verdict = "comparable_consistent"
            counts[verdict] += 1
            pairs.append({
                "a": aid,
                "b": bid,
                "verdict": verdict,
                "axis_mismatches": mismatches,
                "axes_missing_one_side": missing_axes,
                "opposite_direction": opposite,
            })

    return {
        "study_rows": len(rows),
        "pair_count": len(pairs),
        "summary": counts,
        "pairs": pairs,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("matrix_json", type=Path, help="JSON list of study rows or {'rows': [...]}")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        raw = json.loads(args.matrix_json.read_text(encoding="utf-8"))
        rows = raw.get("rows") if isinstance(raw, dict) else raw
        if not isinstance(rows, list):
            raise ValueError("Input JSON must be a list of study rows or {'rows': [...]}")
        report = compare_studies(rows)
    except Exception as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1
    rendered = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered + "\n", encoding="utf-8")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
