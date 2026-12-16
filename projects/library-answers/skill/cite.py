"""Question-to-evidence ledger. Read only the files authorized in a work order."""
import argparse
import csv
from hashlib import sha256
import io
import json
from pathlib import Path, PurePosixPath
import re
import stat
import unicodedata
from xml.etree import ElementTree as ET
import zipfile


def norm(text):
    return " ".join(unicodedata.normalize("NFC", text).split())


def indexed(text):
    return unicodedata.normalize("NFKC", norm(text)).casefold()


def guarded(path):
    attrs = path.lstat()
    return stat.S_ISLNK(attrs.st_mode) or (getattr(attrs, "st_file_attributes", 0) & 1024)


def path_for(root, name):
    parts = PurePosixPath(name)
    if (not parts.parts or parts.is_absolute() or parts.as_posix() != name
            or ".." in parts.parts or "\\" in name or ":" in name):
        raise ValueError("invalid_path")
    here = root
    for part in parts.parts:
        here /= part
        if guarded(here):
            raise ValueError("link_skipped")
    if not here.is_file() or not here.resolve().is_relative_to(root):
        raise ValueError("not_regular")
    return here


def extract(raw, suffix):
    """Never join text across physical pages, paragraphs, cells or PDF blocks."""
    if raw.startswith(b"%PDF-") or suffix == ".pdf":
        try:
            import pymupdf
        except ImportError:
            raise ValueError("pdf_reader_unavailable")
        with pymupdf.open(stream=raw, filetype="pdf") as doc:
            if doc.needs_pass:
                raise ValueError("protected_pdf")
            for n, page in enumerate(doc, 1):
                blocks = [b for b in page.get_text("blocks") if b[6] == 0 and norm(b[4])]
                if not blocks:
                    yield f"p{n}", ""
                for b in blocks:
                    yield f"p{n}.b{b[5]+1}", norm(b[4])
        return
    if suffix == ".docx":
        with zipfile.ZipFile(io.BytesIO(raw)) as doc:
            entry = doc.getinfo("word/document.xml")
            if entry.file_size > 30_000_000:
                raise ValueError("xml_limit")
            xml = ET.fromstring(doc.read(entry))
        ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        for i, p in enumerate(xml.iter(ns+"p"), 1):
            value = "".join((e.text or "") if e.tag == ns+"t" else " " if e.tag in
                            {ns+"br", ns+"tab"} else "" for e in p.iter())
            if norm(value):
                yield f"body.para{i}", norm(value)
        return
    if suffix not in {".txt",".md",".csv",".tsv",".json",".jsonl",".bib",".ris"}:
        raise ValueError("unsupported_format")
    text = raw.decode("utf-8-sig")
    if "\0" in text:
        raise ValueError("binary")
    if suffix in {".csv", ".tsv"}:
        reader = csv.reader(io.StringIO(text), delimiter="," if suffix == ".csv" else "\t")
        for i, row in enumerate(reader, 1):
            for j, v in enumerate(row, 1):
                if norm(v):
                    yield f"r{i}.c{j}", norm(v)
        return
    for page, body in enumerate(text.split("\f"), 1):
        for pos, line in enumerate(body.splitlines(), 1):
            if norm(line):
                yield f"p{page}.l{pos}", norm(line)


def load(root, files):
    inventory, segments, seen = {}, {}, {}
    for name, meta in sorted(files.items()):
        row = inventory[name] = {"access": "not_granted", "state": "skipped"}
        if meta.get("read") is not True:
            continue
        row.update(access="granted", revision=meta.get("revision"), edition=meta.get("edition"),
                   source=meta.get("source"), metadata=meta.get("metadata", {}),
                   type=PurePosixPath(name).suffix.lower())
        try:
            path = path_for(root, name)
            row.update(mode=stat.filemode(path.stat().st_mode), size=path.stat().st_size)
            if row["size"] > 50_000_000:
                raise ValueError("file_limit")
            raw = path.read_bytes()
            digest = row["sha256"] = sha256(raw).hexdigest()
            if meta.get("sha256") and meta["sha256"] != digest:
                raise ValueError("hash_changed")
            kind = ".pdf" if raw.startswith(b"%PDF-") else row["type"]
            if (digest, kind) in seen:
                original = seen[digest, kind]
                row["alias_of"] = original
                blocks = segments[original]
                row["empty_pages"] = inventory[original]["empty_pages"]
            else:
                parts = list(extract(raw, kind))
                row["empty_pages"] = [k for k,t in parts if not t]
                blocks = {k:t for k,t in parts if t}
                if not blocks:
                    raise ValueError("no_text")
                seen[digest, kind] = name
            segments[name] = blocks
            row.update(state="partial" if row["empty_pages"] else "ready", blocks=len(blocks))
        except (OSError, KeyError, ValueError, RuntimeError, ET.ParseError, UnicodeError,
                zipfile.BadZipFile, csv.Error) as exc:
            row.update(state="unavailable", reason=(str(exc) if type(exc) is ValueError
                                                   and re.fullmatch("[a-z_]+",str(exc))
                                                   else type(exc).__name__))
    editions = {}
    for name in segments:
        row = inventory[name]
        if row["edition"]:
            editions.setdefault(row["sha256"],set()).add(row["edition"])
    for name in segments:
        row = inventory[name]
        if len(editions.get(row["sha256"],set())) > 1:
            row["state"] = "edition_conflict"
    return inventory, segments


