"""Bind page plans to named text, table and speaker-note slots in a PPTX."""
import argparse
from hashlib import sha256
from pathlib import Path
import posixpath
import re
from xml.dom.minidom import parseString
from zipfile import ZipFile, ZIP_DEFLATED
from story import require, load, save, compile_pages

P="http://schemas.openxmlformats.org/presentationml/2006/main"
D="http://schemas.openxmlformats.org/drawingml/2006/main"
R="http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def children(node, tag, ns=P):
    return list(node.getElementsByTagNameNS(ns,tag))


def parts(path):
    with ZipFile(path) as z:
        require(len(z.namelist())==len(set(z.namelist())), "Ambiguous part names")
        return {f:z.read(f) for f in z.namelist()}


def links(pack, current):
    parent, base=posixpath.split(current)
    rels=posixpath.join(parent,"_rels",base+".rels")
    if rels not in pack:
        return {}
    out={}
    for rel in parseString(pack[rels]).documentElement.childNodes:
        if rel.nodeType!=rel.ELEMENT_NODE or rel.getAttribute("TargetMode")=="External":
            continue
        path=posixpath.normpath(posixpath.join(parent,rel.getAttribute("Target"))).lstrip("/")
        out[rel.getAttribute("Id")] = (rel.getAttribute("Type").split("/")[-1],path)
    return out


def slide_parts(pack):
    pres="ppt/presentation.xml"
    refs=links(pack,pres)
    return [refs[r.getAttributeNS(R,"id")][1] for r in children(parseString(pack[pres]),"sldId")]


def slots(doc):
    answer={}
    for obj in children(doc,"sp"):
        name=children(obj,"cNvPr")[0].getAttribute("name")
        ph=children(obj,"ph")
        body=children(obj,"txBody")
        if body:
            answer.setdefault(name,[]).append(body[0])
            if ph:
                idx=ph[0].getAttribute("idx") or "0"
                answer.setdefault("#"+idx,[]).append(body[0])
    return answer


def inspect(pack):
    paths=slide_parts(pack)
    layouts=sorted(f for f in pack if re.fullmatch(r"ppt/slideLayouts/slideLayout\d+.xml",f))
    return {"layouts":{k:list(slots(parseString(pack[k]))) for k in layouts},
            "slides":[dict(file=k,slots=list(slots(parseString(pack[k]))),
                tables=len(children(parseString(pack[k]),"tbl",D)),links=links(pack,k)) for k in paths]}


def text(node):
    return "".join(t.firstChild.data if t.firstChild else "" for t in children(node,"t",D))


def set_text(body, value):
    fields=children(body,"t",D)
    require(fields, "Slot contains no text run. Seed this slot in a working copy first.")
    for i,field in enumerate(fields):
        while field.firstChild:
            field.removeChild(field.firstChild)
        field.appendChild(body.ownerDocument.createTextNode(value if not i else ""))
    require(text(body)==value, "Text round-trip failure")


def table_rows(doc):
    tables=children(doc,"tbl",D)
    require(len(tables)==1,"Use exactly one native table on an evidence page")
    return [children(r,"tc",D) for r in children(tables[0],"tr",D)]


def note_body(doc):
    for obj in children(doc,"sp"):
        ph=children(obj,"ph")
        if ph and ph[0].getAttribute("type")=="body" and children(obj,"txBody"):
            return children(obj,"txBody")[0]
    raise ValueError("Missing native notes body")


def write_notes(body, page):
    old=children(body,"p",D)
    require(old,"Notes need a paragraph")
    for p in old:
        body.removeChild(p)
    doc=body.ownerDocument
    def child(parent,name,**attrs):
        value=doc.createElementNS(D,"a:"+name)
        for k,v in attrs.items():
            value.setAttribute(k,v)
        parent.appendChild(value)
        return value
    body.setAttribute("xmlns:a",D)
    for kind,value in [("heading","Notes"),("item",page["notes"]),("blank",""),("blank",""),
                       ("heading","Sources"),*(("item",s) for s in page["sources"])]:
        para=child(body,"p")
        if kind=="blank":
            continue
        if kind=="item":
            child(child(para,"pPr",marL="228600",indent="-114300"),"buChar",char="•")
        else:
            child(child(para,"pPr"),"buNone")
        run=child(para,"r")
        child(run,"rPr",b="1" if kind=="heading" else "0")
        child(run,"t").appendChild(doc.createTextNode(value))


