"""Read two preprint tables and independently reconcile NASA catalogue fields."""
import argparse
import json
import hashlib
import re
from decimal import Decimal
from pathlib import Path
from html import unescape
from urllib.parse import urlencode

HERE = Path(__file__).resolve().parent
DOCS = (("grimm", "1802.01377v1", "2018", 6, 2), ("agol", "2010.01074v2", "2021", 21, 6))
QUERY = "select pl_name,pl_rade,pl_radeerr1,pl_radeerr2,pl_masse,pl_masseerr1,pl_masseerr2,pl_refname from ps where hostname='TRAPPIST-1' order by pl_name,pl_refname"
TAP = "https://exoplanetarchive.ipac.caltech.edu/TAP/sync?" + urlencode({"query": QUERY, "format": "json"})


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def extract(folder):
    try:
        import pymupdf as pdf
    except ImportError:
        import fitz as pdf
    catalogue = folder/"archive.json"
    archive = json.loads(catalogue.read_bytes(), parse_float=Decimal)
    sources, cells, checks = [], [], []
    for key, edition, year, page, table in DOCS:
        file = folder/(key+".pdf")
        meta = (folder/(edition+".html")).read_text(encoding="utf8")
        authors = re.findall(r'name="citation_author" content="([^"]+)"', meta)
        title = re.search(r'name="citation_title" content="([^"]+)"', meta)[1]
        with pdf.open(file) as document:
            front = document[0].get_text()
            assert "arXiv:"+edition in front and authors and authors[0].split(",")[0] in front
            assert "/abs/"+edition in meta
            assert " ".join(unescape(title).casefold().split())[:20] in " ".join(front.replace("ﬁ","fi").casefold().split())
            lines = document[page-1].get_text().strip().splitlines()
        assert any(s.startswith(f"Table {table}.") for s in lines)
        sources.append(dict(key=key, title=unescape(title), authors=list(map(unescape, authors)),
                            version=edition, year=year, url="https://arxiv.org/pdf/"+edition,
                            sha256=sha(file), byline="https://arxiv.org/abs/"+edition))
        for index, planet in enumerate("bcdefgh"):
            name = "TRAPPIST-1 "+planet
            found = [(i,r) for i,r in enumerate(archive)
                     if r["pl_name"] == name and key.title()+" et al. "+year in r["pl_refname"]]
            ((row, record),) = found
            for j,(prop,unit,column) in enumerate((("mass","M⊕","pl_masse"), ("radius","R⊕","pl_rade"))):
                if key=="grimm":
                    header = ("m [M⊕]", "R [R⊕]")[j]
                    assert lines[lines.index(header)+1:lines.index(header)+3] == ["−σ","+σ"]
                    start = lines.index(planet)+1+3*j
                    value,minus,plus = lines[start:start+3]
                    locator = f"row {planet} column {header} and adjacent −σ +σ"
                    raw = " ".join((value,minus,plus))
                else:
                    assert "".join(lines[lines.index("Planet:")+1:lines.index("Planet:")+8]) == "bcdefgh"
                    header = ("M [M⊕]", "R [R⊕]")[j]
                    start = lines.index(header)+1+(1+j)*index
                    locator = f"row {header} column {planet}"
                    raw = lines[start]
                    if j == 0:
                        value,minus=raw.split("±")
                        plus=minus
                    else:
                        value,plus=raw.split("+")
                        assert lines[start+1].startswith("−")
                        minus=lines[start+1][1:]
                        raw+=" "+lines[start+1]
                src = dict(source=key, locator=f"PDF p.{page} Table {table} {locator}", raw=raw,
                           subject=name, relation=prop, value=value, minus=minus, plus=plus, unit=unit,
                           scope="Estimate reported in this table, Earth units",
                           basis="Table header, planet label and uncertainty entries; "+(
                               "radius attributed in caption to Delrez et al. (2018)" if key=="grimm" and j
                               else "direct table reading"))
                cells.append(src)
                independent = [record[column], -record[column+"err2"], record[column+"err1"]]
                assert independent==[Decimal(x) for x in (value,minus,plus)],(key,name,prop,independent)
                checks.append(dict(source=key,subject=name,locator=f"/{row}/{column}", values=list(map(str,independent))))
    return dict(sources=sources,cells=cells), dict(url=TAP,sha256=sha(catalogue), comparisons=checks)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    args=parser.parse_args()
    packet, audit=extract(args.folder)
    expected=json.loads((HERE/"tables.json").read_text(encoding="utf8"))
    if packet!=expected:
        raise ValueError("Preprint or extracted fields differ; review source revisions.")
    original=json.loads((HERE/"archive-check.json").read_text(encoding="utf8"))
    print("Catalogue snapshot identical:",audit==original)
    print(len(packet["cells"]),"cells verified against PDF and catalogue, including both uncertainty terms")


if __name__=="__main__":
    main()

