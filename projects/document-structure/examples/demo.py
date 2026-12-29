"""Replay public PDF geometry with no network or optional PDF dependencies."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
from collections import Counter

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"skill"))
from layout import extract, order


def compact(doc):
    pages=[]
    for page in doc["pages"]:
        pages.append(dict(page=page["page"],width=page["width"],height=page["height"],
                          blocks=[dict(id=b["id"],role=b["role"],weight=b["weight"],
                                       box=b["box"],n=len(b["lines"])) for b in page["blocks"]]))
    return dict(sha256=doc["sha256"],pages=pages)


def anchors(page):
    """Fixed geometric evaluation slice. Does not consult predicted role or column flags."""
    a={}
    w=page["width"]
    for b in page["blocks"]:
        x,_,x2,_=b["box"]
        if b["n"]<3 or b["weight"]<100 or x2-x < w*.25:
            continue
        if x2<=w*.5 and (x+x2)/2 < w*.4:
            a[b["id"]]="L"
        if x>=w*.5 and (x+x2)/2 > w*.6:
            a[b["id"]]="R"
    return a


def inversions(seq):
    right=0
    errors=0
    for side in seq:
        if side=="R":
            right+=1
        elif side=="L":
            errors+=right
    return errors


def evaluate(pages):
    stats=Counter()
    detail=[]
    for pg in pages:
        raw=[b["id"] for b in pg["blocks"]]
        result=order(pg["blocks"],pg["width"],pg["height"])
        proposed=result["reading_order"]+result["margins"]
        if Counter(raw)!=Counter(proposed):
            raise ValueError("Missing or duplicated block")
        stats.update(pages=1,blocks=len(raw),margins=len(result["margins"]))
        stats["changed_pages"]+=int(raw!=proposed)
        stats["fallback"]+=int(result["method"]=="native_uncertain")
        anchor=anchors(pg)
        left=list(anchor.values()).count("L")
        pairs=left*(len(anchor)-left)
        if pairs:
            if set(anchor).intersection(result["margins"]):
                raise ValueError("Possible lost body anchor")
            before=inversions([anchor[x] for x in raw if x in anchor])
            after=inversions([anchor[x] for x in proposed if x in anchor])
            stats.update(pages_scored=1,pairs=pairs,raw=before,reordered=after)
            stats["wins" if before>after else "losses" if after>before else "ties"]+=1
            detail.append((pg["page"],before,after))
    return dict(stats),detail


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdfs",type=Path,help="Directory with named originals")
    parser.add_argument("--engine",choices=["poppler","pymupdf"],default="poppler")
    args=parser.parse_args()
    sources=json.loads((HERE/"geometry.json").read_text(encoding="utf8"))
    for name,value in sources.items():
        if args.pdfs:
            file=args.pdfs/(name+".pdf")
            if hashlib.sha256(file.read_bytes()).hexdigest()!=value["sha256"]:
                raise SystemExit(f"{file.name} is a different revision")
            doc=extract(file,args.engine)
            if not doc["pages"] or doc.get("extract_errors"):
                raise SystemExit("No complete text extraction for "+file.name+": "+doc.get("reason","page errors"))
            pages=compact(doc)["pages"]
            print(name,doc["reader"],doc["status"],"page issues",sum(bool(p["review"]) for p in doc["pages"]))
            if args.engine=="poppler" and pages!=value["pages"]:
                print("Geometry differs from the recorded Poppler build. Compare both runs.")
        else:
            pages=value["pages"]
        stats,detail=evaluate(pages)
        print(name,stats,"nonzero",[(i,x,y) for i,x,y in detail if x+y])


if __name__=="__main__":
    main()
