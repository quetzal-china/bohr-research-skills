"""Turn explicitly transcribed measurement cells into offline, scoped RDF datasets."""
import argparse
from collections import defaultdict
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re
import uuid

RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
NP = "http://www.nanopub.org/nschema#"
PROV = "http://www.w3.org/ns/prov#"
DC = "http://purl.org/dc/terms/"
XSD = "http://www.w3.org/2001/XMLSchema#"
VOCAB = "https://example.org/measurement-ledger/v1/"
FIELDS = ("source","locator","subject","relation","unit","scope","value","raw","basis")
NUMBER = r"[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)"
ID = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.:-]*")


def text(item):
    return isinstance(item,str) and bool(item.strip()) and not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]",item)


def canonical(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)


def uid(*parts):
    return "urn:uuid:"+str(uuid.uuid5(uuid.NAMESPACE_URL,VOCAB+canonical(parts)))


def validate_source(src):
    if not isinstance(src,dict) or not all(text(src.get(k)) for k in ("key","title","year","version","sha256")):
        return False
    if not re.fullmatch("[0-9]{4}",src["year"]) or not re.fullmatch("[a-f0-9]{64}",src["sha256"]):
        return False
    if not isinstance(src.get("authors"),list) or not src["authors"] or not all(map(text,src["authors"])):
        return False
    return all(k not in src or (text(src[k]) and re.fullmatch(r'https://[^<>"{}|\\^'+chr(96)+r'\s\x00-\x1f]+',src[k]))
               for k in ["url","byline"])


def parse_cell(raw):
    raw=raw.replace("−","-").strip()
    syntaxes=[
        ("scalar",rf"({NUMBER})"),
        ("symmetric",rf"({NUMBER})\s*±\s*({NUMBER})"),
        ("columns",rf"({NUMBER})\s+({NUMBER})\s+({NUMBER})"),
        ("upper_lower",rf"({NUMBER})\s*\+({NUMBER})\s*-({NUMBER})")]
    for kind,pattern in syntaxes:
        match=re.fullmatch(pattern,raw)
        if match:
            values=list(map(Decimal,match.groups()))
            if kind=="symmetric":
                values.append(values[-1])
            if kind=="upper_lower":
                values[1:]=values[1:][::-1]
            return values
    raise ValueError("unrecognized_cell_syntax")


def validate_cell(row):
    if not isinstance(row,dict) or not all(text(row.get(k)) for k in FIELDS):
        return "incomplete_cell"
    if set(row)-set(FIELDS)-{"plus","minus"}:
        return "unmapped_cell_field"
    if not ID.fullmatch(row["relation"]):
        return "relation_code_required"
    if ("minus" in row)!=("plus" in row):
        return "incomplete_uncertainty"
    parts=[row["value"]]+([row["minus"],row["plus"]] if "minus" in row else [])
    if not all(isinstance(x,str) and re.fullmatch(NUMBER,x) for x in parts):
        return "invalid_decimal"
    if any(Decimal(x)<0 for x in parts[1:]):
        return "negative_error_magnitude"
    try:
        if parse_cell(row["raw"])!=list(map(Decimal,parts)):
            return "transcription_mismatch"
    except ValueError as err:
        return str(err)
    return None


def literal(s):
    return json.dumps(s,ensure_ascii=False)


def iri(s):
    return "<"+s+">"


