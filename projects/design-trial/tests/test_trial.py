import json
from pathlib import Path
from math import lcm
from itertools import product
from random import Random
import subprocess
import sys
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"examples"))
from demo import run, trial, evaluate, load, design


@pytest.fixture
def sample():
    return json.loads((ROOT/"skill/sample.json").read_text(encoding="utf8"))


def test_tradeoff_and_slots(sample):
    d=evaluate(sample)
    assert d["selected"]=="v3"
    assert d["plans"][0]["missed"]==["rounding"]
    assert d["plans"][1]["reasons"]==["budget","no_slot:full"]
    assert d["plans"][2]["schedule"][-1]["end"]==8


def test_no_budget(sample):
    sample["budget"]=0
    assert evaluate(sample)["selected"] is None


def test_missing_reference(sample):
    sample["plans"]={"incomplete":["split"]}
    assert evaluate(sample)["plans"][0]["reasons"]==["missing_roles"]


def test_unknown_basis(sample):
    sample["steps"]["cal"]["basis"]=" "
    with pytest.raises(ValueError):evaluate(sample)


def test_unknown_risk(sample):
    sample["steps"]["cal"]["flags"]=["unknown"]
    with pytest.raises(ValueError):evaluate(sample)


@pytest.mark.parametrize("invalid",[True,-1,3.3,"2"])
def test_integer_only(sample,invalid):
    sample["steps"]["cal"]["cost"]=invalid
    with pytest.raises(ValueError):evaluate(sample)


def test_empty_slot(sample):
    sample["steps"]["split"]["slots"]=[]
    assert evaluate(sample)["selected"]=="v1"


def test_alternative_slots(sample):
    sample["steps"]["split"]["slots"]=[[21,40],[2,7],[0,3]]
    assert evaluate(sample)["plans"][2]["schedule"][-1]["end"]==7


def test_enumeration(sample):
    rng=Random(24001)
    sample["plans"]={"only":["cal","split"]}
    for _ in range(300):
        starts=[]
        for key in ("cal","split"):
            step=sample["steps"][key]
            step["slots"]=[]
            possible=set()
            for _ in range(3):
                a,b=sorted(rng.sample(range(15),2))
                step["slots"].append([a,b])
                possible.update(range(a,b-step["duration"]+1))
            starts.append(possible)
        sched=[v for v in product(*starts) if v[0]+2<=v[1]]
        report=evaluate(sample)
        assert report["feasible"]==int(bool(sched))
        if sched:
            assert tuple(x["start"] for x in report["plans"][0]["schedule"])==min(sched)


def test_oracle_lcm():
    d=run()
    assert d["design"]["selected"]=="C20"
    assert sum(r["evaluations"] for r in d["observed"].values())==85320
    for option in d["design"]["plans"]:
        step=lcm(*map(int,d["contract"]["plans"][option["plan"]]))
        assert set(map(int,option["missed"]))==set(range(step,65,step))


def test_independent_replay():
    p=load()
    options=design(p)
    plans=evaluate(options)
    brute=[]
    for label,ns in options["plans"].items():
        ns=list(map(int,ns))
        if sum(ns)>48:continue
        exact=[trial(ns,k) for k in range(1,65)]
        brute.append((sum(s["missed"] for s in exact),
                      sum(s["refer"] and not s["wrong"] for s in exact),sum(ns),label))
    assert min(brute)==(0,6,44,plans["selected"])


def test_outside_counterexample():
    assert trial([8,16,20],80)["missed"]


def test_serial_only(sample):
    sample["parallel_policy"]="free"
    with pytest.raises(ValueError):evaluate(sample)


def test_duplicate_step(sample):
    sample["plans"]["v4"]=["cal","cal"]
    with pytest.raises(ValueError):evaluate(sample)


def test_preserves_output(tmp_path):
    out=tmp_path/"result.json"
    cmd=[sys.executable,ROOT/"skill/planner.py",ROOT/"skill/sample.json",out]
    subprocess.run(cmd,check=True)
    old=out.read_bytes()
    assert subprocess.run(cmd,capture_output=True).returncode!=0
    assert out.read_bytes()==old



def test_in_band_two_tone_counterexample():
    # Each mode is in range, but the frozen family explicitly allows a single mode only.
    from math import cos, fsum, tau
    ns=[8,16,20]
    values=[fsum(cos(tau*16*j/n)+cos(tau*20*j/n) for j in range(n))/n for n in ns]
    assert all(abs(x-1)<1e-10 for x in values)
    assert max(values)-min(values)<1e-10


def test_new_budget_sensitivity():
    spec=design(load())
    for n in range(24,49):
        spec["budget"]=n
        actual=evaluate(spec)
        assert actual["selected"]
        selected=next(r for r in actual["plans"] if r["plan"]==actual["selected"])
        assert selected["cost"]<=n
        # First grid with LCM > 64 is 9. Two base grids cost 24.
        assert (not selected["missed"])==(n>=33)


def test_free_cache_changes_preferred_plan():
    from math import gcd
    from demo import reuse_sensitivity
    spec=design(load())
    result=reuse_sensitivity(spec)
    assert result["preferred"]==(0,5,40,"C28")
    for label,ids in spec["plans"].items():
        m=int(ids[-1])
        assert result["costs"][label]==16+m-gcd(16,m)
    for phase in (0,0.37):
        panel=[trial([8,16,28],k,phase) for k in range(1,65)]
        assert sum(r["missed"] for r in panel)==0
        assert sum(r["refer"] and not r["wrong"] for r in panel)==5
