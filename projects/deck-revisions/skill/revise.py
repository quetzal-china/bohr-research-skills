"""Inspect a PPTX or edit existing text runs in an immutable, evidence-linked revision."""
from pathlib import Path
from xml.dom import minidom
from zipfile import ZipFile, BadZipFile
from hashlib import sha256
from xml.parsers.expat import ExpatError
from posixpath import normpath, dirname, basename, join
from urllib.parse import unquote
import argparse
import json
import re
import shutil
import tempfile

P = "http://schemas.openxmlformats.org/presentationml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def digest(data):
    return sha256(data).hexdigest()


def xml(data):
    if b"<!DOCTYPE" in data.upper():
        raise ValueError("Unsupported document type")
    return minidom.parseString(data)


def children(node, ns, name):
    return [n for n in node.childNodes if n.namespaceURI == ns and n.localName == name]


def one(nodes, name):
    if len(nodes) != 1:
        raise ValueError("Missing or ambiguous " + name)
    return nodes[0]


def links(z, name, kind):
    f = join(dirname(name), "_rels", basename(name) + ".rels")
    if f not in z.namelist():
        return {}
    rel = xml(z.read(f)).documentElement
    result = {}
    for r in rel.childNodes:
        if r.localName != "Relationship" or r.getAttribute("Type") != R + "/" + kind:
            continue
        if r.getAttribute("TargetMode") == "External":
            raise ValueError("External slide relations unsupported")
        target = unquote(r.getAttribute("Target"))
        target = normpath(join(dirname(name), target)).lstrip("/")
        key = r.getAttribute("Id")
        if key in result or target not in z.namelist():
            raise ValueError("Invalid slide relationship")
        result[key] = target
    return result


def parts(z):
    if len(set(z.namelist())) != len(z.namelist()):
        raise ValueError("Duplicate archive members")
    if any(n.lower().startswith("_xmlsignatures/") for n in z.namelist()):
        raise ValueError("Signed presentation needs a separate approval and re-signing workflow")
    main = "ppt/presentation.xml"
    deck = xml(z.read(main))
    targets = links(z, main, "slide")
    seen = set()
    for page, ref in enumerate(deck.getElementsByTagNameNS(P, "sldId"), 1):
        slide = targets[ref.getAttributeNS(R, "id")]
        notes = list(links(z, slide, "notesSlide").values())
        if slide in seen or any(n in seen for n in notes) or len(notes) > 1:
            raise ValueError("Shared slide or speaker note")
        seen.update([slide, *notes])
        yield page, slide, notes[0] if notes else None
    if not seen:
        raise ValueError("No slides in playback list")


def runs(doc, notes):
    for shape in doc.getElementsByTagNameNS(P, "sp"):
        prop = one(shape.getElementsByTagNameNS(P, "cNvPr"), "shape identity")
        placeholder = shape.getElementsByTagNameNS(P, "ph")
        if notes and (not placeholder or placeholder[0].getAttribute("type") != "body"):
            continue
        for text in children(shape, P, "txBody"):
            for paragraph, par in enumerate(children(text, A, "p"), 1):
                for index, run in enumerate(children(par, A, "r"), 1):
                    labels = children(run, A, "t")
                    if len(labels) != 1:
                        continue
                    label = labels[0]
                    if not all(n.nodeType == n.TEXT_NODE for n in label.childNodes):
                        continue
                    yield prop.getAttribute("id"), paragraph, index, label, prop.getAttribute("name")


def contents(label):
    return "".join(t.data for t in label.childNodes)


def paragraph(label):
    node = label.parentNode.parentNode
    return "".join(contents(t) for t in node.getElementsByTagNameNS(A,"t"))


