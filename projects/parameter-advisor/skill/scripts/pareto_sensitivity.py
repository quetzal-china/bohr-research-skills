#!/usr/bin/env python3
"""Deterministic Pareto frontier, safety-margin, budget-tier & extrapolation analyzer for parameter-advisor (stdlib-only)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


def _is_feasible(cand: dict[str, Any], constraints: dict[str, dict[str, float]]) -> tuple[bool, list[str], dict[str, float]]:
    violations: list[str] = []
    margins: dict[str, float] = {}
    for field, rule in constraints.items():
        val = cand.get(field)
        if not isinstance(val, (int, float)):
            continue
        # Use conservative uncertainty bounds if provided
        lo_val = float(cand.get(f"{field}_low", cand.get(f"{field}_ci_low", val)))
        hi_val = float(cand.get(f"{field}_high", cand.get(f"{field}_ci_high", val)))
        c_min = rule.get("min")
        c_max = rule.get("max")
        span = (c_max - c_min) if (c_min is not None and c_max is not None and c_max > c_min) else max(abs(c_max or c_min or 1.0), 1.0)
        if c_min is not None:
            margin_lo = (lo_val - float(c_min)) / span
            margins[f"{field}_min_margin"] = round(margin_lo, 4)
            if lo_val < float(c_min) - 1e-12:
                violations.append(f"{field} conservative low {lo_val} < min {c_min}")
        if c_max is not None:
            margin_hi = (float(c_max) - hi_val) / span
            margins[f"{field}_max_margin"] = round(margin_hi, 4)
            if hi_val > float(c_max) + 1e-12:
                violations.append(f"{field} conservative high {hi_val} > max {c_max}")
    return len(violations) == 0, violations, margins


def _dominates(a: dict[str, Any], b: dict[str, Any], objectives: dict[str, str]) -> bool:
    better_or_eq = True
    strictly_better = False
    for obj, sense in objectives.items():
        va, vb = a.get(obj), b.get(obj)
        if not isinstance(va, (int, float)) or not isinstance(vb, (int, float)):
            return False
        if sense.lower() == "min":
            if va > vb + 1e-12:
                better_or_eq = False
                break
            if va < vb - 1e-12:
                strictly_better = True
        else:
            if va < vb - 1e-12:
                better_or_eq = False
                break
            if va > vb + 1e-12:
                strictly_better = True
    return better_or_eq and strictly_better


def analyze(payload: dict[str, Any]) -> dict[str, Any]:
    candidates = [c for c in (payload.get("candidates") or []) if isinstance(c, dict)]
    objectives: dict[str, str] = payload.get("objectives") or {}
    constraints: dict[str, dict[str, float]] = payload.get("constraints") or {}
    soft_constraints: dict[str, dict[str, float]] = payload.get("soft_constraints") or {}
    observed_bounds: dict[str, list[float]] = payload.get("observed_domain") or {}
    budget_field = str(payload.get("budget_field") or "cost")
    budget_max = constraints.get(budget_field, {}).get("max")

    feasible: list[dict[str, Any]] = []
    infeasible: list[dict[str, Any]] = []
    tight_margin_ids: list[str] = []
    extrapolation_ids: list[str] = []
    soft_penalties: dict[str, list[str]] = {}
    unit_or_oom_alerts: list[str] = []
    warnings: list[str] = []

    # Check mixed unit labels or >=50x order-of-magnitude jumps across candidates
    unit_sets: dict[str, set[str]] = {}
    for c in candidates:
        u_map = c.get("units")
        if isinstance(u_map, dict):
            for k, u in u_map.items():
                if isinstance(u, str) and u.strip():
                    unit_sets.setdefault(k, set()).add(u.strip())
    for k, us in sorted(unit_sets.items()):
        if len(us) > 1:
            unit_or_oom_alerts.append(f"mixed_units_for_{k}: {sorted(us)}")

    for idx, c in enumerate(candidates):
        cid = str(c.get("id") or f"C{idx + 1}")
        ok, viols, margins = _is_feasible(c, constraints)
        # Soft constraints do NOT disqualify feasibility, only record advisory penalties
        if soft_constraints:
            s_ok, s_viols, _ = _is_feasible(c, soft_constraints)
            if not s_ok:
                soft_penalties[cid] = s_viols
        # Order-of-magnitude trap vs hard constraint scale (>=50x above max or <=0.02x below positive min)
        for field, rule in constraints.items():
            val = c.get(field)
            if isinstance(val, (int, float)) and val > 0:
                c_max = rule.get("max")
                c_min = rule.get("min")
                if isinstance(c_max, (int, float)) and c_max > 0 and val >= 50.0 * c_max:
                    unit_or_oom_alerts.append(f"{cid}.{field}={val} is >=50x constraint max {c_max} (possible unit mismatch)")
                if isinstance(c_min, (int, float)) and c_min > 0 and val <= 0.02 * c_min:
                    unit_or_oom_alerts.append(f"{cid}.{field}={val} is <=0.02x constraint min {c_min} (possible unit mismatch)")
        extrap_fields: list[str] = []
        for pf, bounds in observed_bounds.items():
            pv = c.get(pf)
            if isinstance(pv, (int, float)) and isinstance(bounds, list) and len(bounds) == 2:
                if pv < bounds[0] or pv > bounds[1]:
                    extrap_fields.append(f"{pf}={pv} outside [{bounds[0]}, {bounds[1]}]")
        if extrap_fields or c.get("provisional") is True:
            extrapolation_ids.append(cid)

        rec = {"id": cid, "feasible": ok, "violations": viols, "margins": margins, "extrapolation_flags": extrap_fields, "raw": c}
        if ok:
            if margins and min(margins.values()) < 0.10:
                tight_margin_ids.append(cid)
            feasible.append(rec)
        else:
            infeasible.append(rec)

    # Compute Pareto non-dominated frontier over feasible candidates
    pareto_ids: list[str] = []
    dominated_by: dict[str, list[str]] = {}
    if objectives and feasible:
        for a in feasible:
            doms = [b["id"] for b in feasible if b["id"] != a["id"] and _dominates(b["raw"], a["raw"], objectives)]
            if not doms:
                pareto_ids.append(a["id"])
            else:
                dominated_by[a["id"]] = doms[:5]

    # Budget-tier sensitivity (100%, 85%, 70% of budget_max)
    budget_tiers: list[dict[str, Any]] = []
    if isinstance(budget_max, (int, float)) and budget_max > 0 and objectives:
        primary_obj = next(iter(objectives.keys()))
        primary_sense = objectives[primary_obj].lower()
        for frac in (1.0, 0.85, 0.70):
            cap = float(budget_max) * frac
            pool = [x for x in feasible if isinstance(x["raw"].get(budget_field), (int, float)) and float(x["raw"][budget_field]) <= cap + 1e-12]
            if pool:
                best = min(pool, key=lambda x: x["raw"][primary_obj]) if primary_sense == "min" else max(pool, key=lambda x: x["raw"][primary_obj])
                budget_tiers.append({"tier_frac": frac, "budget_cap": round(cap, 4), "best_id": best["id"], primary_obj: best["raw"][primary_obj]})
            else:
                budget_tiers.append({"tier_frac": frac, "budget_cap": round(cap, 4), "best_id": None})

    if tight_margin_ids:
        warnings.append(f"tight_safety_margins (<10%): {tight_margin_ids[:8]} — verify sensitivity to measurement noise")
    if extrapolation_ids:
        warnings.append(f"extrapolation_or_provisional_candidates: {extrapolation_ids[:8]} — do not treat as verified measurements")
    if unit_or_oom_alerts:
        warnings.append(f"unit_or_oom_traps: {unit_or_oom_alerts[:8]}")
    if soft_penalties:
        warnings.append(f"soft_constraint_penalties: {len(soft_penalties)} candidate(s) missed soft targets")
    if not feasible:
        warnings.append("no_feasible_candidates: report infeasibility and minimum constraint relaxation path")

    return {
        "status": "ok" if not warnings else "warn",
        "summary": {
            "total_candidates": len(candidates),
            "feasible_count": len(feasible),
            "infeasible_count": len(infeasible),
            "pareto_count": len(pareto_ids),
            "tight_margin_count": len(tight_margin_ids),
            "extrapolation_count": len(extrapolation_ids),
            "soft_penalty_count": len(soft_penalties),
            "unit_or_oom_alerts": len(unit_or_oom_alerts),
        },
        "pareto_frontier_ids": pareto_ids,
        "dominated_by": dominated_by,
        "budget_sensitivity": budget_tiers,
        "soft_penalties": soft_penalties,
        "unit_or_oom_alerts": unit_or_oom_alerts,
        "infeasible_reasons": [{"id": x["id"], "violations": x["violations"]} for x in infeasible[:20]],
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="JSON candidate grid with objectives & constraints")
    parser.add_argument("--out", type=Path, default=None, help="Optional JSON output report path")
    args = parser.parse_args(argv)
    payload = json.loads(args.input.read_text(encoding="utf-8"))
    report = analyze(payload)
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
