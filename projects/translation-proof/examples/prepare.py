"""Rebuild a six-sentence excerpt from the specified licensed JATS article."""
from pathlib import Path
import hashlib
import json
import re
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"skill"))
from align import jats_text,load_jats


DOI="10.1371/journal.pone.0127390"
TITLE="Quantifying the Consistency of Scientific Databases"
CREDIT="Šubelj L, Bajec M, Mileva Boshkoska B, Kastrin A, Levnajić Z (2015)"
CITE=f"{CREDIT}. {TITLE}. PLOS ONE 10(5), e0127390. https://doi.org/{DOI} · CC BY 4.0 https://creativecommons.org/licenses/by/4.0/ · 节选，保留上下标的纯文本转写，中文译文与译注为本示例所作。"

PICKS=[
    ("Results.2.1","sec002",2,1,[]),
    ("Results.2.2","sec002",2,2,["10^{4}"]),
    ("Results.6.2","sec002",6,2,[]),
    ("Fig4.2","pone.0127390.g004",1,2,["CD"]),
    ("Discussion.2.1","sec003",2,1,[]),
    ("Methods.13.4","sec004",13,4,["H(δ) = 1","H(δ_{90}) = 0.9"]),
]
TERMS=[
    dict(en="networks",zh=["网络"]),
    dict(en="nodes",zh=["节点","结点"]),
    dict(en="links",zh=["边","连边"]),
    dict(en="network measures",zh=["网络指标"]),
    dict(en="critical difference",zh=["临界差异"]),
    dict(en="bibliometric networks",zh=["文献计量网络"]),
    dict(en="effective diameter",zh=["有效直径"]),
    dict(en="hops",zh=["跳数"]),
]


def selected(path):
    root=load_jats(path)
    license_node=root.find(".//license")
    if root.findtext(".//article-id[@pub-id-type='doi']")!=DOI or license_node is None or not any(
            u.rstrip("/").endswith("creativecommons.org/licenses/by/4.0") for u in license_node.attrib.values()):
        raise ValueError("Expected the specified PLOS paper and its CC BY 4.0 statement")
    rows=[]
    differences=[]
    for label,section,paragraph,sentence,fixed in PICKS:
        elem="sec" if section.startswith("sec") else "fig"
        path_to=f".//{elem}[@id='{section}']/"+("caption/" if elem=="fig" else "")+f"p[{paragraph}]"
        block=root.find(path_to)
        def isolate(text):
            # These particular six sentences were checked with the source. Not a general segmenter.
            return re.split(r"(?<=[.])\s+",text)[sentence-1]
        source=isolate(jats_text(block))
        raw=isolate("".join(block.itertext()))
        if source!=raw:
            differences.append(dict(id=label,flat=raw,structured=source))
        rows.append(dict(id=label,locator=f"{path_to} · sentence {sentence}",source=source,fixed=fixed))
    return dict(document=CITE,jats_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                segments=rows,terms=TERMS),differences


if __name__=="__main__":
    manifest,differences=selected(Path(sys.argv[1]))
    print("JATS SHA-256",manifest["jats_sha256"])
    stored=json.loads((HERE/"source.json").read_text(encoding="utf8"))
    assert stored["segments"]==manifest["segments"] and stored["terms"]==manifest["terms"]
    print("Verified",len(manifest["segments"]),"source positions")
    print("Changed by plain text extraction",*[row["id"] for row in differences])

