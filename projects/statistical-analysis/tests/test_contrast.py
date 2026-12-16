import json
import math
from fractions import Fraction
from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest
from scipy import stats, integrate
from scipy.optimize import brentq

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skill"))
from contrast import analyse, load, exact_sensitivity

DEMO=ROOT/"examples"
BASE=json.loads((DEMO/"plan.json").read_text())
PLAN=json.loads((ROOT/"skill/plan.json").read_text())


def raw(id, method="old", value="3", **kwargs):
    return dict(unit_id=id,method=method,value=value,**kwargs)


@pytest.fixture(scope="module")
def study():
    rows,_ = load(DEMO/"warpbreaks.csv")
    return rows, analyse(rows,BASE)


def t_tail(x, nu):
    # Independent Student integral after changing variables to an angle.
    constant = math.gamma((nu+1)/2)/(math.sqrt(math.pi)*math.gamma(nu/2))
    angle = math.atan(abs(x)/math.sqrt(nu))
    return 2*constant*integrate.quad(lambda a:math.cos(a)**(nu-1),angle,math.pi/2,epsabs=1e-13)[0]


def test_all_nine_contrasts_by_rational_moments_and_quadrature(study):
    rows,out=study
    samples={w+g:[int(r["breaks"]) for r in rows if (r["wool"],r["tension"])==(w,g)]
             for w in "AB" for g in "LMH"}
    assert len(samples)==6 and all(len(x)==9 for x in samples.values())
    means={k:Fraction(sum(x),9) for k,x in samples.items()}
    vars_of_mean={k:Fraction(9*sum(v*v for v in x)-sum(x)**2,9**2*8) for k,x in samples.items()}
    specs=[]
    for pair in ("ML","HL","HM"):
        j,k=pair
        specs.extend([{"A"+j:1,"A"+k:-1},{"B"+j:1,"B"+k:-1},
                      {"B"+j:1,"B"+k:-1,"A"+j:-1,"A"+k:1}])
    for obs,weights in zip(out["results"],specs,strict=True):
        expected=sum(w*means[key] for key,w in weights.items())
        var=sum(vars_of_mean[k] for k in weights)
        df=8*var**2/sum(vars_of_mean[k]**2 for k in weights)
        p=t_tail(expected/math.sqrt(var),float(df))
        assert obs["estimate"]==pytest.approx(float(expected))
        assert obs["df"]==pytest.approx(float(df))
        assert obs["p"]==pytest.approx(p,abs=1e-11)
        assert obs["p_adjusted"]==pytest.approx(min(1,p*9),abs=1e-10)
        for label,m in [("marginal_ci",1),("simultaneous_ci",9)]:
            q=brentq(lambda x:t_tail(x,float(df))-.05/m,0,100)
            assert obs[label]==pytest.approx([float(expected)+s*q*math.sqrt(var) for s in (-1,1)],abs=1e-8)
        lo,hi=obs["simultaneous_ci"]
        assert (lo>0 or hi<0)==obs["reject_adjusted"]
        if obs["type"]=="difference":
            a,b=weights
            alt=stats.ttest_ind(samples[a],samples[b],equal_var=False)
            assert obs["p"]==pytest.approx(alt.pvalue)
            assert obs["df"]==pytest.approx(alt.df)
            assert obs["simultaneous_ci"]==pytest.approx(list(alt.confidence_interval(1-.05/9)))
    assert sum(r["p"]<.05 for r in out["results"])==5
    assert not any(r["reject_adjusted"] for r in out["results"])


def test_label_enumeration(study):
    result=study[1]["results"][0]["exchangeability_sensitivity"]
    assert result["assignments"]==48620 and result["extreme"]==430
    assert exact_sensitivity([1,2],[4,5])["p"]==pytest.approx(2/6)
    assert exact_sensitivity([2]*10,[5]*10)["reason"]=="enumeration_budget"


def test_duplicate_conflict_and_extreme():
    items=[raw(str(i),value=z) for i,z in enumerate((1,1,1,1,70))]
    items+=[raw("0",value=1),raw("x"),raw("x","new"),raw("y",value="NA"),raw("z",value="-")]
    data=analyse(items,PLAN)
    assert data["counts"]==dict(used=5,duplicate=1,conflicting_id=2,missing_value=1,invalid_numeric=1)
    desc=data["summary"][0]
    assert desc["outside_ids"]==["4"] and desc["mean"]==14.8
    assert data["status"]=="partial"
    assert data["results"][0]["reason"]=="empty_cell"