def serialize(src,row):
    node=uid("record",src,row)
    head,assertion,prov,info=(uid(node,kind) for kind in ("head","assertion","provenance","pubinfo"))
    target=uid(node,"measurement")
    source=uid("source",src["sha256"],src["version"])
    subject=uid("local entity",src["sha256"],row["subject"])
    quads=[]
    def add(g,s,p,o):
        quads.append(f"{iri(s)} {iri(p)} {o} {iri(g)} .")
    add(head,node,RDF+"type",iri(NP+"Nanopublication"))
    for label,graph in [("Assertion",assertion),("Provenance",prov),("PublicationInfo",info)]:
        add(head,node,NP+"has"+label,iri(graph))
    add(assertion,subject,VOCAB+"reports/"+row["relation"],iri(target))
    add(assertion,subject,VOCAB+"label",literal(row["subject"]))
    for field in ("scope","unit"):
        add(assertion,target,VOCAB+field,literal(row[field]))
    for field in ("value","minus","plus"):
        if field in row:
            add(assertion,target,VOCAB+field,literal(row[field])+"^^"+iri(XSD+"decimal"))
    add(prov,assertion,PROV+"wasDerivedFrom",iri(source))
    for field in ("locator","raw","basis"):
        add(prov,assertion,VOCAB+field,literal(row[field]))
    add(prov,source,DC+"title",literal(src["title"]))
    add(prov,source,DC+"issued",literal(src["year"])+"^^"+iri(XSD+"gYear"))
    for field in ("version","sha256"):
        add(prov,source,VOCAB+field,literal(src[field]))
    if "url" in src:
        add(prov,source,DC+"source",iri(src["url"]))
    if "byline" in src:
        add(prov,source,VOCAB+"bylineSource",iri(src["byline"]))
    for ordinal,author in enumerate(src["authors"],1):
        add(prov,source,DC+"creator",literal(author))
        add(prov,source,RDF+"_"+str(ordinal),literal(author))
    add(info,node,PROV+"wasAttributedTo",iri(VOCAB+"exporter"))
    add(info,VOCAB+"exporter",RDF+"type",iri(PROV+"SoftwareAgent"))
    add(info,node,VOCAB+"state",literal("offline draft / source reading required"))
    return node,"\n".join(sorted(set(quads)))+"\n"


def compile_records(packet,reference=None):
    approved=None
    if reference is not None:
        refs,problems=compile_records(reference)
        if problems or not refs:
            raise ValueError("Review the reference ledger first")
        approved={(v["source"]["key"],v["cell"]["locator"]):v for v in refs.values()}
    if not isinstance(packet,dict) or not isinstance(packet.get("cells"),list) or not isinstance(packet.get("sources"),list):
        raise ValueError("Provide sources and cells arrays")
    declarations=defaultdict(list)
    groups=defaultdict(list)
    review=[]
    for i,src in enumerate(packet["sources"]):
        if not validate_source(src):
            review.append({"source_index":i,"reason":"incomplete_source"})
        if isinstance(src,dict) and text(src.get("key")):
            declarations[src["key"]].append(src)
    for i,row in enumerate(packet["cells"]):
        reason=validate_cell(row)
        if not reason:
            linked=declarations[row["source"]]
            if len(linked)!=1 or not validate_source(linked[0]):
                reason="source_missing_or_ambiguous"
        if not reason and approved is not None:
            ref=approved.get((row["source"],row["locator"]))
            if not ref:
                reason="locator_not_in_reference"
            elif ref["source"]!=linked[0]:
                reason="source_revision_mismatch"
            elif ref["cell"]!=row:
                reason="reference_cell_mismatch"
        if reason:
            review.append({"cell_index":i,"reason":reason})
            continue
        groups[(linked[0]["sha256"],linked[0]["version"],row["locator"])].append((i,row))
    records={}
    for group in groups.values():
        if len({canonical(row) for _,row in group})!=1:
            review.extend({"cell_index":i,"reason":"conflict_at_same_cell"} for i,_ in group)
            continue
        i,row=group[0]
        src=declarations[row["source"]][0]
        node,payload=serialize(src,row)
        records[node]=dict(cell_indices=[n for n,_ in group],cell=row,source=src,graph=payload)
    return records,review


def write(packet,output,reference=None):
    records,review=compile_records(packet,reference)
    output.mkdir(parents=True,exist_ok=False)
    index=[]
    for node,record in sorted(records.items()):
        path=output/(node.split(":")[-1]+".nq")
        data=record.pop("graph").encode("utf8")
        path.write_bytes(data)
        index.append(dict(id=node,file=path.name,sha256=sha256(data).hexdigest(),**record))
    result=dict(case_id=packet.get("case_id"),reference_sha256=sha256(canonical(reference).encode()).hexdigest() if reference is not None else None,
                status="partial" if review else "ok" if index else "empty",
                records=index,review=review,scope="Offline serialization only; no semantic or publication guarantee.")
    (output/"index.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")
    return result


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("packet",type=Path)
    cli.add_argument("output",type=Path)
    cli.add_argument("--reference",type=Path,help="Compare with independently reviewed ledger")
    args=cli.parse_args()
    try:
        packet=json.loads(args.packet.read_text(encoding="utf-8-sig"))
        result=write(packet,args.output,json.loads(args.reference.read_text(encoding="utf-8-sig")) if args.reference else None)
    except (ValueError,TypeError,KeyError,OSError) as exc:
        cli.exit(2,f"Cannot export: {exc}\n")
    print(result["status"],len(result["records"]),"records",len(result["review"]),"review")


if __name__=="__main__":
    main()

