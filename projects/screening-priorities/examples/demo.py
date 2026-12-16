"""Offline annual queue comparison. No program labels are passed to the ranking functions."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"skill"))
from triage import bm25, features, prioritize, counts, tokens

SPEC=json.loads((HERE/"protocol.json").read_text(encoding="utf8"))


def extract(xml):
    volume=ET.fromstring(xml).find("volume[@id='1']")
    if volume is None:
        raise ValueError("Missing WMT volume 1")
    result=[]
    for paper in volume.findall("paper"):
        row={"id":paper.attrib["id"]}
        for field in ("title","abstract"):
            element=paper.find(field)
            row[field]="".join(element.itertext()) if element is not None else ""
        result.append(row)
    return result


def encode(rows):
    query=SPEC["baseline_query"]+" "+" ".join(
        term for group in ("required","support") for words in SPEC[group].values() for term in words)
    expanded=sorted(set(tokens(query)))
    projected=[]
    for r in rows:
        x=features(r,SPEC)
        x["expanded"]=counts(r["title"]+" "+r["abstract"],expanded)
        projected.append(x)
    return projected


def strip(value):
    return re.sub("[^a-z0-9]", "",unicodedata.normalize("NFKC",value).casefold())


def check_originals(snapshot,folder,with_pdf):
    for year, annual in snapshot.items():
        xml=(folder/(year+".xml")).read_bytes()
        rows=extract(xml)
        if hashlib.sha256(xml).hexdigest()!=annual["xml_sha256"]:
            print("XML revision changed",year)
        assert encode(rows)==annual["features"], f"Changed candidate projection in {year}"
        if with_pdf:
            import pymupdf
            pdf=(folder/(year+".pdf")).read_bytes()
            if hashlib.sha256(pdf).hexdigest()!=annual["program_sha256"]:
                print("PDF revision changed",year)
            with pymupdf.open(stream=pdf,filetype="pdf") as doc:
                pages=annual["program_pages"]
                text=strip("\n".join(doc[n-1].get_text() for n in pages))
            block=text.split(strip("Quality Estimation Task"),1)[1].split(strip(annual["next_heading"]),1)
            assert len(block)==2
            ids=[r["id"] for r in rows if strip(r["title"]) and strip(r["title"]) in block[0]]
            assert set(ids)==set(annual["reference"]), (year,ids)
        print("Verified source",year,len(rows),"records", "and program block" if with_pdf else "")


def metrics(order,reference,k,scores):
    assert len(set(order))==len(order) and reference<=set(order)
    positions=[i for i,rid in enumerate(order,1) if rid in reference]
    boundary={}
    for cut in [k,10]:
        if cut>=len(order) or scores[order[cut-1]]!=scores[order[cut]]:
            continue
        tied=[i for i in order if scores[i]==scores[order[cut-1]]]
        start=order.index(tied[0])
        slots=cut-start
        pos=len(reference.intersection(tied))
        fixed=len(reference.intersection(order[:start]))
        boundary[cut]={"ids":tied,"hits_range":[fixed+max(0,slots-(len(tied)-pos)),fixed+min(slots,pos)]}
    return {"boundary_ties":boundary, "hits_at_k":sum(i<=k for i in positions),"hits_at_10":sum(i<=10 for i in positions),
            "last_reference_position":max(positions),"missed_at_k":sorted(reference-set(order[:k]),key=int)}


def compare(snapshot):
    reports={}
    for year,annual in snapshot.items():
        table=annual["features"]
        assert len({r["id"] for r in table})==len(table)
        methods={}
        values={}
        for key in ["title_counts","both_counts","expanded"]:
            scores=bm25(table,key)
            values[key]=scores
            methods[key]=sorted(scores,key=lambda i:(-scores[i],i))
        ranked=prioritize(table,SPEC)
        methods["facets"]=ranked["ranked"]+ranked["excluded"]
        values["facets"]={r["id"]:r["vector"] for r in ranked["rows"]}
        reference=set(annual["reference"])
        assert reference and not reference.intersection(ranked["excluded"])
        k=SPEC["k"]
        report={"k":k,"n":len(table),"reference_n":len(reference),
                "cut_ties":ranked["boundary_tie"],
                "orders":methods,
                "performance":{name:metrics(order,reference,k,values[name]) for name,order in methods.items()},
                "review_rows":sum(r["decision"]=="review" for r in ranked["rows"]),
                "keep_rows":sum(r["decision"]=="keep" for r in ranked["rows"]),
                "excluded_rows":len(ranked["excluded"]),"queue":ranked,
                "url_pattern":f"https://aclanthology.org/{year}.wmt-1.{{id}}/"}
        reports[year]=report
    return reports


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--originals",type=Path,help="Local 2021.xml through 2024.xml")
    parser.add_argument("--pdf",action="store_true",help="Check adjacent program PDFs with PyMuPDF")
    parser.add_argument("--out",type=Path,help="New file for full ranked queues")
    args=parser.parse_args()
    data=json.loads((HERE/"projection.json").read_text(encoding="utf8"))
    if args.pdf and not args.originals:parser.error("Supply --originals for --pdf")
    if args.originals:
        check_originals(data,args.originals,args.pdf)
    reports=compare(data)
    for year,r in reports.items():
        print(year,"records",r["n"],"reference",r["reference_n"],"review",r["review_rows"],
              "keep",r["keep_rows"],"exclude",r["excluded_rows"],"cut ties",r["cut_ties"])
        for method,m in r["performance"].items():print(method,m)
    if args.out:
        with args.out.open("x",encoding="utf8") as stream:
            json.dump(reports,stream,ensure_ascii=False,indent=2)


if __name__=="__main__":main()

