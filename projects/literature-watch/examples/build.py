"""Extract compact bibliographic fields from supplied original public metadata snapshots."""
from pathlib import Path
import json
import re
import hashlib
from html import unescape
from email.utils import parsedate_to_datetime
from datetime import timezone
from urllib.request import urlopen

PAIRS = {"bert": ("1810.04805", "N19-1423"), "squad": ("1606.05250", "D16-1264"),
         "bart": ("1910.13461", "2020.acl-main.703"), "glue": ("1804.07461","W18-5446")}


def get(key, url, folder):
    if folder:
        return (folder/(key+".raw")).read_bytes()
    with urlopen(url,timeout=45) as r:
        return r.read()


def extract(folder):
    items=[]
    for name,(code,pub) in PAIRS.items():
        for version in (["v1"] if name=="bart" else ["v1","v2"]):
            url="https://arxiv.org/abs/"+code+version
            buf=get(name+"-"+version,url,folder)
            x=buf.decode("utf8")
            def field(key):
                return unescape(re.search('name="citation_'+key+'" content="([^"]+)',x)[1])
            assert url in x
            date=re.search(r'<strong>\['+version+r'\]</strong>\s*([^<]+? UTC)',x)[1]
            at=parsedate_to_datetime(date).astimezone(timezone.utc).isoformat()
            doi=re.search(r'https://doi.org/(10\.48550/arXiv\.[\d.]+)',x)[1]
            items.append(dict(source="arxiv",arxiv=code+version,doi=doi,
                title=field("title"),first_family=field("author").split(",")[0],
                observed_at=at,time_basis="version submitted",locator=url,
                raw_sha256=hashlib.sha256(buf).hexdigest()))
        url="https://api.crossref.org/works/10.18653/v1/"+pub
        buf=get(name+"-print",url,folder)
        r=json.loads(buf)["message"]
        items.append(dict(source="crossref",doi=r["DOI"],title=r["title"][0],
            first_family=r["author"][0]["family"],observed_at=r["created"]["date-time"],
            published=r["published"]["date-parts"][0],time_basis="DOI created",locator=url,
            raw_sha256=hashlib.sha256(buf).hexdigest()))
    windows=[]
    for y in range(2016,2021):
        windows.append(dict(start=f"{y}-01-01T00:00:00Z",end=f"{y+1}-01-01T00:00:00Z",
            sources={s:dict(status="ok",query="Retrospective retrieval of the eleven selected records only")
                     for s in ("arxiv","crossref")},items=[r for r in items if int(r["observed_at"][:4])==y]))
    return dict(config={"subscription":"nlp-versions","sources":["arxiv","crossref"],
                        "any_title":["BERT","SQuAD","GLUE","BART"]},windows=windows)

