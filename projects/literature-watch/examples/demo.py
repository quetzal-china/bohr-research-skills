"""Replay the same selected records through two identity policies."""
from pathlib import Path
import argparse
import json
import sys
from collections import Counter
from build import extract

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"skill"))
from watch import replay,doi


def main():
    p=argparse.ArgumentParser(description=__doc__)
    verify=p.add_mutually_exclusive_group()
    verify.add_argument("--raw",type=Path)
    verify.add_argument("--live",action="store_true")
    args=p.parse_args()
    gold=json.loads((HERE/"pairs.json").read_text(encoding='utf8'))
    if args.raw or args.live:
        current=extract(args.raw)
        for a,b in zip(gold["windows"],current["windows"],strict=True):
            for old,new in zip(a["items"],b["items"],strict=True):
                for key in old:
                    if key!="raw_sha256":
                        assert old[key]==new[key],(old["locator"],key)
        print("11 bibliographic records checked against source fields")
    result=replay(gold["config"],gold["windows"])
    seen=set()
    counter=Counter()
    for row in result["records"]:
        item=row["record"]
        key=doi(item["doi"])
        counter["doi_repeat" if key in seen else "doi_new"]+=1
        seen.add(key)
    actions=Counter(row["action"] for row in result["records"])
    assert actions=={"first_seen":4,"revision":3,"review_publication_link":4}
    assert counter=={"doi_repeat":3,"doi_new":8}
    assert len(set(e["event_id"] for e in result["outbox"]))==7
    assert replay(gold["config"],gold["windows"])==result
    print("Retrospective replay by version submission and DOI creation, not historical crawl dates.")
    print(dict(counter),dict(actions))
    for row in result["records"]:
        print(row["action"],row["record"]["locator"],row.get("candidates",[]))


if __name__=="__main__":
    main()

