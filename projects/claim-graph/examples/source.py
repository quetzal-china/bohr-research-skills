"""Project short, attributed excerpts from the CC BY PLOS ONE JATS articles."""
from pathlib import Path
from hashlib import sha256
import json
import xml.etree.ElementTree as ET
from urllib.request import urlopen

DATA = {
    "network": ("0127390", [
        ("sec002/p[1]", "We obtained the data", "Cora and arXiv."),
        ("sec002/p[1]", "From each database we constructed", "network paradigms (categories):"),
        ("sec003/p[1]", "In particular, some databases", "are missing from our study."),
        ("sec004/p[3]", "For this study, we consider", "3,633,421 citations between the papers."),
        ("sec002/p[8]", "WoS can be basically", "any network paradigm.")]),
    "access": ("0265545", [
        ("abstract/p[1]", "This paper aims", "different countries."),
        ("sec002/p[2]", "For instance, Mongeon", "research in all fields"),
        ("sec004/p[1]", "We investigated all", "data was available."),
        ("sec005/p[1]", "Of WoS and Dimensions", "as shown in Fig 1."),
        ("sec006/p[1]", "this higher percentage", "smaller national journals."),
        ("sec006/p[4]", "our study cannot conclusively", "included in the analysis.")])
}


def extract(sid, folder=None):
    num, selection = DATA[sid]
    doi = "10.1371/journal.pone." + num
    uri = "https://journals.plos.org/plosone/article/file?id=" + doi + "&type=manuscript"
    if folder:
        raw=(Path(folder)/(num+".xml")).read_bytes()
    else:
        with urlopen(uri,timeout=45) as source:
            raw=source.read()
    meta = ET.fromstring(raw)
    assert meta.findtext(".//article-id[@pub-id-type='doi']") == doi
    license_url = meta.find(".//license").attrib["{http://www.w3.org/1999/xlink}href"]
    assert license_url.endswith("creativecommons.org/licenses/by/4.0/")
    names = [" ".join([x.findtext("given-names"),x.findtext("surname")])
             for x in meta.findall(".//article-meta/contrib-group/contrib[@contrib-type='author']/name")]
    segments=[]
    for path, begin, end in selection:
        section, n = path.split("/")
        base = meta.find(".//article-meta/abstract") if section=="abstract" else meta.find(f".//body//sec[@id='{section}']")
        canonical = " ".join("".join(base.find(n).itertext()).split())
        assert canonical.count(begin)==1
        start=canonical.index(begin)
        stop=canonical.index(end,start)+len(end)
        segments.append(dict(paragraph_id=f"{path}@{start}", text=canonical[start:stop],
                             jats_path=path, paragraph_offset=start,
                             original_digest=sha256(canonical.encode()).hexdigest()))
    return dict(source_id=sid, doi=doi, title=meta.findtext(".//article-title"),
                authors=names, license=license_url, url=uri,
                raw_sha256=sha256(raw).hexdigest(),paragraphs=segments)


def fetch(folder=None):
    return dict(case_id="bibliometric-sources",sources=[extract(sid,folder) for sid in DATA])

