"""Offline replay of a public title/abstract comparison; optionally rebuild from ACL XML."""
import argparse
import hashlib
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "skill"))
from timeline import analyse
RULES = json.loads((HERE / "rules.json").read_text(encoding="utf8"))


def extract(directory):
    results=[]
    for year in range(2021, 2026):
        raw=(directory/f"{year}.xml").read_bytes()
        root=ET.fromstring(raw)
        volume=root.find("volume[@id='long']")
        assert root.get("id")==f"{year}.acl" and volume.findtext("meta/year")==str(year)
        rows=[]
        for paper in volume.findall("paper"):
            rid=f"{year}.acl-long.{paper.get('id')}"
            title,abstract=("".join(paper.find(field).itertext()) for field in ("title","abstract"))
            rows.append(dict(id=rid,source=f"https://aclanthology.org/{rid}/",title=title,abstract=abstract,year=str(year)))
        results.append(dict(year=year,sha256=hashlib.sha256(raw).hexdigest(),rows=rows))
    return results


def reduce(inputs):
    report=analyse((r for block in inputs for r in block["rows"]),RULES)
    assert not report["review"] and not report["duplicate_of"]
    facts={}
    for year,entries in report["evidence"].items():
        facts[year]=[[int(r["id"].split(".")[-1]), (0 if r["abstract_available"] else 16)+sum(1<<i for i,terms in enumerate(r["matches"].values()) if terms)] for r in entries]
    return facts


def replay(facts):
    for year, pairs in facts.items():
        for pid,mask in pairs:
            # Reconstruct only feature presence. The words below are test tokens, never paper titles.
            key=f"{year}.acl-long.{pid}"
            yield dict(id=key,year=year,title="record "+("large language model " if mask&1 else "")+("LLMs" if mask&2 else ""),
                       abstract="" if mask&16 else "record "+("large language model " if mask&4 else "")+("LLMs" if mask&8 else ""))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--xml",type=Path,help="Directory containing 2021.xml through 2025.xml")
    args=parser.parse_args()
    saved=json.loads((HERE/"presence.json").read_text(encoding="utf8"))
    report=analyse(replay(saved["features"]),RULES)
    if args.xml:
        inputs=extract(args.xml)
        for block in inputs:
            if saved["sha256"][str(block["year"])]!=block["sha256"]:
                print("Source revision changed:",block["year"])
        assert reduce(inputs)==saved["features"],"Occurrence matrix changed. Review the new source revision."
        full=analyse((r for b in inputs for r in b["rows"]),RULES)
        assert report["annual"]==full["annual"]
        print("Re-extracted all four flags for each document.")
    assert sum(r["n"] for r in report["annual"])==4551
    for row in report["annual"]:
        print(row["year"],row["n"],row["count"],row["pct"])
    print(report["transitions"][-1])
    assert report["transitions"][-1]["direction_sensitive"]


if __name__=="__main__":
    main()

