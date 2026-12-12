"""Audit a sourced, finite experiment grid with conservative response bounds."""

import argparse
from collections import Counter
from copy import deepcopy
from itertools import product
import json
import math
from pathlib import Path


SCOPES = {"statistical_design", "benign_numerical", "software_performance"}


def need(condition, message):
    if not condition:
        raise ValueError(message)


def num(value):
    need(type(value) in (int, float) and math.isfinite(value), "expected finite number")
    return value


def sourced(item):
    for key in ("source", "unit"):
        need(isinstance(item[key], str) and item[key].strip(), f"missing {key}")


def solve(spec):
    case_id = spec["case_id"]
    need(isinstance(case_id, str) and case_id.strip(), "missing case_id")
    if spec.get("scope") not in SCOPES:
        return {"case_id": case_id, "status": "out_of_scope", "recommendation": None}
    spec = deepcopy(spec)
    axes, resources, metrics = (spec[key] for key in ("axes", "resources", "metrics"))
    need(bool(axes and resources and metrics), "axes, resources and metrics required")
    need(len(axes) <= 12, "too many axes")
    objective = spec["primary_metric"]
    need(objective in metrics, "primary metric missing from metrics")
    for axis in axes.values():
        sourced(axis)
        values = [num(value) for value in axis["values"]]
        need(bool(values) and len(set(values)) == len(values), "empty or duplicate axis")
    combinations = math.prod(len(axis["values"]) for axis in axes.values())
    need(combinations <= 3000, "finite grid exceeds 3000 settings")
    for definition in resources.values():
        sourced(definition)
        need(num(definition["max"]) >= 0, "resource limit must be nonnegative")
    for definition in metrics.values():
        sourced(definition)
        need(definition["direction"] in ("min", "max"), "invalid metric direction")
        need(bool(definition["method"].strip()), "response measurement method required")
        if "threshold" in definition:
            num(definition["threshold"])
    forbidden = spec.get("forbidden", [])
    for rule in forbidden:
        need(bool(rule["source"].strip() and rule["reason"].strip()), "unsourced rule")
        match = rule["match"]
        need(bool(match), "empty forbidden rule")
        for key, value in match.items():
            need(key in axes and num(value) in axes[key]["values"], "invalid forbidden setting")

    observed = {}
    candidate_ids = set()
    for row in spec["candidates"]:
        need(set(row["parameters"]) == set(axes), "candidate parameters mismatch")
        setting = tuple(num(row["parameters"][key]) for key in axes)
        need(all(value in axis["values"] for value, axis in zip(setting, axes.values())),
             "candidate outside grid")
        need(setting not in observed, "duplicate candidate setting")
        need(bool(row["id"].strip() and row["source"].strip()), "candidate ID and source required")
        need(row["id"] not in candidate_ids, "duplicate candidate ID")
        candidate_ids.add(row["id"])
        observed[setting] = row

    audit = []
    for setting in product(*(axis["values"] for axis in axes.values())):
        params = dict(zip(axes, setting))
        reasons = [rule["reason"] for rule in forbidden if
                   all(params[key] == value for key, value in rule["match"].items())]
        row = observed.get(setting)
        result = {"parameters": params, "state": "forbidden", "reasons": reasons}
        if row:
            result.update(id=row["id"], source=row["source"])
        if not reasons:
            if row is None:
                result.update(state="missing", reasons=["no sourced candidate at this setting"])
            else:
                result.update(assess(row, resources, metrics))
        audit.append(result)

    feasible = [row for row in audit if row["state"] == "feasible"]
    feasible.sort(key=lambda row: (row["loss"][objective], row["id"]))
    # Sort by sum of ranks would introduce preferences. Use exact dominance instead.
    # Scan the smallest first objective and prune candidates dominated by the frontier.
    objectives = [objective, *(key for key in metrics if key != objective)]
    objectives.extend(f"resource:{key}" for key in resources)
    frontier = []
    for row in sorted(feasible, key=lambda x: tuple(x["loss"][k] for k in objectives)):
        values = tuple(row["loss"][key] for key in objectives)
        if not any(all(a <= b for a, b in zip(previous, values)) and previous != values
                   for previous, _ in frontier):
            frontier.append((values, row["id"]))
    counts = Counter(row["state"] for row in audit)
    incomplete = counts["missing"] > 0
    status = ("partial" if incomplete else
              "complete" if feasible else "no_feasible")
    frontier_ids = {identifier for _, identifier in frontier}
    winner = next((row for row in feasible if row["id"] in frontier_ids), None)
    return {
        "case_id": case_id, "status": status, "scope": spec["scope"],
        "counts": dict(counts), "grid_size": combinations, "primary_metric": objective,
        "axes": axes, "resources": resources, "metrics": metrics,
        "forbidden_rules": forbidden, "recommendation": winner,
        "pareto_ids": [identifier for _, identifier in frontier],
        "primary_ties": [row["id"] for row in feasible
                         if row["loss"][objective] == winner["loss"][objective]] if winner else [],
        "selection_basis": "minimize conservative primary loss among Pareto candidates; break remaining ties by ID",
        "stopping_rule": "finite grid exhausted" if not incomplete else "resolve missing inputs before claiming full-grid optimum",
        "audit": audit,
    }


def assess(row, resources, metrics):
    raw_resources = row.get("resources", {})
    raw_metrics = row.get("responses", {})
    need(not (set(raw_resources) - set(resources)), "undeclared resource")
    need(not (set(raw_metrics) - set(metrics)), "undeclared metric")
    reasons, missing, loss = [], [], {}
    for key, definition in resources.items():
        value = raw_resources.get(key)
        if value is None:
            missing.append(f"resource:{key}")
            continue
        need(num(value) >= 0, "negative resource estimate")
        loss[f"resource:{key}"] = value
        if value > definition["max"]:
            reasons.append(f"{key} {value} exceeds {definition['max']} {definition['unit']}")
    for key, definition in metrics.items():
        datum = raw_metrics.get(key)
        if datum is None:
            missing.append(f"response:{key}")
            continue
        low, high = (num(value) for value in datum["interval"])
        estimate = num(datum["estimate"])
        need(low <= estimate <= high, "response estimate outside its interval")
        need(bool(datum["source"].strip()) and datum["basis"] in
             ("computed", "observed", "predicted"), "response provenance missing")
        minimizes = definition["direction"] == "min"
        conservative = high if minimizes else low
        loss[key] = conservative if minimizes else -conservative
        threshold = definition.get("threshold")
        if threshold is not None and loss[key] > (threshold if minimizes else -threshold):
            reasons.append(f"{key} conservative bound {conservative} misses threshold {threshold}")
    return {
        "state": "rejected" if reasons else "missing" if missing else "feasible",
        "reasons": reasons, "missing": missing, "resources": raw_resources,
        "responses": raw_metrics, "loss": loss,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        result = solve(json.loads(args.spec.read_text(encoding="utf-8")))
        args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False,
                                          allow_nan=False) + "\n", encoding="utf-8")
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        parser.exit(2, f"invalid input or output path: {exc}\n")


if __name__ == "__main__":
    main()
