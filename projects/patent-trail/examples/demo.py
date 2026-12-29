"""Reproduce the pen audit offline. Optionally compare separate source files."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
from xml.etree import ElementTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "skill"))
from trail import number, search


def source_check(rows, folder):
    import pymupdf as pdf
    views = 0
    for r in rows:
        filename = r["url"].rsplit("/", 1)[1] + ".raw"
        if r["source"] == "Google Patents":
            filename = r["publication"]+".raw"
        raw = (folder / filename).read_bytes()
        if hashlib.sha256(raw).hexdigest() != r["source_sha256"]:
            print("File revision differs. Inspect upstream changes:", filename)
        if r["source"] == "USPTO":
            with pdf.open(stream=raw, filetype="pdf") as doc:
                assert len(doc) == r["page_count"]
                for page, expected in r["display_hashes"].items():
                    raster = doc[int(page)-1].get_pixmap(matrix=pdf.Matrix(0.25,0.25),
                                                         colorspace=pdf.csGRAY, alpha=False)
                    assert hashlib.sha256(raster.samples).hexdigest() == expected, (filename, page)
                    views += 1
        elif r["source"] == "EPO":
            tree = ElementTree.fromstring(raw)
            assert tree.get("country")+tree.get("doc-number")+tree.get("kind") == r["publication"]
            assert "EP"+tree.findtext(".//B210") == r["application"]
            assert tree.findtext(".//B861/dnum/anum") == number(r["pct"])[3:]
            assert tree.findtext(".//B871/dnum/pnum") == r["wo_reference"]
            assert len(tree.findall(".//claim")) == r["claim_count"]
            assert tree.get("date-publ") == r["publication_date"].replace("-", "")
        elif r["source"] == "Google Patents":
            text = raw.decode("utf8")
            assert re.search(r'<title>\s*'+r["publication"]+r' - ',text)
            assert 'itemprop="applicationNumber">'+r["pct"]+'<' in text
        elif r["source"] == "Crossref":
            msg = json.loads(raw)["message"]
            assert (msg["DOI"],msg["title"][0]) == (r["doi"],r["title"])
    print("Source checks:",len(rows),"records and",views,"page render hashes")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw",type=Path)
    args=parser.parse_args()
    data=json.loads((HERE/"pens.json").read_text(encoding="utf8"))
    if args.raw:
        source_check(data["records"],args.raw)
    report=search(data)
    assert report["number_hit_rows"]==[1]
    rows={r["row"]:r for r in report["patents"]}
    links={tuple(e["rows"]) for e in report["edges"] if e["direct_document_link"]}
    assert links=={(0,1),(0,2),(1,2)}
    assert rows[1]["corrected_claims"]==[] and rows[4]["corrected_claims"]==[1,7]
    assert rows[4]["check_references"]==[2,3,4,5,6]
    assert all(r["current_legal_status"]=="unknown" for r in rows.values())
    assert [r["claim_count"] for r in [rows[0],rows[1]]]==[11,10]
    assert set(report["selected_rows"])==set(range(8))
    assert len(report["technical_literature"])==2
    # Two simple searches on the identical retained set.
    titles=[r["row"] for r in rows.values() if "thermochromic writing instrument" in r["title"].casefold()]
    assert set(titles)=={0,1,4,5}
    print("Literal English title phrase:",sorted(titles))
    print("Direct number:",report["number_hit_rows"],"direct document pairs:",sorted(links))
    for i,r in sorted(rows.items()):
        print(i,r["publication"],r["route"],r.get("claim_count"),"corrected claims",r["corrected_claims"])
    print("Technical literature:",[r["doi"] for r in report["technical_literature"]])
    print("Current status unknown for all six. Source and version review still needed.")


if __name__=="__main__":
    main()