def scan(path):
    raw = path.read_bytes()
    pages = []
    from io import BytesIO
    with ZipFile(BytesIO(raw)) as z:
        for page, slide, notes in parts(z):
            slots = []
            hidden = False
            for layer, part in (("slide", slide), ("notes", notes)):
                if not part:
                    continue
                doc = xml(z.read(part))
                if layer == "slide":
                    hidden = doc.documentElement.getAttribute("show").lower() in {"false","0","off"}
                for sid, p, i, label, name in runs(doc, layer == "notes"):
                    slots.append(dict(target=f"{page}/{layer}/{sid}/{p}/{i}", name=name, old=contents(label), context=paragraph(label)))
            pages.append(dict(page=page, slide=slide, notes=notes, hidden=hidden, slots=slots))
    return {"parent_sha256":digest(raw), "pages":pages}


def bind(root, evidence):
    relative = Path(evidence["file"])
    if relative.is_absolute() or ".." in relative.parts or relative.drive:
        raise ValueError("Use relative evidence under the plan directory")
    src = (root / relative).resolve(strict=True)
    if not src.is_relative_to(root) or not src.is_file():
        raise ValueError("Source outside plan directory")
    raw = src.read_bytes()
    start = evidence["line"]
    lines = raw.decode("utf-8-sig").splitlines()
    if type(start) is not int or not 1 <= start <= len(lines):
        raise ValueError("Invalid evidence line")
    cite = evidence["quote"]
    if evidence.get("sha256") and evidence["sha256"] != digest(raw):
        raise ValueError("Evidence snapshot changed")
    if not isinstance(cite,str) or not cite.strip() or cite not in lines[start-1]:
        raise ValueError("Quote absent from specified source line")
    if re.fullmatch(r"\s*[+−-]?\d+(?:[.,]\d+)?\s*",cite):
        raise ValueError("Cite a labelled measurement or full data row")
    return dict(evidence, sha256=digest(raw))


def replace(doc, edits, notes):
    table = {}
    for sid,p,i,label,_ in runs(doc, notes):
        table.setdefault((sid,str(p),str(i)), []).append(label)
    for edit in edits:
        slot = tuple(edit["target"].split("/")[2:])
        label = one(table.get(slot, []), "run")
        if contents(label) != edit["old"]:
            raise ValueError("Old text mismatch at " + edit["target"])
        value = edit["new"]
        if not isinstance(value,str) or value == edit["old"] or re.search(r"[\x00-\x1f]",value):
            raise ValueError("Provide a changed single-line value")
        while label.firstChild:
            label.removeChild(label.firstChild)
        label.appendChild(doc.createTextNode(value))


def compare(before, after, allowed):
    with ZipFile(before) as a, ZipFile(after) as b:
        if a.namelist() != b.namelist() or b.testzip():
            raise ValueError("Archive members differ or failed CRC")
        changes = []
        for member in a.namelist():
            left, right = a.read(member), b.read(member)
            if member not in allowed:
                if left != right:
                    raise ValueError("Unexpected part difference " + member)
                continue
            expected = xml(left)
            ops, notes = allowed[member]
            replace(expected, ops, notes)
            if expected.toxml() != xml(right).toxml():
                raise ValueError("Part changed outside authorized text runs")
            changes.append(dict(part=member, before=digest(left), after=digest(right)))
        return changes, len(a.namelist())-len(changes)


