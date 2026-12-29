"""Recheck the excerpt text against the separate publisher HTML representation."""
from pathlib import Path
from html import unescape
import re
import json
import argparse
from urllib.request import urlopen

HERE=Path(__file__).resolve().parent
ANCHORS={"network":["body1.sec2.p1","body1.sec2.p1","body1.sec3.p1","body1.sec4.p3","body1.sec2.p8"],
         "access":["front1.article-meta1.abstract1.p1","body1.sec1.sec1.p2","body1.sec2.p1",
                   "body1.sec3.p1","body1.sec4.p1","body1.sec4.p4"]}


def check(folder=None):
    corpus=json.loads((HERE/"excerpts.json").read_text(encoding="utf8"))
    for doc in corpus["sources"]:
        url="https://journals.plos.org/plosone/article?id="+doc["doi"]
        if folder:
            html=(folder/(doc["doi"][-7:]+".html")).read_text(encoding="utf8")
        else:
            with urlopen(url,timeout=45) as response:
                html=response.read().decode("utf8")
        for p,target in zip(doc["paragraphs"],ANCHORS[doc["source_id"]],strict=True):
            key="article1."+target
            parts=html.split('id="'+key+'"')
            assert len(parts)==2, key
            raw=parts[1].split('</a>',1)[1].split('id="article1.',1)[0]
            text=" ".join(unescape(re.sub(r"<[^>]*>", "",raw)).split())
            assert text.count(p["text"])==1,(key,p["text"][:40])
            print(doc["source_id"],p["paragraph_id"],url+"#"+key)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw",type=Path)
    check(p.parse_args().raw)

