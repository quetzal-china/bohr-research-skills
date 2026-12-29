"""Same-input linkage comparison against event/version identities in two GWOSC export formats."""
import csv
import argparse
from collections import defaultdict
from decimal import Decimal
from itertools import combinations
import json
from pathlib import Path
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
SCRIPT=HERE.parent/"skill"/"reconcile.py"


def pairs(grouping):
    return {tuple(sorted(pair)) for ids in grouping for pair in combinations(ids,2)}


def compare(rows,table):
    # Held constant: all observations, same unit, exact decimal equality and event labels.
    groups=[defaultdict(list) for _ in range(3)]
    for row in rows:
        assert row["unit"]=="Mpc"
        values=tuple(Decimal(row[k]) for k in ("value","minus","plus"))
        for dest,key in zip(groups,[(row["entity"],),(row["entity"],values[0]),(row["entity"],values)]):
            dest[key].append(row["id"])
    # The individual reports and later catalogue are distinct publications.
    # Catalog row ids coincide by definition across the two representations.
    ids={row["id"] for row in rows}
    expected={tuple(sorted([rid,"json-"+rid[4:]])) for rid in ids if rid.startswith("csv-")}
    assert len(expected)==11 and all(set(key)<=ids for key in expected)
    report={}
    for method,partition in zip(["event","event_center","event_full_tuple","source_context"],
                                 [list(g.values()) for g in groups]+[[json.loads(r["members"]) for r in table]]):
        actual=pairs(partition)
        report[method]=dict(retained=len(partition),correct=len(actual&expected),
                            false_links=len(actual-expected),missed=len(expected-actual))
    return report


def main(folder):
    rows=json.loads((HERE/"rows.json").read_text(encoding="utf8"))
    subprocess.run([sys.executable,SCRIPT,HERE/"rows.json",HERE/"rules.json",folder],check=True)
    with (folder/"data.csv").open(encoding="utf8",newline="") as stream:
        table=list(csv.DictReader(stream))
    report=compare(rows,table)
    assert [v["false_links"] for v in report.values()]==[12,2,0,0]
    assert all(v["correct"]==11 and v["missed"]==0 for v in report.values())
    assert len(table)==17
    assert sorted(i for row in table for i in json.loads(row["members"]))==sorted(r["id"] for r in rows)
    raw={r["id"]:r for r in rows}
    for record in table:
        for origin in json.loads(record["members"]):
            row=raw[origin]
            v=Decimal(row["value"])
            expected=(v,v+Decimal(row["minus"]),v+Decimal(row["plus"]))
            assert all(Decimal(record[k])*1000==x for k,x in zip(("value","low","high"),expected))
    print(json.dumps(report,indent=2))
    for r in table:
        if r["entity"]=="GW170817":
            print(r["id"], r["value"], r["low"], r["high"], r["unit"])
    (folder/"evaluation.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf8")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,help="Keep the audit in a new directory")
    args=parser.parse_args()
    if args.out:
        main(args.out)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            main(Path(tmp)/"results")

