"""Feasibility cross-checks against a versioned, finite resource contract."""
import argparse
import json
import hashlib
from pathlib import Path
from schedule import integer, solve

DIMENSIONS = ("hypothesis", "controls", "resources", "time_cost", "parameters", "risks", "clearance")


def review(plan, contract, limit):
    blockers, open_points, evidence = [], [], {}
    result = dict(version=plan.get("version"), checks=evidence, blockers=blockers, open_points=open_points)
    if not plan.get("version") or not plan.get("locator"):
        open_points.append("plan version or locator missing")
    result["locator"] = plan.get("locator")
    result["contract_locator"] = contract.get("locator")
    if not result["contract_locator"]:
        open_points.append("contract locator missing")
    for dim in DIMENSIONS:
        entry = plan.get("checks", {}).get(dim) or {}
        evidence[dim] = entry
        if not entry.get("locator") or not entry.get("reason"):
            open_points.append(dim + ": source or reason missing")
        if entry.get("state") == "blocked":
            blockers.append(dim + ": declared conflict")
        elif entry.get("state") not in ("verified", "not_applicable"):
            open_points.append(dim + ": verification pending")

    for key, domain in contract.get("domains", {}).items():
        if not isinstance(domain, list) or not domain:
            open_points.append(f"domain {key} absent or empty")
            continue
        value = plan.get("parameters", {}).get(key)
        if value is None:
            open_points.append("missing parameter: "+key)
        elif not any(type(value) == type(x) and value == x for x in domain):
            blockers.append(f"{key}={value} outside {domain}")
    result["parameters"] = plan.get("parameters", {})
    if not contract.get("domains"):
        open_points.append("verify parameter bounds separately")

    steps = plan.get("steps") or []
    needed = contract.get("mandatory")
    if not needed:
        open_points.append("required control/validation list missing")
    for key in (needed or []):
        if not any(s.get("id") == key for s in steps):
            open_points.append("missing required step: "+key)
    for key,requirements in contract.get("obligations", {}).items():
        record = next((s for s in steps if s["id"] == key), None)
        if record is None:
            open_points.append("obligation missing: "+key)
            continue
        if not set(requirements.get("after", [])) <= set(record.get("after", [])):
            blockers.append(key + ": required direct dependencies missing")
        if "duration" in requirements and record.get("duration") != requirements["duration"]:
            blockers.append(key + ": duration differs from contract")
        if "allowed" in requirements and sorted(record.get("uses",[])) not in [sorted(option) for option in requirements["allowed"]]:
            blockers.append(key + ": resource assignment not in contract")
    if not steps:
        open_points.append("no steps")
    for s in steps:
        if not s.get("locator"):
            open_points.append(f"{s.get('id')}: absent step locator")

    resources = contract.get("resources", {})
    calendar, rates = {}, {}
    for name in sorted({r for s in steps for r in s.get("uses", [])}):
        rec = resources.get(name) or {}
        if not rec.get("locator"):
            open_points.append(f"{name}: availability or price source missing")
        if rec.get("windows") is None:
            open_points.append(f"{name}: booking unknown")
        else:
            calendar[name] = rec["windows"]
        if rec.get("rate") is None:
            open_points.append(f"{name}: price unknown")
        else:
            rates[name] = integer(rec["rate"])
    stock = contract.get("stock")
    demand = plan.get("demand")
    if not isinstance(demand, dict):
        open_points.append("quantities not specified")
    else:
        for k,v in demand.items():
            if not stock or stock.get(k) is None:
                open_points.append(f"{k}: stock unverified")
            elif integer(v) > integer(stock[k]):
                blockers.append(f"{k}: need {v}, have {stock[k]}")
    result["demand"] = demand

    try:
        lines = {s["id"]: integer(s["duration"],1)*sum(rates[u] for u in s["uses"]) for s in steps}
        if len(lines) != len(steps) or not steps:
            raise ValueError("missing or duplicated step")
        amount = integer(plan["fixed_cost"]) + sum(lines.values())
        result["cost"] = dict(usage=lines,fixed=plan["fixed_cost"],total=amount,budget=contract.get("budget"))
        if amount > integer(contract["budget"]):
            blockers.append(f"budget exceeded by {amount-contract['budget']}")
    except (ValueError, KeyError, TypeError):
        open_points.append("cannot verify total cost")
    try:
        schedule = solve(steps,calendar,contract["deadline"],limit)
        if schedule["status"] == "infeasible":
            blockers.append("no schedule within booked windows and deadline")
        elif schedule["status"] == "unresolved":
            open_points.append("search truncated, no decision")
        else:
            schedule["reservations"] = [dict(step=s["id"],uses=s["uses"],begin=schedule["starts"][s["id"]],
                end=schedule["starts"][s["id"]]+s["duration"],locator=s.get("locator")) for s in steps]
        result["schedule"] = schedule
    except (ValueError, KeyError, TypeError) as err:
        open_points.append(f"schedule unverified: {err}")
    result["verdict"] = "blocked" if blockers else "unresolved" if open_points else "passes_model"
    return result


def compare(data,limit=20000):
    plans,contract=data["plans"],data["contract"]
    if not plans or len({p.get("version") for p in plans}) != len(plans):
        raise ValueError("Supply at least one plan with distinct versions")
    rows=[]
    for p in plans:
        try:
            rows.append(review(p,contract,limit))
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            rows.append({"version":p.get("version"),"verdict":"unresolved","open_points":[str(exc)]})
    return dict(case_id=data["case_id"], reviews=rows,
                candidates=[r["version"] for r in rows if r["verdict"]=="passes_model"],
                scope="Discrete model only. Validate task equivalence, evidence and all required approvals separately.")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case",type=Path)
    parser.add_argument("out",type=Path)
    parser.add_argument("--nodes",type=int,default=20000)
    args=parser.parse_args()
    raw=args.case.read_bytes()
    result=compare(json.loads(raw.decode("utf-8-sig")),args.nodes)
    result["input_sha256"]=hashlib.sha256(raw).hexdigest()
    args.out.parent.mkdir(exist_ok=True,parents=True)
    with args.out.open("x",encoding="utf8") as out:
        json.dump(result,out,indent=2,ensure_ascii=False)
    print("versions",len(result["reviews"]),"pass the stated model",result["candidates"])