def revise(source, plan_path, destination):
    plan = json.loads(plan_path.read_text(encoding="utf-8-sig"))
    original = scan(source)
    if plan["parent_sha256"] != original["parent_sha256"]:
        raise ValueError("Parent revision changed. Inspect current file first.")
    if destination.exists():
        raise FileExistsError("Choose a new output directory")
    if not plan["edits"]:
        raise ValueError("No edits requested")
    seen, allowed, changes = set(), {}, []
    pages = original["pages"]
    for edit in plan["edits"]:
        target = edit["target"]
        if target in seen or not re.fullmatch(r"[1-9]\d*/(slide|notes)/\d+/[1-9]\d*/[1-9]\d*",target):
            raise ValueError("Invalid or repeated target")
        seen.add(target)
        number,layer = target.split("/")[:2]
        selected = pages[int(number)-1]
        member = selected[layer]
        slot = one([x for x in selected["slots"] if x["target"] == target],"editable text run")
        if slot["old"] != edit["old"]:
            raise ValueError("Old text mismatch at " + target)
        if edit.get("context",slot["context"]) != slot["context"]:
            raise ValueError("Paragraph context mismatch")
        if selected["hidden"] and edit.get("allow_hidden") is not True:
            raise ValueError("Explicit approval required for a hidden page")
        if not member:
            raise ValueError("No existing notes on page " + number)
        if not edit.get("reason","").strip():
            raise ValueError("Provide the reason for this edit")
        evidence = [bind(plan_path.resolve().parent, item) for item in edit["evidence"]]
        if not evidence:
            raise ValueError("Identify the source or instruction for the edit")
        changes.append({**edit,"context":slot["context"],"evidence":evidence})
        allowed.setdefault(member,([],layer=="notes"))[0].append(edit)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.mkdir()
    with tempfile.TemporaryDirectory(dir=destination) as temp:
        stage = Path(temp)
        pptx = stage/"revision.pptx"
        with ZipFile(source) as original_zip, ZipFile(pptx,"x") as edited:
            for entry in original_zip.infolist():
                data = original_zip.read(entry)
                if entry.filename in allowed:
                    doc = xml(data)
                    replace(doc, *allowed[entry.filename])
                    data = doc.toxml(encoding="UTF-8")
                edited.writestr(entry,data)
        delta, count = compare(source,pptx,allowed)
        if digest(source.read_bytes()) != original["parent_sha256"]:
            raise ValueError("Source changed during editing")
        updated = scan(pptx)
        checks = []
        with ZipFile(pptx) as package:
            chart_parts=[f for f in package.namelist() if f.startswith(("ppt/charts/","ppt/embeddings/"))]
            tables=[m["slide"] for m in pages if xml(package.read(m["slide"])).getElementsByTagNameNS(A,"tbl")]
        for edit in changes:
            for token in sorted(set(re.findall(r"[−+\-]?\d+(?:[.,]\d+)?",edit["old"]))):
                hits = [slot["target"] for pg in updated["pages"] for slot in pg["slots"]
                        if slot["target"] not in seen and re.search(r"(?<![\d.])"+re.escape(token)+r"(?!\d|[.]\d)",slot["old"])]
                checks.append(dict(target=edit["target"],token=token,other_slots=hits))
        report = dict(parent=original["parent_sha256"], revision=updated["parent_sha256"],
                      request=digest(plan_path.read_bytes()), edits=changes, changed_parts=delta,
                      unchanged_parts=count, pages=[dict(page=x["page"], slide=x["slide"],
                      notes=x["notes"], changed=[e["target"] for e in changes if
                      e["target"].startswith(str(x["page"])+"/")]) for x in pages],
                      preview="pending independent render", semantics="requires scientific review",
                      review_numbers=checks, review_chart_parts=chart_parts, review_table_pages=tables)
        (stage/"revision.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
        for f in (pptx,stage/"revision.json"):
            with f.open("rb") as src, (destination/f.name).open("xb") as dst:
                shutil.copyfileobj(src,dst)
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action",required=True)
    for command in ["scan","edit"]:
        job=sub.add_parser(command)
        job.add_argument("deck", type=Path)
        if command=="edit":
            job.add_argument("plan", type=Path)
            job.add_argument("out", type=Path)
    args=parser.parse_args()
    try:
        if args.action=="scan":
            print(json.dumps(scan(args.deck),ensure_ascii=False,indent=2))
        else:
            result=revise(args.deck,args.plan,args.out)
            print("pages",len(result["pages"]),"edits",len(result["edits"]),"unchanged parts",result["unchanged_parts"])
    except (OSError,ValueError,TypeError,IndexError,KeyError,BadZipFile,ExpatError) as err:
        parser.exit(2,f"Revision failed: {err}\n")


if __name__=="__main__":
    main()

