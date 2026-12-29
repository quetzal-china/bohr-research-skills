"""Run the same-scope comparison; no arguments or network required."""
from pathlib import Path
import argparse
import json
import sys
from source import fetch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "skill"))
from graph import run

# Reader annotations on the identified source segments. Query results are derived during replay.
def annotate(data):
    paragraphs = {s["source_id"]: s["paragraphs"] for s in data["sources"]}
    plan = dict(case_id=data["case_id"], nodes=[], claims=[], links=[], queries=[])

    def cite(sid, i):
        p = paragraphs[sid][i]
        return dict(source_id=sid, paragraph_id=p["paragraph_id"], quote=p["text"])

    def node(key, label, kind, *indices):
        plan["nodes"].append(dict(id=key,kind=kind,label=label,
            mentions=[cite(key.split(".")[0],i) for i in indices]))

    def connect(key, left, relation, right, i, condition, role="direct"):
        plan["claims"].append({"id":key, "from":left,"predicate":relation,"to":right,
            "evidence":cite(left.split(".")[0],i),"condition":condition,"role":role})

    def align(key, a, b, decision, why):
        plan["links"].append({"id":key,"from":a,"to":b,"decision":decision,"reason":why})

    node("network.frame","co-authorships and citations","frame",0,1)
    node("network.cs","Computer Science","sample",3)
    node("network.size","978,821 papers","count",3)
    node("network.none","SCOPUS","product",2)
    node("network.mode","network paradigm","method",4)
    for code, name in [("aps","American Physical Society"),("wos","Web of Science"),
                       ("dblp","DBLP"),("pub","PubMed"),("cora","Cora"),("ax","arXiv")]:
        node("network."+code, name, "product", 0)
        connect("sample-"+code,"network.frame","data_source","network."+code,0,
                "Co-authorship and citation network construction; not an exhaustive census")
    connect("excluded","network.frame","data_source","network.none",2,"Explicitly absent from the study","excluded")
    connect("date","network.cs","sample_from","network.wos",3,"Computer Science through late 2014")
    connect("n","network.cs","size","network.size",3,"Papers in the stated Computer Science sample")
    connect("fit","network.wos","applicable","network.mode",4,"Author recommendation, no causal link","hypothesis")

    node("access.frame","journal-based publications","frame",2)
    node("access.wos","Web of Science","product",0,2,3)
    node("access.dim","Dimensions","product",2,3)
    node("access.none","Scopus","product",1)
    node("access.wos_frame","WoS publications","sample",3,2)
    node("access.dim_frame","Dimensions publications","sample",3,2)
    node("access.rate","43.4%","proportion",3)
    node("access.other","46.6%","proportion",3)
    node("access.local","smaller national journals","mechanism",4)
    node("access.type","document types","mechanism",5)
    node("access.oa","OA publications","measure",3,5)
    for code in ["wos","dim"]:
        connect("input-"+code,"access.frame","data_source","access."+code,2,
                "2015–2019 journal publications with first-author country affiliation")
        connect("access-frame-"+code,"access."+code+"_frame","sample_from","access."+code,2,
                "Journal-based 2015–19 publications with affiliation data")
    connect("comparison","access.wos","lower_coverage_than","access.none",1,
            "Attributed to Mongeon and Paul-Hus [13]","reported")
    connect("wos-rate","access.wos_frame","oa_share","access.rate",3,
            "2015–2019 affiliation subset, Fig 1, WoS")
    connect("dim-rate","access.dim_frame","oa_share","access.other",3,
            "2015–2019 affiliation subset, Fig 1, Dimensions")
    for claim in plan["claims"]:
        if claim["predicate"]=="oa_share":
            claim["qualifiers"]=[cite("access",2)]
    connect("candidate","access.local","may_explain","access.oa",4,
            "Possible explanation for a higher proportion","hypothesis")
    connect("open","access.type","may_explain","access.oa",5,
            "Effect of publication types not established","uncertain")
    align("same-product","network.wos","access.wos","bridge",
          "Both explicitly expand WoS to Web of Science. Product identity only.")
    align("different-frames","network.cs","access.wos_frame","separate",
          "Subject and date differ; second frame requires country affiliation.")
    align("possible-alias","network.none","access.none","unresolved",
          "Case variation only; one exclusion and one secondary reference. Do not infer use.")
    plan["queries"]=[
        dict(id="inputs",node="network.wos",direction="to",predicate="data_source",expand=True,
             question="Which independent research frames used Web of Science?"),
        dict(id="shares",node="network.wos",direction="to",predicate="sample_from",follow="oa_share",expand=True,
             question="Which paper here actually reports a WoS open access share?"),
        dict(id="without",node="network.none",predicate="data_source",
             question="Was SCOPUS a data source in the network study?"),
        dict(id="cited",node="access.none",question="What is the basis of the Scopus comparison?"),
        dict(id="limits",node="access.oa",predicate="may_explain",
             question="Does this graph establish a cause of the OA difference?"),
        dict(id="leak",node="network.wos",direction="to",predicate="sample_from",follow="oa_share",source_id="network",expand=True,
             question="Does the earlier network study itself give the 43.4% share?")]
    return plan


