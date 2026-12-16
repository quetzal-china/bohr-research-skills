from itertools import product
from pathlib import Path
from random import Random
import sys
import json
import subprocess

import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"skill"),str(ROOT/"examples")]
from schedule import solve, verify
from demo import plans, ft06, quadrature
from audit import compare


def brute(steps,calendar,end):
    # Independent integer time-grid enumeration, no model parsing or internal verifier.
    choices=[]
    for s in steps:
        available=[t for t in range(s["release"],end+1-s["duration"])
                   if all(any(a<=t and t+s["duration"]<=b for a,b in calendar[u]) for u in s["uses"])]
        choices.append(available)
    for start in product(*choices):
        if any(start[int(k)]+steps[int(k)]["duration"]>start[i] for i,s in enumerate(steps) for k in s["after"]):
            continue
        ticks=[(k,t) for i,s in enumerate(steps) for k in s["uses"] for t in range(start[i],start[i]+s["duration"])]
        if len(ticks)==len(set(ticks)):
            return True
    return False


def test_differential():
    rng=Random(1826)
    positives=0
    for _ in range(300):
        h=rng.randint(4,7)
        slots={"X":[[0,h]],"Y":[[0,2],[3,h]]}
        steps=[dict(id=str(i),after=[str(j) for j in range(i) if rng.random()<.2],
                    uses=rng.choice([["X"],["Y"],["X","Y"],[]]),release=rng.randrange(2),
                    duration=rng.randint(1,2)) for i in range(4)]
        expected=brute(steps,slots,h)
        report=solve(steps,slots,h)
        assert report["status"]==("witness" if expected else "infeasible")
        positives+=expected
    assert 30<positives<270


def test_public_bound():
    proof=ft06()
    assert proof["lower_bound"]==47
    assert proof["cases"]["54"]["status"]=="infeasible"
    assert proof["cases"]["55"]["finish"]==55
    assert len(proof["cases"]["55"]["starts"])==36


def test_calendar_half_open_and_no_preemption():
    steps=[dict(id="a",after=[],uses=["X"],duration=3)]
    assert solve(steps,{"X":[[0,2],[2,3]]},3)["status"]=="witness"
    assert solve(steps,{"X":[[0,2],[3,4]]},4)["status"]=="infeasible"
    assert not verify(steps,{"X":[[0,3]]},3,{"a":1})


def test_real_error_and_required_bound_differ():
    from decimal import Decimal
    q=quadrature()
    assert Decimal(q["512"]["error_vs_reference"])<Decimal("1e-6")<Decimal(q["512"]["truncation_bound"])
    assert Decimal(q["1024"]["truncation_bound"])<Decimal("1e-6")


def test_same_objective():
    a,b,c=compare(plans())["reviews"]
    assert a["blockers"]==["no schedule within booked windows and deadline"]
    assert b["schedule"]["finish"]==8
    assert b["blockers"]==["budget exceeded by 6"]
    assert c["verdict"]=="passes_model" and c["cost"]["total"]==14
    assert c["schedule"]["starts"]["verify"]==6


def test_truncation_is_unknown():
    t=compare(plans(),0)
    assert t["reviews"][0]["verdict"]=="unresolved"
    assert t["reviews"][1]["verdict"]=="blocked"
    assert t["candidates"]==[]


@pytest.mark.parametrize("key",["locator","rate","windows"])
def test_missing_resource_detail(key):
    case=plans()
    del case["contract"]["resources"]["spare"][key]
    assert compare(case)["reviews"][2]["verdict"]=="unresolved"


def test_contradictions_and_missing_gate():
    p=plans()
    s=p["plans"][2]
    s["checks"]["clearance"]["state"]="unknown"
    assert compare(p)["reviews"][2]["verdict"]=="unresolved"
    s["checks"]["clearance"]["state"]="blocked"
    assert compare(p)["reviews"][2]["verdict"]=="blocked"


def test_domain_check():
    p=plans()
    p["plans"][2]["parameters"]["n"]=512
    r=compare(p)["reviews"][2]
    assert r["verdict"]=="blocked" and "outside" in r["blockers"][0]


def test_missing_validation():
    p=plans()
    p["plans"][2]["steps"].pop()
    r=compare(p)["reviews"][2]
    assert r["verdict"]=="unresolved" and r["open_points"]


def test_changed_dependencies_and_shrunken_estimate():
    p=plans()
    p["plans"][2]["steps"][-1].update(after=[],duration=1)
    r=compare(p)["reviews"][2]
    assert r["verdict"]=="blocked" and len(r["blockers"])==2


def test_stock():
    p=plans()
    p["plans"][2]["demand"]={"credit":4}
    assert compare(p)["reviews"][2]["verdict"]=="unresolved"
    p["contract"]["stock"]={"credit":3}
    assert compare(p)["reviews"][2]["verdict"]=="blocked"


def test_cycle():
    p=plans()
    p["plans"][2]["steps"][0]["after"]=["verify"]
    assert compare(p)["reviews"][2]["schedule"]["status"]=="infeasible"


def test_version_and_output_immutability(tmp_path):
    data=plans()
    src=tmp_path/"case.json"
    out=tmp_path/"out.json"
    src.write_text(json.dumps(data),encoding="utf8")
    cmd=[sys.executable,ROOT/"skill/audit.py",src,out]
    subprocess.run(cmd,check=True)
    before=out.read_bytes()
    assert json.loads(before)["candidates"]==["C"]
    assert subprocess.run(cmd,capture_output=True).returncode!=0
    assert out.read_bytes()==before
    data["plans"][0]["version"]="C"
    with pytest.raises(ValueError):
        compare(data)



def test_overlapping_slots_do_not_inflate_capacity():
    steps=[dict(id=str(i),uses=["X"],duration=2,after=[]) for i in range(3)]
    found=solve(steps,{"X":[[0,4],[3,5]]},5)
    assert found["witness_shortage"]=={"resource":"X","need":6,"usable_upper_bound":5}
    assert found["nodes"]==0
