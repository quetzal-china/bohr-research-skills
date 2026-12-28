#!/usr/bin/env python3
"""Constraint-graph bottleneck & critical-path analyzer for feasibility-check (stdlib-only)."""

from __future__ import annotations

import argparse
import json
import sys
from collections import deque
from pathlib import Path
from typing import Any


def analyze_plan(plan: dict[str, Any]) -> dict[str, Any]:
    tasks = plan.get("tasks") or []
    cap_time = plan.get("deadline")
    cap_budget = plan.get("budget_cap")

    by_id = {str(t["id"]): t for t in tasks if isinstance(t, dict) and "id" in t}
    indeg: dict[str, int] = {tid: 0 for tid in by_id}
    adj: dict[str, list[str]] = {tid: [] for tid in by_id}
    hard_blockers: list[dict[str, str]] = []
    mitigable_risks: list[dict[str, str]] = []

    for tid, t in by_id.items():
        for dep in t.get("depends_on") or []:
            d = str(dep)
            if d not in by_id:
                hard_blockers.append({"kind": "missing_dependency", "task": tid, "detail": f"depends on unknown task '{d}'"})
            else:
                adj[d].append(tid)
                indeg[tid] += 1

    # Kahn topological sort & longest (critical) path duration
    q = deque(tid for tid, deg in indeg.items() if deg == 0)
    earliest_start: dict[str, float] = {tid: float(t.get("earliest_start", 0.0)) for tid, t in by_id.items()}
    earliest_finish: dict[str, float] = {}
    order: list[str] = []
    while q:
        u = q.popleft()
        order.append(u)
        dur = float(by_id[u].get("duration", 0.0))
        ef = earliest_start[u] + dur
        earliest_finish[u] = ef
        for v in adj[u]:
            if ef > earliest_start[v]:
                earliest_start[v] = ef
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)

    if len(order) != len(by_id):
        hard_blockers.append({"kind": "cyclic_dependency", "task": "*", "detail": "task dependency graph contains a cycle"})
        critical_duration = None
    else:
        critical_duration = max(earliest_finish.values(), default=0.0)
        if cap_time is not None and critical_duration > float(cap_time):
            hard_blockers.append({
                "kind": "deadline_exceeded",
                "task": "*",
                "detail": f"critical path {critical_duration} > deadline {cap_time}",
            })

    # Exclusive-resource interval collisions (when explicit start/end given)
    by_res: dict[str, list[tuple[float, float, str]]] = {}
    for tid, t in by_id.items():
        res = t.get("resource")
        if res and "start" in t and "end" in t:
            by_res.setdefault(str(res), []).append((float(t["start"]), float(t["end"]), tid))
    for res, slots in by_res.items():
        slots.sort()
        for (s1, e1, t1), (s2, e2, t2) in zip(slots, slots[1:]):
            if s2 < e1:
                hard_blockers.append({
                    "kind": "resource_booking_collision",
                    "task": f"{t1},{t2}",
                    "detail": f"exclusive resource '{res}' overlaps [{s1},{e1}] vs [{s2},{e2}]",
                })

    # Cost accounting (missing quote NEVER treated as 0)
    total_cost = 0.0
    missing_quotes: list[str] = []
    for tid, t in by_id.items():
        if "cost" not in t or t["cost"] is None:
            missing_quotes.append(tid)
        else:
            total_cost += float(t["cost"])
    if missing_quotes:
        mitigable_risks.append({
            "kind": "missing_quote",
            "task": ",".join(missing_quotes),
            "detail": f"{len(missing_quotes)} task(s) lack price quotes — do NOT treat as 0",
        })
    if cap_budget is not None and total_cost > float(cap_budget):
        hard_blockers.append({
            "kind": "budget_exceeded",
            "task": "*",
            "detail": f"known cost {total_cost} > budget_cap {cap_budget}",
        })

    # Pending safety / approval gates
    for tid, t in by_id.items():
        if t.get("approval_status") in {"pending", "missing", "unapproved"}:
            mitigable_risks.append({
                "kind": "approval_pending",
                "task": tid,
                "detail": f"safety/ethics/equipment approval is {t.get('approval_status')}",
            })

    # Consumables / sample-size net-loss math check
    consumable_checks: list[dict[str, Any]] = []
    for item in plan.get("consumables") or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "consumable")
        samples = float(item.get("samples", 0))
        per_sample = float(item.get("per_sample", 0))
        loss_rate = float(item.get("loss_rate", 0.0))
        qc_units = float(item.get("qc_units", 0.0))
        stock = float(item.get("available_stock", 0.0))
        required = samples * per_sample * (1.0 + loss_rate) + qc_units
        shortfall = max(0.0, required - stock)
        consumable_checks.append({
            "name": name, "required": round(required, 4), "available_stock": stock,
            "shortfall": round(shortfall, 4), "unit": item.get("unit"),
        })
        if shortfall > 0:
            hard_blockers.append({
                "kind": "consumable_shortfall",
                "task": name,
                "detail": f"required {round(required, 4)} (incl. loss/QC) > available {stock} (shortfall {round(shortfall, 4)})",
            })

    # Fallback-plan completeness audit for hard blockers
    fallback_map = plan.get("fallbacks") or {}
    if hard_blockers and not fallback_map:
        mitigable_risks.append({
            "kind": "missing_fallback_plan",
            "task": "*",
            "detail": f"{len(hard_blockers)} hard blocker(s) identified without explicit fallback/remediation plan",
        })

    return {
        "plan_id": plan.get("id", "plan"),
        "task_count": len(by_id),
        "critical_path_duration": critical_duration,
        "deadline": cap_time,
        "known_cost": round(total_cost, 4),
        "budget_cap": cap_budget,
        "missing_quote_tasks": missing_quotes,
        "consumable_checks": consumable_checks,
        "feasible": len(hard_blockers) == 0,
        "hard_blockers": hard_blockers,
        "mitigable_risks": mitigable_risks,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec_json", type=Path, help="JSON with single plan or {'variants': [...]}")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        raw = json.loads(args.spec_json.read_text(encoding="utf-8"))
        if isinstance(raw.get("variants"), list):
            report = {"tradeoff": [analyze_plan(v) for v in raw["variants"]]}
        else:
            report = analyze_plan(raw)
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