def evaluate(corpus):
    plan=annotate(corpus)
    report=run(corpus,plan)
    g,q=report["graph"],report["queries"]
    assert not g["review"]
    assert {e["id"] for e in q["inputs"]["claims"]}=={"sample-wos","input-wos"}
    assert [[edge["id"] for edge in path] for path in q["shares"]["paths"]]==[["access-frame-wos","wos-rate"]]
    assert not q["leak"]["paths"]
    assert q["without"]["context"][0]["role"]=="excluded"
    assert q["cited"]["context"][0]["role"]=="reported"
    assert {e["role"] for e in q["limits"]["context"]}=={"uncertain","hypothesis"}
    assert not any(q[k]["claims"] for k in ["without","cited","limits"])
    assert q["leak"]["status"]=="not_established"
    # Same source material and the same candidate set for the two readouts.
    products={k for k,n in g["nodes"].items() if n["kind"]=="product"}
    direct={e["to"] for e in g["claims"].values() if e["role"]=="direct" and e["predicate"]=="data_source"}
    mentions={k for k in products if any(g["nodes"][k]["label"] in p["text"]
        for doc in corpus["sources"] if doc["source_id"]==g["nodes"][k]["source_id"] for p in doc["paragraphs"])}
    assert len(mentions)==10 and mentions-direct=={"network.none","access.none"}
    print("Product mentions:",len(mentions),"reader-annotated direct sources:",len(direct))
    frames={e["from"]:e["to"] for e in g["claims"].values() if e["predicate"]=="sample_from"}
    rates=[e for e in g["claims"].values() if e["predicate"]=="oa_share"]
    # Same reader annotations. Change only the join key from product label to local sample ID.
    label_pairs={(frame,e["id"]) for frame,product in frames.items() for e in rates
                 if g["nodes"][product]["label"].casefold()==g["nodes"][frames[e["from"]]]["label"].casefold()}
    local_pairs={(frame,e["id"]) for frame in frames for e in rates if frame==e["from"]}
    assert label_pairs-local_pairs=={("network.cs","wos-rate")} and len(local_pairs)==2
    print("Joined by product label",len(label_pairs),"by sample",len(local_pairs),"additional pair",sorted(label_pairs-local_pairs))
    print("Nodes",len(g["nodes"]),"local claims",len(g["claims"]),"alignments",len(g["links"]))
    for k,item in q.items():
        print(k,item["status"],"first hops",len(item["claims"]),"paths",len(item["paths"]),"context",len(item["context"]))
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--raw",type=Path)
    mode.add_argument("--live",action="store_true")
    p.add_argument("--out",type=Path)
    args=p.parse_args()
    corpus=json.loads((HERE/"excerpts.json").read_text(encoding="utf8"))
    if args.raw or args.live:
        current=fetch(args.raw)
        for before,now in zip(corpus["sources"],current["sources"],strict=True):
            assert {k:v for k,v in before.items() if k!="raw_sha256"}=={k:v for k,v in now.items() if k!="raw_sha256"}
            if before["raw_sha256"]!=now["raw_sha256"]:
                print("Byte revision changed; all selected paragraphs still match:",now["source_id"])
        print("Checked 11 excerpts against 2 JATS sources")
    result=evaluate(corpus)
    if args.out:
        args.out.mkdir(parents=True,exist_ok=False)
        for filename,value in [("plan",annotate(corpus)),("result",result)]:
            (args.out/(filename+".json")).write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n",encoding="utf8")