def matches(text, quote):
    """Protect detached signs and partial numeric substrings from accidental citation."""
    start = 0
    while True:
        index = text.find(quote, start)
        if index == -1:
            return
        start = index + 1
        left, right = text[:index], text[index+len(quote):]
        if quote[0].isdigit() and re.search(r"(\d|[+−\-<>≤≥]\s*|\d[.,]\s*)$",left):
            continue
        if quote[-1].isdigit() and re.match(r"(\d|[.,]\d)",right):
            continue
        yield index


def anchor(ref, inventory, segments, permitted):
    name = ref["path"]
    if name not in permitted or name not in segments:
        return {"state":"outside_scope_or_unavailable"}
    info = inventory[name]
    if info["state"] == "edition_conflict":
        return {"state":"edition_conflict"}
    for field in ("edition", "revision", "sha256"):
        if field in ref and ref[field] != info[field]:
            return {"state":"mismatch_"+field}
    target = norm(ref["quote"])
    if not target:
        return {"state":"missing_quote"}
    for field in ("value", "gain"):
        if field in ref and (not norm(str(ref[field]))
                             or not any(True for _ in matches(target, norm(str(ref[field]))))):
            return {"state":field+"_not_in_quote"}
    found = [(loc, at) for loc, text in segments[name].items()
             if loc == ref.get("at", loc)
             for at in matches(text,target) if at == ref.get("offset",at)]
    if len(found) != 1:
        return {"state":"ambiguous" if found else "not_found", "count":len(found)}
    loc, at = found[0]
    extra = {}
    if "value" in ref:
        extra["measurement"] = {
            "key":[ref.get("work"),info["edition"],ref.get("metric"),ref.get("split"),
                   ref.get("baseline"),info["sha256"],loc,at],
            "value":ref["value"],"gain":ref.get("gain")}
    return {"state":"located","path":name,"at":loc,"offset":at,"quote":target,**extra,
            "sha256":info["sha256"],"source":info["source"],"edition":info["edition"],
            "revision":info["revision"]}


def search(terms, inventory, segments, permitted):
    query = list(dict.fromkeys(indexed(t) for t in terms if indexed(t)))
    index = {}
    for name in sorted(permitted & segments.keys()):
        info = inventory[name]
        for loc, block in segments[name].items():
            text = indexed(block)
            hit = [t for t in query if t in text]
            if not hit:
                continue
            key = (info["sha256"], loc, block)
            if key in index:
                index[key]["paths"].append(name)
                continue
            at = min(text.find(t) for t in hit)
            index[key] = dict(paths=[name], at=loc, matched=hit, all_terms=len(hit)==len(query),
                              excerpt=block[max(0,at-60):at+190],sha256=info["sha256"])
    return sorted(index.values(), key=lambda h:(-len(h["matched"]),h["paths"][0],h["at"]))


def process(root, plan):
    if guarded(root) or not root.is_dir():
        raise ValueError("invalid_root")
    inventory, segments = load(root.resolve(), plan["files"])
    if len({q["id"] for q in plan["questions"]}) != len(plan["questions"]):
        raise ValueError("ambiguous_question_id")
    questions = []
    for q in plan["questions"]:
        permitted = set(q.get("scope", inventory))
        hits = search(q["terms"], inventory, segments, permitted)
        omissions = sorted(permitted - segments.keys())
        answers, checks = [], []
        claims = q.get("claims", [])
        if len({c["id"] for c in claims}) != len(claims):
            raise ValueError("ambiguous_claim_id")
        for claim in claims:
            proofs = [anchor(r,inventory,segments,permitted) for r in claim["refs"]]
            record = {"id":claim["id"],"proofs":proofs}
            if proofs and all(p["state"]=="located" for p in proofs):
                record.update(state="linked",statement=claim["statement"])
                answers.append(record)
            else:
                record["state"]="review"
            checks.append(record)
        state = ("evidence_linked" if answers else "candidates_only" if hits else "no_match")
        if not answers and not permitted.intersection(segments):
            state = "no_readable_sources"
        editions = sorted({str(inventory[name]["edition"]) for hit in hits for name in hit["paths"]
                           if inventory[name]["edition"]})
        questions.append(dict(id=q["id"],question=q["question"],terms=q["terms"],scope=sorted(permitted),
                              matched_editions=editions,
                              state=state,hits=hits,omissions=omissions,checks=checks,
                              linked_claims=[r["id"] for r in answers],missing=q.get("missing",[]),
                              conflict=q.get("conflict",False)))
    plan_id = sha256(json.dumps(plan, sort_keys=True, ensure_ascii=False).encode("utf8")).hexdigest()
    return {"plan_sha256":plan_id,"inventory":inventory, "questions":questions,
            "incomplete":(not questions or any(f["state"]!="ready" for f in inventory.values())
                          or any(q["state"]!="evidence_linked" or q["missing"] or q["conflict"]
                                 or any(c["state"]!="linked" for c in q["checks"]) for q in questions)),
            "limit":"Only literal citation anchors are verified. Review meaning and permission to disclose."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("plan",type=Path)
    parser.add_argument("report",type=Path)
    parser.add_argument("--verify",action="store_true")
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text(encoding="utf-8-sig"))
    report = process(args.root,plan)
    if args.verify:
        if report != json.loads(args.report.read_text(encoding="utf-8-sig")):
            parser.error("Changed evidence or plan results. Build a fresh report.")
        print("Replayed inventory, searches and citation anchors")
        return
    if args.root.resolve() in args.report.resolve().parents:
        parser.error("Keep the output outside the source library")
    args.report.parent.mkdir(parents=True,exist_ok=True)
    with args.report.open("x",encoding="utf8") as f:
        json.dump(report,f,ensure_ascii=False,indent=2)
    print("files",len(report["inventory"]),"questions",len(report["questions"]),
          "incomplete",report["incomplete"])


if __name__ == "__main__":
    main()

