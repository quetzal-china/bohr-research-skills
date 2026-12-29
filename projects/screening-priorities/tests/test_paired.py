from pathlib import Path
import sys
import json
from math import isclose

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"examples"))
from paired import exact_p, swap_p, wilson, membership_rho, describe


def test_sparse_discordances_and_clusters():
    assert exact_p(5,0)==exact_p(0,5)==.0625
    assert exact_p(0,0)==1
    assert exact_p(4,1)==.375
    assert swap_p([3,2])==.5
    assert swap_p([0,0])==1


def test_wilson_endpoints():
    low,high=wilson(9,9)
    assert .7008<low<.701 and isclose(high,1)
    assert isclose(wilson(0,9)[0],0,abs_tol=1e-15)


def test_spearman_midranks():
    assert membership_rho({"r":1,"s":1},{"r"}) is None
    assert membership_rho({"r":3,"s":3,"t":0,"u":0},{"r","s"})==1
    assert membership_rho({"r":3,"s":3,"t":0,"u":0},{"t","u"})==-1


def test_paired_sensitivity():
    data=json.loads((ROOT/"examples/projection.json").read_text(encoding="utf8"))
    out=describe(data)
    assert out["earlier_years_at_10"]=={
        "both":14,"facets_only":5,"expanded_only":0,"neither":2,
        "exact_two_sided":.0625,"swap_years_two_sided":.5}
    for k,facets,expanded in [(3,6,6),(6,12,11),(10,19,14),(15,20,18),(20,21,18)]:
        for name,expected in [("facets",facets),("expanded",expanded)]:
            assert sum(out["annual"][y]["methods"][name]["budgets"][k]["hits"]
                       for y in ("2021","2022"))==expected
    assert sum(len(out["annual"][y]["inspect"]) for y in ("2021","2022"))==14

