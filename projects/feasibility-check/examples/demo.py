"""Separate exact scheduling benchmark and constructed quadrature planning exercise."""
import argparse
from collections import Counter
from decimal import Decimal as D, localcontext
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"skill"))
from schedule import solve, verify
from audit import compare


def ft06():
    raw=(HERE/"ft06.txt").read_text(encoding="utf8").strip().splitlines()
    rows=[list(map(int,line.split())) for line in raw]
    assert len(rows)==6 and all(len(row)==12 for row in rows)
    steps=[]
    loads=Counter()
    for i,row in enumerate(rows):
        for j,(resource,duration) in enumerate(zip(row[::2],row[1::2])):
            key=str(resource)
            loads[key]+=duration
            steps.append(dict(id=f"{i}-{j}",duration=duration,uses=[key],after=[f"{i}-{j-1}"] if j else []))
    windows={key:[[0,55]] for key in loads}
    lower=max(max(loads.values()),max(sum(row[1::2]) for row in rows))
    cases={str(t):solve(steps,windows,t) for t in (54,55)}
    assert lower==47 and cases["54"]["status"]=="infeasible"
    assert verify(steps,windows,55,cases["55"]["starts"])
    assert cases["55"]["finish"]==55
    return dict(lower_bound=lower,loads=dict(loads),cases=cases)


def midpoint(n):
    with localcontext() as ctx:
        ctx.prec=40
        return sum(D(16*n)/(4*n*n+(2*j+1)**2) for j in range(n))


def quadrature():
    # Source: DLMF 3.12.1. Use only the explicit leading digits.
    pi=D("3.14159265358979323846")
    results={}
    for n in (512,1024,2048):
        estimate=midpoint(n)
        results[str(n)]=dict(estimate=str(estimate),error_vs_reference=str(abs(estimate-pi)),
                             truncation_bound=str(D(1)/(3*n*n)))
    return results


def plans():
    contract=dict(locator="CONTRACT.md #Bookings",budget=14,deadline=9,
        mandatory=["prepare","control","run","verify"],
        domains={"n":[1024],"control_n":[512]},
        obligations={
            "prepare":dict(duration=2,allowed=[["primary"]]),
            "run":dict(duration=4,after=["prepare"],allowed=[["primary"]]),
            "control":dict(duration=2,after=["prepare"],allowed=[["primary"],["spare"],["cloud"]]),
            "verify":dict(duration=2,after=["control","run"],allowed=[["review"]])
        },
        resources={name:dict(rate=rate,windows=[span],locator="CONTRACT.md #Bookings "+name)
            for name,rate,span in [("primary",1,[0,7]),("cloud",5,[2,4]),("spare",2,[2,4]),("review",1,[6,9])]})
    checks={k:dict(reason=reason,locator="CONTRACT.md #"+label,state=state)
        for k,label,reason,state in [
            ("hypothesis","Target","Vary n. Compare absolute error and conservative bound.","verified"),
            ("controls","Target","Retain 512 and check both against the same pi reference.","verified"),
            ("resources","Bookings","Published exercise uses equal compute semantics on all named slots.","verified"),
            ("time_cost","Bookings","Every occupied unit is charged. Check fixed fee and reviewer.","verified"),
            ("parameters","Target","Use the finite n grid and the bound 1/(3 n²).","verified"),
            ("risks","Exceptions","Missing verification or bound breach stops release.","verified"),
            ("clearance","Exceptions","Public mathematical constants only. Local computations, no study participants.","not_applicable")]}
    versions=[]
    for v,station in [("A","primary"),("B","cloud"),("C","spare")]:
        steps=[]
        for key,res,dur,after in [("prepare","primary",2,[]),("control",station,2,["prepare"]),
                                   ("run","primary",4,["prepare"]),("verify","review",2,["control","run"])]:
            steps.append(dict(id=key,uses=[res],duration=dur,after=after,locator=f"CONTRACT.md #Plans {v} {key}"))
        versions.append(dict(version=v,locator="CONTRACT.md #Plans "+v,parameters={"n":1024,"control_n":512},
            fixed_cost=2,demand={},checks=checks,steps=steps))
    return dict(case_id="midpoint-review",contract=contract,plans=versions)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,help="New directory to retain all evidence")
    args=parser.parse_args()
    proof=ft06()
    experiment=plans()
    report=compare(experiment)
    data=quadrature()
    assert report["candidates"]==["C"]
    assert D(data['512']['error_vs_reference'])<D('1e-6')<D(data['512']['truncation_bound'])
    assert D(data['1024']['truncation_bound'])<D('1e-6')
    print("FT06 lower bound",proof["lower_bound"],"54",proof["cases"]["54"]["status"],"witness",proof["cases"]["55"]["finish"])
    for row in report["reviews"]:
        print(row["version"],row["verdict"],"cost",row["cost"]["total"],row["schedule"].get("starts"),row["blockers"])
    print("1024 subintervals",data["1024"])
    if args.out:
        args.out.mkdir(parents=True,exist_ok=False)
        for name,obj in [("benchmark",proof),("plans",experiment),("review",report),("numerical",data)]:
            (args.out/(name+".json")).write_text(json.dumps(obj,indent=2),encoding="utf8")


if __name__=="__main__":
    main()

