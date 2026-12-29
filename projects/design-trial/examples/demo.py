"""Run the locally frozen quadrature design and compare observations to an analytic oracle."""
from hashlib import sha256
from pathlib import Path
import argparse
import json
from math import cos, sin, tau, fsum, isfinite
from fractions import Fraction
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skill"))
from planner import evaluate

DIGEST = "5bdd6a3a93a18823942780c257183c6cf21884af13d86eae7adad9e552168549"


def load():
    raw = (ROOT / "examples/protocol.json").read_bytes().replace(b"\r\n", b"\n")
    if sha256(raw).hexdigest() != DIGEST:
        raise ValueError("Protocol changed, identify it as a new design")
    return json.loads(raw)


def design(p):
    lo, hi = p["low"], p["high"]
    a, b = p["primary"]
    panel = list(range(lo, hi + 1))
    extra = [i for i in range(p["extra_min"], p["extra_max"] + 1) if i not in (a,b)]
    alternatives = {**p["plans"], **{f"C{i}":[i] for i in extra if [i] not in p["plans"].values()}}
    tasks = {}
    for n in [a,b]+extra:
        flags = [str(k) for k in panel if (k % n == 0) != (k % b == 0)]
        tasks[str(n)] = dict(cost=n, duration=n, slots=[p["slot"]], flags=flags,
                             role="reference" if n==b else "check" if n==a else "extra",
                             basis="protocol.json, gold and fixed_unit")
    return dict(must_detect=[str(k) for k in panel if not k%b],
                other=[str(k) for k in panel if k%b], steps=tasks,
                required_roles=["reference","check"], cost_unit="fresh evaluations",
                time_unit="serial evaluation slots", parallel_policy="serial",
                source=p["id"], budget=p["cap"],
                plans={key:[str(a),str(b)]+list(map(str,values)) for key,values in alternatives.items()})


def trial(ns, k, phase=0, tol=1e-10):
    # Direct pointwise measurements, no use of the divisibility oracle.
    means = [fsum(cos(tau*k*j/n+phase) for j in range(n))/n for n in ns]
    truth = (sin(tau*k+phase)-sin(phase))/(tau*k) if k else cos(phase)
    if not all(isfinite(m) for m in means+[truth]):
        raise ArithmeticError("invalid measurement")
    refer = max(means)-min(means)>tol
    wrong = abs(means[1]-truth)>tol
    return dict(k=k, phase=phase, means=means, truth=truth, wrong=wrong,
                refer=refer, missed=wrong and not refer)


def reuse_sensitivity(contract):
    """Post-hoc change of contract. Count distinct abscissae when caching is free."""
    costs={}
    for plan,ids in contract["plans"].items():
        grids=list(map(int,ids))
        costs[plan]=len({Fraction(i,n) for n in grids for i in range(n)})
    cases=[]
    for row in evaluate(contract)["plans"]:
        label=row["plan"]
        if costs[label]<=contract["budget"]:
            cases.append((len(row["missed"]),len(row["other_flags"]),costs[label],label))
    return dict(costs=costs, preferred=min(cases), notes="Post-hoc. Evaluation slots only, free cache.")


def run():
    p=load()
    spec=design(p)
    plan=evaluate(spec)
    results={}
    for option in plan["plans"]:
        label=option["plan"]
        if option["reasons"]:
            continue
        ns=list(map(int,spec["plans"][label]))
        controls=[trial(ns,k) for k in p["controls"]]
        if any(abs(m-1)>p["tolerance"] for m in controls[0]["means"]) or any(
                abs(m)>p["tolerance"] for m in controls[1]["means"]) or not controls[2]["wrong"]:
            raise ArithmeticError("Check constant, non-alias and positive alias controls")
        runs=[]
        for phi in p["phases"]:
            observed=[trial(ns,k,phi,p["tolerance"]) for k in range(p["low"],p["high"]+1)]
            missed=sorted(str(x["k"]) for x in observed if x["missed"])
            other=sorted(str(x["k"]) for x in observed if x["refer"] and not x["wrong"])
            if (missed,other)!=(option["missed"],option["other_flags"]):
                raise ArithmeticError("Disagreement with derivation")
            runs.extend(observed)
        stress=[trial(ns,k) for k in p["outside"]]
        results[label]=dict(controls=controls,runs=runs,stress=stress,
                            evaluations=sum(ns)*(len(controls)+len(runs)+len(stress)))
    return dict(protocol_sha256=DIGEST, contract=spec, design=plan, observed=results, sensitivity=reuse_sensitivity(spec))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path)
    opts=parser.parse_args()
    result=run()
    plan=result["design"]
    print("Selected",plan["selected"],"feasible",plan["feasible"],"of",len(plan["plans"]))
    for choice in plan["plans"]:
        if choice["plan"] in ("A","B",plan["selected"]):
            print(choice["plan"],choice["cost"],"missed",choice["missed"],"other referrals",choice["other_flags"])
    print("Total validation evaluations",sum(r["evaluations"] for r in result["observed"].values()))
    print("Outside misses", [r["k"] for r in result["observed"][plan["selected"]]["stress"] if r["missed"]])
    print("Post-hoc free-cache sensitivity", result["sensitivity"]["preferred"])
    if opts.out:
        with opts.out.open("x",encoding="utf8") as f:
            json.dump(result,f,indent=2)


if __name__=="__main__":
    main()

