"""Compare a value-only join with scoped assertions and independently check the catalogue projection."""
from pathlib import Path
import argparse
from copy import deepcopy
from decimal import Decimal
import hashlib
import json
import sys
import tempfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"skill"))
from emit import compile_records,write


def read(name):
    return json.loads((HERE/name).read_text(encoding="utf8"))


def exercise(folder):
    if not __debug__:
        raise RuntimeError("Run the demonstration without -O")
    data=read("tables.json")
    cells=data["cells"]
    archive=read("archive-check.json")["comparisons"]
    pairs={(r["source"],r["subject"],r["locator"].split("/")[-1]):r for r in archive}
    assert len(pairs)==len(archive)==len(cells)==28
    for cell in cells:
        prop={"mass":"pl_masse","radius":"pl_rade"}[cell["relation"]]
        values=pairs[cell["source"],cell["subject"],prop]["values"]
        assert list(map(Decimal,values))==[Decimal(cell[k]) for k in ["value","minus","plus"]]
    print("Catalogue agreement: 28 centres and 56 error magnitudes")
    weak={(c["source"],c["subject"],c["value"]) for c in cells}
    strong={(c["source"],c["subject"],c["relation"]) for c in cells}
    assert len(weak)==27 and len(strong)==28
    index=write(data,folder)
    assert len(index["records"])==28 and not index["review"]
    print("Source + planet + centre:",len(weak),"keys. With quantity instead of centre:",len(strong))
    print("Exported",len(index["records"]),"N-Quads datasets, separate sources and scopes.")
    group=[r for r in cells if r["subject"]=="TRAPPIST-1 g" and r["source"]=="grimm"]
    assert len(group)==2
    for c in group:
        print(c["relation"],c["unit"],c["raw"],c["locator"])
    cases=[]
    for fields in (("minus","plus"),("locator",),("relation","unit")):
        a,b=deepcopy(group)
        for key in fields:
            a[key],b[key]=b[key],a[key]
        cases.append(dict(sources=data["sources"],cells=[a,b]))
    swapped=deepcopy(data["sources"])
    swapped[0]["sha256"]=read("archive-check.json")["sha256"]
    cases.append(dict(sources=swapped,cells=group))
    for case in cases:
        accepted,review=compile_records(case,data)
        assert not accepted and len(review)==2
    print("Constructed swaps with original ledger:",2*len(cases),"of",2*len(cases),"held for review.")
    for rec in index["records"]:
        assert hashlib.sha256((folder/rec["file"]).read_bytes()).hexdigest()==rec["sha256"]


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,help="A new directory to keep the files")
    args=parser.parse_args()
    if args.out:
        exercise(args.out)
    else:
        with tempfile.TemporaryDirectory() as t:
            exercise(Path(t)/"export")