def test_missing_cell_keeps_planned_family(study):
    rows=[r for r in study[0] if r["wool"]!="A" or r["tension"]!="L"]
    data=analyse(rows,dict(BASE,exchangeability_check=False))
    assert data["family_size"]==9
    assert sum("reason" in r for r in data["results"])==4
    assert data["results"][4]["p_adjusted"]==study[1]["results"][4]["p_adjusted"]


def test_unit_checks():
    data=analyse([raw("y",u="mm"),raw("z",u="cm"),raw("x","other",u="mm"),raw("",u="mm")],
                 dict(PLAN,unit_field="u"))
    assert data["counts"]==dict(used=1,check_unit=1,unmapped_level=1,missing_id=1)


@pytest.mark.parametrize("bad",["NaN","3__2","inf","-inf","1e500","3 mm"])
def test_not_numeric(bad):
    assert analyse([raw("i",value=bad)],PLAN)["counts"]=={"invalid_numeric":1}


@pytest.mark.parametrize("patch",[{"unit":""},{"design":"paired"},{"levels":["old","old"]},{"alpha":1},{"id":"method"}])
def test_plan_contract(patch):
    with pytest.raises(ValueError):
        analyse([raw("x")],dict(PLAN,**patch))


def test_constant_does_not_invent_inference():
    rows=[raw("a"),raw("b"),raw("c","new","4"),raw("d","new","4")]
    r=analyse(rows,PLAN)["results"][0]
    assert r["estimate"]==1 and "reason" in r and "p" not in r


def test_sql_and_csv(tmp_path):
    csv_rows,_=load(ROOT/"skill/example.csv")
    db=tmp_path/"a.sqlite"
    conn=sqlite3.connect(db)
    conn.execute("CREATE TABLE measures (unit_id TEXT,method TEXT,value REAL)")
    conn.executemany("INSERT INTO measures VALUES (:unit_id,:method,:value)",csv_rows)
    conn.commit()
    conn.close()
    original=db.read_bytes()
    rows,info=load(db,"measures")
    assert info["schema"][-1]["type"]=="REAL"
    assert analyse(rows,PLAN)["results"]==analyse(csv_rows,PLAN)["results"]
    with pytest.raises(ValueError): load(db,"missing")
    with pytest.raises(ValueError): load(db,"measures; SELECT 1")
    assert db.read_bytes()==original
    with pytest.raises(sqlite3.OperationalError):
        load(tmp_path/"absent.db","measures")
    assert not (tmp_path/"absent.db").exists()


def test_cli(tmp_path):
    out=tmp_path/"results.json"
    cmd=[sys.executable,ROOT/"skill/contrast.py",ROOT/"skill/example.csv",ROOT/"skill/plan.json",out]
    subprocess.run(cmd,check=True)
    body=json.loads(out.read_text(encoding="utf8"))
    assert body["results"][0]["estimate"]==1 and body["family_size"]==1
    assert body["results"][0]["marginal_ci"]==body["results"][0]["simultaneous_ci"]
    assert subprocess.run(cmd,capture_output=True).returncode!=0


def test_csv_bad_shape(tmp_path):
    p=tmp_path/"bad.csv"
    for s in ("a,a\n1,2\n","a,b\n1,2,3\n"):
        p.write_text(s)
        with pytest.raises(ValueError):
            load(p)



def test_browser_data_tracks_source(study):
    import re
    html=(DEMO/"intervals.html").read_text(encoding="utf8")
    saved=json.loads(re.search(r'<script type="application/json" id="study">(.+?)</script>',html)[1])
    assert saved["rows"]==study[1]["rows"]
    for entry,row in zip(saved["results"],study[1]["results"],strict=True):
        assert entry["terms"]==row["terms"]
        for k in ("t","df","estimate","p","p_adjusted","marginal_ci","simultaneous_ci"):
            assert entry[k]==pytest.approx(row[k],abs=1e-8)
