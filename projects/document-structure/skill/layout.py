"""Order born-digital scientific PDFs, retaining original line and span coordinates."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import median
import shutil
import subprocess
import xml.etree.ElementTree as ET


def order(blocks, width, height):
    """Column-major within horizontal bands. Unresolved mixed geometry retains native order."""
    margin = {b["id"] for b in blocks if b["role"] in {"folio", "running_matter"}}
    body = [b for b in blocks if b["id"] not in margin]
    front = [b for b in body if b["role"] in {"title_candidate", "byline_candidate"}]
    front_ids = {b["id"] for b in front}
    body = [b for b in body if b["id"] not in front_ids]
    warnings = []
    if not body:
        warnings.append("no_readable_body")
    def far_side(b):
        x0, _, x1, _ = b["box"]
        if x1 <= width * .508:
            return "left"
        if x0 >= width * .492:
            return "right"
        return "across"
    # Only well-separated horizontal prose establishes the page layout.
    left, right = [[b for b in body if b["role"] == "text" and b["weight"] >= 44
                    and far_side(b) == side and b["box"][2] - b["box"][0] >= .20*width]
                   for side in ("left", "right")]
    native = [b["id"] for b in body]
    anchors={b["id"] for b in left+right}
    def crossed(group):
        side = [far_side(b) for b in group if b["id"] in anchors]
        return "right" in side and "left" in side[side.index("right"):]
    def reorder(group):
        if not crossed(group):
            return [b["id"] for b in group]
        return [b["id"] for side in (True,False) for b in group
                if ((b["box"][0]+b["box"][2])/2 < cut)==side]
    def finish(ids, method):
        if Counter(ids + [b["id"] for b in front] + list(margin)) != Counter(b["id"] for b in blocks):
            raise ValueError("Reading order changed the set of source blocks")
        return {"method": method, "reading_order": [b["id"] for b in front] + ids,
                "margins": [b["id"] for b in blocks if b["id"] in margin],
                "moved": sum(a != b for a,b in zip(ids, native)), "review": warnings}
    if len(body)>2500:
        warnings.append("dense_geometry")
        return finish(native,"native_uncertain")
    if not left or not right:
        return finish(native, "native")
    gutter_left = max(b["box"][2] for b in left)
    gutter_right = min(b["box"][0] for b in right)
    overlap = min(max(b["box"][3] for b in side) for side in (left,right)) - max(
        min(b["box"][1] for b in side) for side in (left,right))
    if gutter_right - gutter_left < width * .009 or overlap < height * .08:
        warnings.append("weak_column_evidence")
        return finish(native, "native_uncertain")
    cut = (gutter_left + gutter_right) / 2
    wide, narrow = [], []
    for block in body:
        x,top,x2,bottom=block["box"]
        if x < cut < x2 and x2-x > width*.51:
            wide.append(block)
        else:
            narrow.append(block)
    # A crossing block surrounded by parallel prose is not a safe divider.
    for b in wide:
        if any(min(q["box"][3], b["box"][3]) - max(q["box"][1], b["box"][1]) > 4
               for q in left + right):
            warnings.append("overlapping_spanner:"+b["id"])
            return finish(native, "native_uncertain")
    # One horizontal run of small cells crossing the gutter can be a wide table.
    # Keep its row order rather than splitting it into two unrelated columns.
    cells=sorted((b["box"][1],b["box"][0],b["box"][2]) for b in narrow
                 if b["box"][2]-b["box"][0]<width*.18 and b["weight"]<28)
    run=[]
    for y,x,x2 in cells:
        if run and y-run[0][0]>2:
            run=[]
        run.append((y,x,x2))
        if len(run)>=4 and min(t[1] for t in run)<cut-width*.1 and max(t[2] for t in run)>cut+width*.1:
            warnings.append("wide_table_candidate")
            return finish(native,"native_uncertain")
    if not crossed(body):
        result=finish(native,"two_columns_native")
        result.update(cut=cut,gutter=[gutter_left,gutter_right],spanning_ids=[b["id"] for b in wide])
        return result
    separators = sorted(wide,key=lambda b:b["box"][1])
    ids = []
    def flush(group):
        # Keep native order within a column to avoid scrambling inline mathematics.
        ids.extend(reorder(group))
    for span in separators:
        before = [x for x in narrow if x["box"][1] < span["box"][1]]
        flush(before)
        narrow = [x for x in narrow if x["box"][1] >= span["box"][1]]
        ids.append(span["id"])
    flush(narrow)
    result = finish(ids, "two_columns")
    result.update(cut=cut, gutter=[gutter_left,gutter_right], spanning_ids=[b["id"] for b in separators])
    return result


def role_for(text, box, size, bold, width, height, typical, number):
    x,y,x2,y2=box
    value=" ".join(text.split())
    margin = y2 < height*.09 or y > height*.90
    if margin and abs((x+x2)/2-width/2)<.09*width and re.fullmatch(r"[-–—]?\s*\d{1,6}\s*[-–—]?", value):
        return "folio"
    if margin and (re.match(r"Proceedings of |arXiv:|©\s*\d{4}",value) or (y>.95*height and size<.88*typical)):
        return "running_matter"
    if re.match(r"^(Table|Tab\.|Figure|Fig\.|表|图)\s*[A-Z]?\d+[.:：\s]",value,re.I):
        return "caption"
    if re.fullmatch(r"(abstract|摘要|references|bibliography|参考文献|acknowledg[e]?ments)[:：.]?",value,re.I):
        return "section"
    if number==1 and y < .24*height and size>1.17*typical:
        return "title_candidate"
    if bold and len(value)<150 and re.match(r"^(\d+(\.\d+)*|[A-Z])\s+\S",value):
        return "section"
    if re.fullmatch(r"\(\d+[a-z]?\)",value):
        return "equation_number_candidate"
    if size<.91*typical and y>.64*height and re.match(r"^(\d+|[*†‡])\s*\D",value):
        return "footnote_candidate"
    return "text"


def parse_page(page, pdf):
    number=page.number+1
    data=page.get_text("dict",flags=pdf.TEXTFLAGS_TEXT,sort=False)
    width,height=data["width"],data["height"]
    sizes=[s["size"] for b in data["blocks"] for line in b.get("lines",[])
           for s in line["spans"] if len(s["text"])>=6]
    typical=median(sizes) if sizes else 10
    blocks=[]
    flags=[]
    for block in data["blocks"]:
        bid=f"p{number}.b{block['number']}"
        lines=[]
        for j,line in enumerate(block.get("lines",[]),1):
            spans=[{k:s[k] for k in ("text","bbox","font","size","flags","origin")}
                   for s in line["spans"]]
            value="".join(s["text"] for s in spans)
            name=f"{bid}.l{j}"
            if abs(line["dir"][1]) > .05 or line["dir"][0]<0:
                flags.append("direction:"+name)
            if "\ufffd" in value or any(ord(c)<32 and not c.isspace() for c in value):
                flags.append("inspect_encoding:"+name)
            lines.append(dict(id=name,box=line["bbox"],direction=line["dir"],text=value,spans=spans))
        if not lines:
            continue
        text="\n".join(l["text"] for l in lines)
        spans=[s for l in lines for s in l["spans"]]
        size=median(s["size"] for s in spans) if spans else typical
        bold=any(s["flags"] & 16 for s in spans)
        box=block["bbox"]
        role=role_for(text,box,size,bold,width,height,typical,number)
        blocks.append(dict(id=bid,role=role,box=box,lines=lines,
                           weight=sum(c.isalpha() for c in text)))
    if number==1 and any(b["role"]=="title_candidate" for b in blocks):
        abstract=next((b for b in blocks if b["role"]=="section" and
                       b["lines"][0]["text"].strip().lower().rstrip(":：") in {"abstract","摘要"}),None)
        if abstract:
            for b in blocks:
                if b["role"]=="text" and b["box"][3] <= abstract["box"][1] and b["box"][1]<height*.35:
                    b["role"]="byline_candidate"
    layout=order(blocks,width,height)
    layout["review"].extend(flags)
    if page.rotation:
        layout["review"].append("page_rotation")
    images=[{"pixel_width":img["width"],"pixel_height":img["height"],"box":img["bbox"]}
            for img in page.get_image_info()]
    if images:
        layout["review"].append("inspect_images_and_captions")
    return dict(page=number,width=width,height=height,rotation=page.rotation,
                blocks=blocks,images=images,**layout)


def from_poppler(raw):
    """Read trusted pdftotext -bbox-layout XHTML. Offending control characters stay traceable."""
    replacements=[]
    def mark(match):
        replacements.append([match.start(),match[0][0]])
        return "�".encode()
    clean=re.sub(rb"[\x00-\x08\x0b\x0c\x0e-\x1f]",mark,raw)
    if b"<!ENTITY" in clean:
        raise ValueError("Entity declarations not accepted")
    root=ET.fromstring(clean)
    report=dict(reader="pdftotext -bbox-layout",xhtml_sha256=sha256(raw).hexdigest(),
                replaced_control_bytes=replacements,pages=[])
    def box(node):
        return [float(node.attrib[k]) for k in ("xMin","yMin","xMax","yMax")]
    for i,page in enumerate(root.iterfind(".//{*}page"),1):
        width,height=float(page.attrib["width"]),float(page.attrib["height"])
        blocks=[]
        heights=[box(line)[3]-box(line)[1] for line in page.iterfind(".//{*}line")]
        typical=median(heights) if heights else 10
        flags=[]
        for j,block in enumerate(page.iterfind(".//{*}block")):
            bid=f"p{i}.b{j}"
            lines=[]
            for k,line in enumerate(block.iterfind("{*}line"),1):
                words=[dict(text=w.text or "",bbox=box(w)) for w in line.iterfind("{*}word")]
                value=" ".join(w["text"] for w in words)
                name=f"{bid}.l{k}"
                if "�" in value:
                    flags.append("inspect_encoding:"+name)
                lines.append(dict(id=name,box=box(line),text=value,words=words))
            if not lines:
                flags.append("empty_block:"+bid)
                continue
            text="\n".join(l["text"] for l in lines)
            size=median(l["box"][3]-l["box"][1] for l in lines)
            role=role_for(text,box(block),size,size>1.05*typical,width,height,typical,i)
            blocks.append(dict(id=bid,role=role,box=box(block),lines=lines,weight=sum(c.isalpha() for c in text)))
        if i==1:
            abstract=next((b for b in blocks if b["role"]=="section" and
                           b["lines"][0]["text"].strip().lower().rstrip(":：") in {"abstract","摘要"}),None)
            if abstract:
                for b in blocks:
                    if b["role"]=="text" and b["box"][3] <= abstract["box"][1] and b["box"][1]<height*.35:
                        b["role"]="byline_candidate"
        layout=order(blocks,width,height)
        layout["review"].extend(flags)
        report["pages"].append(dict(page=i,width=width,height=height,blocks=blocks,**layout))
    if not report["pages"]:
        raise ValueError("No pages in Poppler XML")
    report.update(page_count=len(report["pages"]),status="partial" if replacements or any(
        p["review"] for p in report["pages"]) else "text_extracted")
    return report


def preflight(info):
    if info.returncode:
        return "restricted" if b"password" in info.stderr.lower() else "unreadable"
    match=re.search(rb"(?im)^Encrypted:\s*(yes|no)\b([^\r\n]*)",info.stdout)
    if not match:
        return "unverified_permissions"
    if match[1].lower()==b"no" or re.search(rb"(?i)\bcopy:\s*yes\b",match[2]):
        return None
    return "restricted"


def extract(path,engine="auto"):
    if engine!="pymupdf" and shutil.which("pdftotext") and shutil.which("pdfinfo"):
        try:
            info=subprocess.run(["pdfinfo",str(path.resolve())],capture_output=True,timeout=45)
            state=preflight(info)
            if state:
                return dict(status=state,pages=[],reason="Check file readability and permission to copy.")
            proc=subprocess.run(["pdftotext","-bbox-layout","-enc","UTF-8",str(path.resolve()),"-"],
                                capture_output=True,timeout=180)
            if proc.returncode:
                return dict(status="restricted" if proc.returncode==3 else "unreadable",pages=[],
                            reason=proc.stderr.decode("utf8","replace")[:400])
            result=from_poppler(proc.stdout)
            result.update(filename=path.name,sha256=sha256(path.read_bytes()).hexdigest())
            if proc.stderr:
                result.update(status="partial",reader_warnings=proc.stderr.decode("utf8","replace")[:600])
            return result
        except (OSError,ValueError,ET.ParseError,subprocess.TimeoutExpired,KeyError) as err:
            return dict(status="unreadable",reason=str(err),pages=[])
    if engine=="poppler":
        return dict(status="unavailable",reason="Poppler pdftotext and pdfinfo are needed",pages=[])
    try:
        import pymupdf as pdf
    except ImportError:
        return {"status":"unavailable","reason":"Install Poppler pdftotext or PyMuPDF","pages":[]}
    report=dict(filename=path.name,sha256=sha256(path.read_bytes()).hexdigest(),pages=[],
                reader=pdf.VersionBind,extract_errors=[])
    try:
        with pdf.open(path,filetype="pdf") as doc:
            if doc.needs_pass or not doc.permissions & pdf.PDF_PERM_COPY:
                return dict(report,status="restricted",reason="No access to text. Request an authorized copy.")
            report.update(page_count=len(doc),bookmarks=doc.get_toc())
            for page in doc:
                try:
                    report["pages"].append(parse_page(page,pdf))
                except (RuntimeError,ValueError,KeyError,IndexError) as error:
                    report["extract_errors"].append({"page":page.number+1,"error":str(error)})
    except (RuntimeError,ValueError,pdf.FileDataError) as error:
        return dict(report,status="partial" if report["pages"] else "unreadable",reason=str(error))
    report["status"]=("partial" if report["extract_errors"] or not report["pages"] or
                      any(p["review"] for p in report["pages"]) else "text_extracted")
    return report


def transcript(report):
    """Plain-text navigation aid. Equation and table data remain in the detailed JSON."""
    for page in report["pages"]:
        blocks={b["id"]:b for b in page["blocks"]}
        yield f"=== PDF {page['page']} / {page['method']} ==="
        if page["review"]:
            yield "Review: "+", ".join(page["review"])
        for group in ("reading_order","margins"):
            if group=="margins" and page[group]:
                yield "=== Margin candidates ==="
            for key in page[group]:
                b=blocks[key]
                yield f"[{key} {b['role']}]"
                for line in b["lines"]:
                    yield line["text"]
                yield ""


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--engine",choices=["poppler","pymupdf","auto"],default="auto")
    p.add_argument("pdf",type=Path)
    p.add_argument("out",type=Path,help="New JSON output")
    p.add_argument("--text",type=Path,help="Optional new plain text navigation file")
    args=p.parse_args()
    if args.text and (args.text.resolve()==args.out.resolve() or args.text.exists()):
        p.error("Choose a new and separate path for text")
    try:
        report=extract(args.pdf,args.engine)
        args.out.parent.mkdir(parents=True,exist_ok=True)
        with args.out.open("x",encoding="utf8") as f:
            json.dump(report,f,ensure_ascii=False)
        if args.text:
            args.text.parent.mkdir(parents=True,exist_ok=True)
            with args.text.open("x",encoding="utf8") as f:
                for line in transcript(report):
                    print(line,file=f)
    except (ValueError,OSError) as e:
        p.error(str(e))
    print(report["status"],len(report["pages"]),report.get("reason",""))
    if not report["pages"]:
        raise SystemExit(2)


if __name__=="__main__":
    main()

