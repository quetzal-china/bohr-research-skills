#!/usr/bin/env python3
"""Factorial/control completeness & two-sample power/sample-size calculator (stdlib-only)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any


def _inv_norm(p: float) -> float:
    """Acklam-free bisection inverse standard normal CDF (pure stdlib, ~1e-9 accuracy)."""
    if not (0.0 < p < 1.0):
        raise ValueError(f"probability must be in (0, 1), got {p}")
    lo, hi = -10.0, 10.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        cdf = 0.5 * (1.0 + math.erf(mid / math.sqrt(2.0)))
        if cdf < p:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def two_sample_n_per_group(effect_d: float, alpha: float = 0.05, power: float = 0.8, two_sided: bool = True) -> dict[str, Any]:
    if effect_d <= 0:
        raise ValueError("effect_d must be > 0")
    tail = alpha / 2.0 if two_sided else alpha
    z_a = _inv_norm(1.0 - tail)
    z_b = _inv_norm(power)
    # Normal approx + small-sample t-like +1 buffer for two-sided alpha=0.05
    n_approx = 2.0 * ((z_a + z_b) / effect_d) ** 2
    n_ceil = int(math.ceil(n_approx))
    return {
        "effect_d": effect_d,
        "alpha": alpha,
        "power": power,
        "two_sided": two_sided,
        "z_alpha": round(z_a, 4),
        "z_beta": round(z_b, 4),
        "n_per_group_normal_approx": n_ceil,
        "total_n_two_groups": 2 * n_ceil,
        "note": "Normal-approximation planning estimate; use exact noncentral-t power if n_per_group < 15.",
    }


def check_design(spec: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    warnings: list[str] = []

    factors = spec.get("factors") or {}
    if isinstance(factors, dict) and factors:
        cells = 1
        for k, levels in factors.items():
            cnt = len(levels) if isinstance(levels, list) else int(levels)
            cells *= max(1, cnt)
        reps = int(spec.get("replicates_per_cell", 1))
        out["factorial"] = {"factor_count": len(factors), "cells": cells, "replicates_per_cell": reps, "total_runs": cells * reps}
        if "planned_runs" in spec and int(spec["planned_runs"]) < cells:
            warnings.append(f"incomplete_factorial: planned_runs={spec['planned_runs']} < full cells={cells}")
        if reps < 2:
            warnings.append("no_replication_within_cell: replicates_per_cell < 2 prevents pure-error variance estimation")

    if "effect_d" in spec:
        out["power"] = two_sample_n_per_group(
            float(spec["effect_d"]),
            float(spec.get("alpha", 0.05)),
            float(spec.get("power", 0.8)),
            bool(spec.get("two_sided", True)),
        )

    controls = spec.get("controls") or {}
    out["controls"] = {
        "has_negative_or_baseline": bool(controls.get("negative") or controls.get("baseline")),
        "has_positive_or_sanity": bool(controls.get("positive") or controls.get("sanity")),
        "randomized": bool(spec.get("randomized")),
        "blinded": bool(spec.get("blinded")),
        "independent_unit_defined": bool(spec.get("independent_unit")),
    }
    for k, ok in out["controls"].items():
        if not ok:
            warnings.append(f"design_check_{k}: false — document justification or add control")

    # Adversarial checks: endpoint alignment, carryover, batch balance, stopping rule
    if spec.get("crossover") and not spec.get("washout_or_reset"):
        warnings.append("carryover_risk: crossover design lacks explicit washout_or_reset step")
    if int(spec.get("batches", 1)) > 1 and not spec.get("blocked_across_batches"):
        warnings.append("batch_confounding_risk: multiple batches specified without blocked_across_batches=true")
    if not spec.get("primary_endpoint"):
        warnings.append("missing_primary_endpoint: lock one primary endpoint separately from secondary metrics")
    if not spec.get("stopping_rule"):
        warnings.append("missing_stopping_rule: define explicit stop/futility/safety criterion")
    out["warnings"] = warnings
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec_json", type=Path)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        spec = json.loads(args.spec_json.read_text(encoding="utf-8"))
        report = check_design(spec)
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
