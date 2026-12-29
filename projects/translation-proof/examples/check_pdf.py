"""Optional second representation check. Uses the publisher's original PDF, not its XML."""
import argparse
import json
from pathlib import Path
import re
import pymupdf


PAGES=[3,3,6,8,9,12]


def canonical(text):
    return re.sub(r"\s+","",text.replace("-\n","")).replace("\u00ad","")


import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"skill"))
from align import raised_digits


def compare(pdf):
    source=json.loads(Path(__file__).with_name("source.json").read_text(encoding="utf8"))
    with pymupdf.open(pdf) as doc:
        for item,n in zip(source["segments"],PAGES,strict=True):
            page=doc[n-1]
            indexed,shifts=raised_digits(page.get_text("dict",flags=pymupdf.TEXTFLAGS_TEXT)["blocks"])
            literal=canonical(item["source"])
            n_flat=canonical(page.get_text()).count(literal)
            n_rich=canonical(indexed).count(literal)
            yield dict(id=item["id"],page=n,flat=n_flat,rich=n_rich,shifts=shifts)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf",type=Path)
    rows=list(compare(parser.parse_args().pdf))
    for row in rows:
        print(row)
    print("Unique matches, plain",sum(r["flat"]==1 for r in rows),"vs geometric",sum(r["rich"]==1 for r in rows))
    assert all(r["rich"]==1 for r in rows)

