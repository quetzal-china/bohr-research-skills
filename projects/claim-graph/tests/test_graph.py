from pathlib import Path
import json
import sys
import random
import subprocess
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skill"))
sys.path.insert(0,str(ROOT/"examples"))
from graph import anchor, build, run, query
from demo import annotate, evaluate


@pytest.fixture
def packet():
    corpus=json.loads((ROOT/"examples/excerpts.json").read_text(encoding="utf8"))
    return corpus,annotate(corpus)


def test_physical_graph(packet):
    data,_=packet
    g=evaluate(data)["graph"]
    assert [len(g[k]) for k in ("nodes","claims","links")]==[22,19,3]
    assert g["integrity"]=="checked" and g["review"]==[]
    assert len(g["sources"][0]["authors"])==5
    assert len(g["sources"][1]["authors"])==5
    assert g["claims"]["wos-rate"]["qualifiers"][0]["source_id"]=="access"


def test_scoped_paths(packet):
    q=run(*packet)["queries"]
    assert len(q["shares"]["paths"])==1 and len(q["shares"]["claims"])==2
    assert q["leak"]["paths"]==[] and q["leak"]["links"]==[]
    assert all(x["source_id"]=="network" for x in q["leak"]["nodes"])
    assert q["without"]["context"][0]["role"]=="excluded"
    assert q["cited"]["context"][0]["role"]=="reported"
    assert q["limits"]["claims"]==[]


def test_cross_document_splice(packet):
    data,plan=packet
    plan["claims"][0]["to"]="access.wos"
    g=build(data,plan)
    assert g["integrity"]=="partial" and "sample-aps" not in g["claims"]
    assert len(g["claims"])==18


def test_no_sample_bridge(packet):
    data,plan=packet
    plan["links"][1]["decision"]="bridge"
    assert "different-frames" not in build(data,plan)["links"]


def test_same_doi_is_not_independent(packet):
    data,plan=packet
    data["sources"][1]["doi"]="https://doi.org/"+data["sources"][0]["doi"].upper()
    g=build(data,plan)
    assert "same-product" not in g["links"]


def test_not_transitive(packet):
    data,plan=packet
    plan["nodes"].append(dict(plan["nodes"][0],id="network.renamed",
                              kind="product",label="Web of Science"))
    plan["links"].append({"id":"other","from":"access.wos","to":"network.renamed",
                          "decision":"bridge","reason":"Controlled chain"})
    result=run(data,plan)
    assert "network.renamed" not in [n["id"] for n in result["queries"]["inputs"]["nodes"]]


def test_negation_deletion(packet):
    data,plan=packet
    p=data["sources"][0]["paragraphs"][2]
    p["text"]=p["text"].replace("are missing","are included")
    g=build(data,plan)
    assert "excluded" not in g["claims"] and g["integrity"]=="partial"


def test_wrong_context_origin(packet):
    data,plan=packet
    next(c for c in plan["claims"] if c["id"]=="wos-rate")["qualifiers"]=[plan["claims"][0]["evidence"]]
    assert "wos-rate" not in build(data,plan)["claims"]


def test_version_key():
    docs={"a":{"p":"test repeated test"}}
    e={"source_id":"a","paragraph_id":"p","quote":"test"}
    with pytest.raises(ValueError):
        anchor(docs,e)
    exact=anchor(docs,dict(e,start=14))
    assert exact["end"]==18
    with pytest.raises(ValueError):
        anchor({"a":{"p":"test repeated test!"}},exact)


@pytest.mark.parametrize("offset",[-1,0.0,False,1,200])
def test_index(offset):
    with pytest.raises(ValueError):
        anchor({"a":{"p":"中文摘要"}},{"source_id":"a","paragraph_id":"p","quote":"摘要","start":offset})


def test_unresolved_does_not_expand(packet):
    g=build(*packet)
    q=query(g,{"node":"network.none","question":"Which other mention?","expand":True})
    assert len(q["context"])==1 and q["links"][0]["decision"]=="unresolved"
    assert query(g,{"node":"library","question":"Unknown"})["status"]=="unknown_node"


def test_reordered_and_incremental(packet):
    data,plan=packet
    full=build(data,plan)
    early=build(dict(data,sources=data["sources"][:1]),plan)
    assert len(early["nodes"]) > 0 and len(early["nodes"])<len(full["nodes"])
    assert all(full["nodes"][k]==v for k,v in early["nodes"].items())
    assert all(full["claims"][k]==v for k,v in early["claims"].items())
    rng=random.Random(246)
    for section in ("nodes","claims","links"):
        rng.shuffle(plan[section])
    after=build(data,plan)
    assert full==after


def test_duplicate_ids_and_missing_material(packet):
    data,plan=packet
    plan["claims"].append(plan["claims"][0])
    with pytest.raises(ValueError):
        run(data,plan)
    assert build(data,dict(case_id=data["case_id"]))["integrity"]=="partial"


def test_empty_answer_and_duplicate_quote(packet):
    data,plan=packet
    plan["claims"][0]["evidence"]=dict(plan["claims"][0]["evidence"],quote="")
    graph=build(data,plan)
    assert "sample-aps" not in graph["claims"]
    assert query(graph,{"node":"network.aps","question":"not available"})["status"]=="not_established"


def test_minimal_cli(tmp_path):
    out=tmp_path/"sample.json"
    args=[sys.executable,ROOT/"skill/graph.py",ROOT/"skill/tiny.json",ROOT/"skill/annotations.json",out]
    subprocess.run(args,check=True)
    assert json.loads(out.read_text(encoding="utf8"))["queries"]["Q"]["status"]=="direct_records"
    content=out.read_bytes()
    assert subprocess.run(args).returncode!=0 and content==out.read_bytes()



def test_same_paragraph_id_does_not_share_text(packet):
    corpus,plan=packet
    sid="sec004/p[1]@0"
    corpus["sources"][0]["paragraphs"].append(dict(paragraph_id=sid,text="Another text"))
    g=build(corpus,plan)
    assert g["integrity"]=="checked"
    assert g["claims"]["wos-rate"]["qualifiers"][0]["quote"].startswith("We investigated")


def test_wrong_direction_is_unanswered(packet):
    graph=build(*packet)
    q=query(graph,dict(node="network.wos",question="reversed",direction="from",predicate="sample_from"))
    assert q["status"]=="not_established"


def test_qualifier_is_binding(packet):
    data,plan=packet
    marker=next(r for r in plan["claims"] if r["id"]=="wos-rate")["qualifiers"][0]
    marker["quote"]=marker["quote"].replace("2015","2011")
    assert "wos-rate" not in build(data,plan)["claims"]


def test_browser_demo_matches_current_annotations():
    from view import render
    assert (ROOT/"examples/inspect.html").read_text(encoding="utf8").strip()==render().strip()
