import json
import math
from pathlib import Path
import subprocess
import sys
from itertools import permutations

import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skill"))
sys.path.insert(0,str(ROOT/"examples"))
from triage import run, cue, bm25
from demo import compare

def case():
    return json.loads((ROOT/"skill/sample.json").read_text(encoding="utf8"))


def vote(decision):
    return dict(field="abstract",decision=decision,criterion="topic",quote="document retrieval",
                reason="Recorded test decision")


def test_demo():
    result=run(case())
    assert result["top_k"]==["a","b"] and result["excluded"]==["c"]
    assert result["counts"]=={"keep":1,"review":1,"exclude":1}
    for row in result["rows"]:
        for g in row["cues"].values():
            for field,i,j,text in g.values():
                assert row["record"][field][i:j]==text
    assert result["review_queue"]==["b"]


def test_raw_span_and_boundaries():
    assert cue("核心质量估算问题","质量估算")
    assert not cue("inadequate","QE")
    assert not cue("QEAPE","QE")
    assert cue("qe-1","QE").span()==(0,2)
    assert cue("Document \n Retrieval","document retrieval").group()=="Document \n Retrieval"


def test_missing_doi_is_not_fatal():
    data=case()
    assert run(data)["rows"][0]["decision"]=="keep"
    data["records"][0].update(doi="doi: malformed")
    assert run(data)["rows"][0]["flags"]==["check_doi"]


def test_alias_conflict_and_raw_count():
    data=case()
    a=data["records"][0]
    a.update(doi="10.1234/Foo",votes=[vote("keep")])
    alias=dict(a,id="x",doi="https://doi.org/10.1234/foo",votes=[vote("exclude")],source="card-x")
    data["records"].append(alias)
    result=run(data)
    assert result["alias_count"]==1 and result["input_count"]==4
    assert result["representative_count"]==3
    assert result["rows"][-1]["alias_of"]=="a"
    assert result["rows"][-1]["record"]["source"]=="card-x"
    assert result["rows"][0]["flags"]==["conflicting_votes"]
    assert result["rows"][0]["vote_sources"]==["a","x"]
    assert result["rows"][0]["decision"]=="review"


@pytest.mark.parametrize("patch",[{"version":"v2"},{"title":"ALT"},{"doi":"10.1234/bar"},
                                  {"abstract":"Our entry  tests document retrieval on a benchmark."}])
def test_possible_version_must_not_merge(patch):
    data=case()
    a=data["records"][0]
    a.update(doi="10.1234/Foo")
    data["records"].append(dict(a,id="x",**patch))
    result=run(data)
    assert result["alias_count"]==0
    assert all("possible_version_or_collision" in result["rows"][i]["flags"] for i in [0,3])


def test_no_quote_no_exclusion():
    data=case()
    data["records"][0]["votes"]=[dict(vote("exclude"),quote="made-up word")]
    out=run(data)["rows"][0]
    assert out["decision"]=="review"
    assert out["flags"]==["invalid_vote_evidence"]


def test_override():
    data=case()
    data["records"][0]["votes"]=[vote("exclude")]
    assert run(data)["excluded"]==["a","c"]
    data["records"][0].update(title="Survey of public collections",votes=[vote("keep")])
    assert "rule_vote_conflict" in run(data)["rows"][0]["flags"]


def test_ties_and_shuffling():
    data=case()
    a=data["records"][0]
    rows=[dict(a,id=i,title="candidate "+i) for i in "xyz"]
    for permutation in permutations(rows):
        data["records"]=permutation
        result=run(data)
        assert result["top_k"]==["x","y"]
        assert result["boundary_tie"]==["x","y","z"]


def test_no_results_and_permissions():
    data=case()
    data["records"]=[]
    assert run(data)["status"]=="empty"
    data["source_gaps"]=["Subscription denied"]
    assert run(data)["status"]=="partial"


def test_duplicate_id():
    data=case()
    data["records"].append(data["records"][0])
    with pytest.raises(ValueError):
        run(data)


def test_bm25():
    table=[dict(id="x",counts=[4,{"a":1}]),dict(id="y",counts=[4,{}])]
    assert bm25(table,"counts")=={"x":round(math.log(2),8),"y":0}


def test_no_overwrite(tmp_path):
    out=tmp_path/"result.json"
    cmd=[sys.executable,ROOT/"skill/triage.py",ROOT/"skill/sample.json",out]
    subprocess.run(cmd,check=True)
    expected=out.read_bytes()
    assert subprocess.run(cmd).returncode==2 and out.read_bytes()==expected


def test_program_replay():
    snapshot=json.loads((ROOT/"examples/projection.json").read_text(encoding="utf8"))
    report=compare(snapshot)
    assert sum(r["n"] for r in report.values())==479
    assert sum(r["reference_n"] for r in report.values())==30
    for name,hits6,hits10 in [("title_counts",17,23),("both_counts",14,22),("expanded",19,22),("facets",21,28)]:
        assert sum(r["performance"][name]["hits_at_k"] for r in report.values())==hits6
        assert sum(r["performance"][name]["hits_at_10"] for r in report.values())==hits10
    assert report["2022"]["performance"]["title_counts"]["boundary_ties"][6]["hits_range"]==[5,5]
    assert report["2021"]["performance"]["facets"]["last_reference_position"]==16


def test_reference_is_held_out_of_ranking():
    snapshot=json.loads((ROOT/"examples/projection.json").read_text(encoding="utf8"))
    old=compare(snapshot)
    for y,data in snapshot.items():
        data["reference"]=[old[y]["queue"]["ranked"][-1]]
    new=compare(snapshot)
    assert all(old[y]["orders"]==new[y]["orders"] for y in snapshot)