def review(pack, plan, populate=False):
    paths=slide_parts(pack)
    require(len(paths)==len(plan["pages"]), "Page count differs. Prepare one slide per planned page.")
    for path,page in zip(paths,plan["pages"],strict=True):
        refs=links(pack,path).values()
        layout,=[p for k,p in refs if k=="slideLayout"]
        notes,=[p for k,p in refs if k=="notesSlide"]
        require(layout in pack and (not page["layout"] or layout==page["layout"]),
                f"Unexpected layout for {path}")
        doc=parseString(pack[path])
        targets=slots(doc)
        assigned=set()
        for role,value in page["fields"].items():
            name=page["slots"].get(role,role)
            require(len(targets.get(name,[]))==1, f"Missing or ambiguous slot {name} for {path}")
            body=targets[name][0]
            require(id(body) not in assigned, f"Slot reused on {path}")
            assigned.add(id(body))
            if populate:
                set_text(body,value)
            require(text(body)==value, f"Changed text in {path}, {role}")
        if page["table"]:
            for cells,values in zip(table_rows(doc),page["table"],strict=True):
                for cell,v in zip(cells,values,strict=True):
                    if populate:
                        set_text(cell,v)
                    require(text(cell)==v,f"Changed cell in {path}: expected {v}")
        note=parseString(pack[notes])
        body=note_body(note)
        if populate:
            write_notes(body,page)
            pack[path]=doc.toxml(encoding="UTF-8")
            pack[notes]=note.toxml(encoding="UTF-8")
        require([text(p) for p in children(body,"p",D)]==["Notes",page["notes"],"","","Sources",*page["sources"]],
                f"Changed notes for {path}")
    return len(paths)


def lineage(pack):
    return {k:sha256(v).hexdigest() for k,v in pack.items() if k.startswith(("ppt/theme/","ppt/slideMasters/","ppt/slideLayouts/","ppt/notesMasters/"))}


def process(template, data, outline, target, verify=False):
    plan=compile_pages(data,outline)
    pack=parts(template)
    identity=lineage(pack)
    require(identity, "No native template parts")
    if not verify:
        review(pack, plan, True)
        target.parent.mkdir(parents=True,exist_ok=True)
        with ZipFile(target,"x",compression=ZIP_DEFLATED) as z:
            for part,payload in pack.items():
                z.writestr(part,payload)
    readback=parts(target)
    require(lineage(readback)==identity,"Master, theme or layout drift")
    require(slide_parts(pack)==slide_parts(readback),"Slide order changed")
    for path in slide_parts(pack):
        require(links(pack,path)==links(readback,path),"Layout or notes linkage changed")
    n=review(readback,plan)
    plan.update(pptx_sha256=sha256(target.read_bytes()).hexdigest(), template_sha256=sha256(template.read_bytes()).hexdigest(),
                unchanged_template_parts=len(identity),editable_pages=n,render_status="pending")
    return plan


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    actions=cli.add_subparsers(dest="cmd",required=True)
    actions.add_parser("inspect").add_argument("template",type=Path)
    for mode in ("build","verify"):
        task=actions.add_parser(mode)
        for key in ("template","facts","outline","deck","report"):
            task.add_argument(key,type=Path)
    args=cli.parse_args()
    if args.cmd=="inspect":
        import json
        print(json.dumps(inspect(parts(args.template)),ensure_ascii=False,indent=2))
    else:
        require(not args.report.exists(),"Use a fresh report path")
        plan=process(args.template,load(args.facts),load(args.outline),args.deck,args.cmd=="verify")
        save(args.report,plan)
        print("Verified pages",plan["editable_pages"],"unchanged template parts",plan["unchanged_template_parts"])

