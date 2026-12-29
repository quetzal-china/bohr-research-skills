"""Reproduce an edition-aware QA exercise. All demonstration annotations are local."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

CITE = Path(__file__).resolve().parents[1] / "skill/cite.py"
CLIPS = {
    "v1": ["GLUE benchmark to 80.4% (7.6% absolute improvement)",
           "MultiNLI accuracy to 86.7 (5.6% absolute improvement)"],
    "v2": ["GLUE score to 80.5% (7.7% point absolute improvement)",
           "MultiNLI accuracy to 86.7% (4.6% absolute improvement)",
           "SQuAD v2.0 Test F1 to 83.1"],
}
SQUAD = "logistic regression model, which achieves an F1 score of 51.0%"


def archive(folder, pdf):
    folder.mkdir()
    files, paths = {}, {}
    clips = {k:list(v) for k,v in CLIPS.items()}
    if pdf:
        clips["v1"] = ["GLUE bench- mark to 80.4% (7.6% absolute improvement)",
                       "MultiNLI accuracy to 86.7% (5.6% abso- lute improvement)"]
    for version in ["v1","v2"]:
        name = f"papers/{version}/article." + ("pdf" if pdf else "txt")
        src = folder / name
        src.parent.mkdir(parents=True)
        if pdf:
            shutil.copyfile(pdf / (version+".pdf"),src)
            import pymupdf
            with pymupdf.open(src) as doc:
                assert "1810.04805"+version in doc[0].get_text()
        else:
            src.write_bytes(("\n".join(clips[version])+"\n").encode())
        paths[version] = name
        files[name] = dict(read=True, edition=version,
                           revision="catalogue-07" if version=="v1" else "catalogue-02",
                           sha256=sha256(src.read_bytes()).hexdigest(),
                           source="https://arxiv.org/"+("pdf/" if pdf else "abs/")+"1810.04805"+version,
                           metadata={"title":"BERT","section":"abstract","material":"PDF" if pdf else "metadata excerpt"})
    original = paths["v1"]
    alias = "backup/"+Path(original).name
    (folder/"backup").mkdir()
    shutil.copyfile(folder/original,folder/alias)
    files[alias] = dict(files[original])
    with (folder/"reading.csv").open("w",newline="",encoding="utf8") as f:
        csv.writer(f).writerows([["article","excerpt"],["SQuAD",SQUAD]])
    files["reading.csv"] = dict(read=True, edition="v2", source="https://arxiv.org/abs/1606.05250v2",
                                metadata={"title":"SQuAD","section":"abstract"})
    (folder/"restricted.txt").write_bytes(b"DISALLOWED_MARKER")
    files["restricted.txt"] = {"read":False}

    def claim(i,text,version,idx):
        ref = dict(path=paths[version], edition=version,quote=clips[version][idx])
        if idx in (0,1):
            table = {"v1": [("80.4%","7.6%"),("86.7%" if pdf else "86.7","5.6%")],
                     "v2": [("80.5%","7.7%"),("86.7%","4.6%")]}
            value,gain=table[version][idx]
            ref.update(work="1810.04805",metric=["GLUE","MultiNLI accuracy"][idx],
                       split=None,baseline=None,value=value,gain=gain)
        if pdf:
            ref["at"]="p1.b6"
        return dict(id=i,statement=text,refs=[ref])

    questions=[
        dict(id="version",question="What GLUE results do these abstracts report?",
             terms=["GLUE"],claims=[
                 claim("a","BERT v1 reports 80.4% on GLUE.","v1",0),
                 claim("b","BERT v2 reports 80.5% on GLUE.","v2",0)]),
        dict(id="search",question="Which records mention 86.7?",terms=["86.7"],
             claims=[claim("mn1","BERT v1 pairs the number with 5.6% absolute improvement.","v1",1),
                     claim("mn2","BERT v2 pairs the number with 4.6% absolute improvement.","v2",1)],
             missing=["Baseline and split need separate checks. Specify an edition to quote the gain."]),
        dict(id="score",question="What improvement accompanies 86.7 in the v2 abstract?",
             terms=["86.7"],scope=[paths["v2"]],claims=[
                 claim("c","The v2 abstract reports 4.6% absolute improvement.","v2",1),
                 claim("wrong-edition","Control: route the previous edition here.","v1",1)]),
        dict(id="compare",question="Can these F1 figures be pooled?",terms=["F1"],claims=[
             claim("d","BERT v2 reports SQuAD v2.0 test F1 of 83.1.","v2",2),
             dict(id="e",statement="The SQuAD paper reports logistic regression F1 of 51.0%.",
                  refs=[dict(path="reading.csv",quote=SQUAD,at="r2.c2",edition="v2")])],
             missing=["Comparable dataset version, split and protocol for the two numbers."]),
        dict(id="gap",question="What did training cost per hour in euros?",terms=["EUR/hour"],
             missing=["Training invoices and dated cost breakdown."]),
        dict(id="denied",question="May the private memo be cited?",scope=["restricted.txt"],terms=["memo"]),
    ]
    for idx,field,wrong in [(0,"value","80.4%"),(1,"gain","5.6%")]:
        control=claim("cross-"+field,"Control: reject a cross-edition measurement.", "v2",idx)
        control["refs"][0][field]=wrong
        questions[2]["claims"].append(control)
    return {"files":files,"questions":questions},paths


def sample(directory,pdf=None):
    folder,plan,report = directory/"library",directory/"order.json",directory/"ledger.json"
    data,paths = archive(folder,pdf)
    plan.write_text(json.dumps(data,indent=2),encoding="utf8")
    before = {name:sha256((folder/name).read_bytes()).hexdigest()
              for name,meta in data["files"].items() if meta["read"]}
    cmd = [sys.executable,CITE,folder,plan,report]
    subprocess.run(cmd,check=True)
    first = json.loads(report.read_text(encoding="utf8"))
    subprocess.run([*cmd,"--verify"],check=True)
    assert before == {name:sha256((folder/name).read_bytes()).hexdigest() for name in before}
    assert "DISALLOWED_MARKER" not in report.read_text(encoding="utf8")
    assert "sha256" not in first["inventory"]["restricted.txt"]
    questions={q["id"]:q for q in first["questions"]}
    allowed = {name for hit in questions["search"]["hits"] for name in hit["paths"]}
    editions = {first["inventory"][name]["edition"] for name in allowed}
    limited = {name for hit in questions["score"]["hits"] for name in hit["paths"]}
    assert len(allowed)==3 and editions=={"v1","v2"} and limited=={paths["v2"]}
    assert questions["score"]["checks"][1]["state"]=="review"
    assert questions["gap"]["state"]=="no_match"
    assert questions["denied"]["state"]=="no_readable_sources"
    assert sum(len(q["linked_claims"]) for q in questions.values())==7
    assert questions["search"]["matched_editions"]==["v1","v2"]
    assert questions["score"]["matched_editions"]==["v2"]
    assert [r["proofs"][0]["state"] for r in questions["score"]["checks"]]==[
        "located","outside_scope_or_unavailable","value_not_in_quote","gain_not_in_quote"]
    print("86.7: 3 matching paths, 2 editions, 1 path in v2 scope")
    cards=["# BERT / abstract comparison", "",
           "| Edition | Metric | Value | Reported gain | Split | Baseline | Anchor |",
           "|---|---|---|---|---|---|---|"]
    pairs=[]
    for key in ("version","search"):
        for c in questions[key]["checks"]:
            p=c["proofs"][0]
            item=p["measurement"]
            work,edition,metric,split,baseline,checksum,loc,offset=item["key"]
            assert split is None and baseline is None
            pairs.append((edition,metric,item["value"].rstrip("%"),item["gain"]))
            link=f"[{loc} + {offset}]({p['source']}) / {checksum[:12]}"
            cards.append(f"| {edition} | {metric} | {item['value']} | {item['gain']} | unknown | unknown | {link} |")
    assert pairs==[("v1","GLUE","80.4","7.6%"),("v2","GLUE","80.5","7.7%"),
                   ("v1","MultiNLI accuracy","86.7","5.6%"),("v2","MultiNLI accuracy","86.7","4.6%")]
    cards.extend(["","Study 1810.04805. Baselines and splits are not identified in these snippets.",
                  "No inference about why gains differ. Unit markers follow the supplied representation.",
                  "Full document hashes and quote offsets are in ledger.json."])
    (directory/"comparison.md").write_text("\n".join(cards)+"\n",encoding="utf8")
    print("\n".join(cards))
    for q in questions.values():
        print(q["id"],q["state"],q["linked_claims"])
        for c in q["checks"]:
            if c["state"]=="linked":
                p=c["proofs"][0]
                print("  ",c["statement"],p["path"],p["at"],p["quote"])
        for need in q["missing"]:
            print("  Need:",need)
    return first


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf-dir",type=Path,help="Local BERT versions v1.pdf and v2.pdf")
    parser.add_argument("--out",type=Path,help="New demonstration directory")
    args=parser.parse_args()
    if args.out:
        args.out.mkdir(parents=True)
        sample(args.out,args.pdf_dir)
    else:
        with tempfile.TemporaryDirectory() as directory:
            sample(Path(directory),args.pdf_dir)


if __name__=="__main__":
    main()

