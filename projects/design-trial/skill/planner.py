"""Audit all enumerated designs under a serial booking and a finite test panel."""
import argparse
import json
from pathlib import Path


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def integer(x, low=0):
    return type(x) is int and x >= low


def names(xs):
    require(isinstance(xs, list) and all(isinstance(x, str) and x.strip() for x in xs)
            and len(xs) == len(set(xs)), "Expected a non-repeated list of identifiers")
    return set(xs)


def evaluate(spec):
    severe = names(spec["must_detect"])
    benign = names(spec["other"])
    require(severe and not severe & benign, "Define disjoint risks and other cases")
    cap = spec["budget"]
    require(integer(cap), "Use integer units for budget")
    for k in ("time_unit", "cost_unit", "source", "parallel_policy"):
        require(isinstance(spec[k], str) and spec[k].strip(), k)
    require(spec["parallel_policy"] == "serial", "Only fixed-order serial work supported")
    required = names(spec["required_roles"])
    require(required, "At least one control or required step role")
    steps = spec["steps"]
    for sid, s in steps.items():
        require(isinstance(sid, str) and sid.strip() and isinstance(s["basis"], str)
                and s["basis"].strip(), "Missing identity or basis")
        require(integer(s["cost"]) and integer(s["duration"], 1), sid)
        require(names(s["flags"]) <= severe | benign, "Unknown panel case")
        require(isinstance(s["role"], str) and s["role"].strip(), sid)
        for start, end in s["slots"]:
            require(integer(start) and integer(end) and end > start, sid)
    require(spec["plans"], "Supply at least one design")
    out = []
    for label, ids in sorted(spec["plans"].items()):
        require(isinstance(label, str) and label.strip() and names(ids) <= steps.keys(),
                "Unknown or duplicated step")
        cost = sum(steps[i]["cost"] for i in ids)
        flags = set().union(*(steps[i]["flags"] for i in ids))
        missing = required - {steps[i]["role"] for i in ids}
        problems = []
        if cost > cap:
            problems.append("budget")
        if missing:
            problems.append("missing_roles")
        agenda = []
        clock = 0
        for sid in ids:
            task = steps[sid]
            span = task["duration"]
            begin = min((max(clock, lo) for lo, hi in task["slots"]
                         if max(clock, lo) + span <= hi), default=None)
            if begin is None:
                problems.append("no_slot:" + sid)
                break
            clock = begin + span
            agenda.append(dict(step=sid, start=begin, end=clock, basis=task["basis"]))
        out.append(dict(plan=label, schedule=agenda, missing=sorted(missing),
                        cost=cost, remaining=cap-cost, reasons=problems,
                        missed=sorted(severe-flags), other_flags=sorted(benign & flags)))
    valid = [o for o in out if not o["reasons"]]
    best = min(valid, key=lambda o: (len(o["missed"]),len(o["other_flags"]),
                                     o["cost"],o["plan"]), default=None)
    return dict(source=spec["source"], time_unit=spec["time_unit"], cost_unit=spec["cost_unit"],
                plans=out, feasible=len(valid), selected=best["plan"] if best else None,
                residual_risks=best["missed"] if best else None,
                scope="Conditional on the supplied step flags and slots. No live booking or safety approval.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("contract", type=Path)
    p.add_argument("result", type=Path)
    opts = p.parse_args()
    try:
        report = evaluate(json.loads(opts.contract.read_text(encoding="utf-8-sig")))
        with opts.result.open("x", encoding="utf8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
    except (KeyError, TypeError, ValueError, OSError) as e:
        p.error(str(e))
    print("Selected", report["selected"], "with", report["feasible"], "feasible plans")


if __name__ == "__main__":
    main()

