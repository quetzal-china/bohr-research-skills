"""Read-only annotation ledger, Python 3.11+."""
from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import platform
import stat
import unicodedata

try:
    import pymupdf as pdf
except ImportError:
    pdf = None


def clean(s):
    return " ".join(unicodedata.normalize("NFC", s).split())


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def link(info):
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 1024)


def inventory(root, folder=None):
    folder = folder or root
    try:
        paths = sorted(folder.iterdir(), key=lambda p: p.name)
    except OSError as exc:
        yield {"path": folder.relative_to(root).as_posix(), "status": "unreadable_dir", "error": str(exc)}
        return
    for path in paths:
        row = {"path": path.relative_to(root).as_posix()}
        try:
            info = path.lstat()
            row["mode"] = stat.filemode(info.st_mode)
            if link(info):
                row["status"] = "skipped_link"
            elif stat.S_ISDIR(info.st_mode):
                yield from inventory(root, path)
                continue
            elif stat.S_ISREG(info.st_mode):
                row.update(sha256=digest(path), size=info.st_size, status="indexed")
            else:
                row["status"] = "special_file"
        except OSError as exc:
            row.update(status="unreadable", error=str(exc))
        yield row


def highlighted(page, annot, covers=()):
    """Only read glyphs inside individual markup quads, never the union box."""
    vertices = annot.vertices or []
    if annot.type[1] not in {"Highlight", "Underline", "Squiggly", "StrikeOut"}:
        return "", "visual_check"
    if not vertices or len(vertices) % 4:
        return "", "invalid_quads"
    fragments = []
    for i in range(0, len(vertices), 4):
        quad = pdf.Quad(vertices[i:i+4])
        if not quad.is_rectangular or abs(quad.ul.y - quad.ur.y) > 0.5:
            return "", "rotated_or_skewed"
        rect = quad.rect
        if any(cover.contains(rect) for cover in covers):
            return "", "check_visibility"
        lines = []
        for block in page.get_text("rawdict", clip=rect + (-3, -5, 3, 5))["blocks"]:
            for line in block.get("lines", []):
                chars = [c["c"] for span in line["spans"] for c in span["chars"]
                         if pdf.Rect(c["bbox"]).tl + (pdf.Rect(c["bbox"]).br - pdf.Rect(c["bbox"]).tl) * 0.5 in rect]
                if clean("".join(chars)):
                    lines.append(clean("".join(chars)))
        if len(lines) != 1 or "\ufffd" in lines[0]:
            return "", "ambiguous_quad"
        fragments.append(lines[0])
    return " ".join(fragments), "anchored"


def opaque_covers(page, lines):
    """Ignore backgrounds printed behind text. Only consider flat rectangular overlays."""
    if not any(kind == "fill-path" for kind, _ in page.get_bboxlog()):
        return []
    covers = []
    for drawing in page.get_drawings():
        if drawing.get("fill_opacity") != 1 or len(drawing["items"]) != 1:
            continue
        shape = drawing["items"][0]
        if shape[0] != "re":
            continue
        rect = (shape[1] * page.rotation_matrix) & page.rect
        if min(rect.width, rect.height) <= 4 or rect.get_area() > 1_000_000:
            continue
        if not any(shape[1].intersects(line) for line in lines):
            continue
        pix = page.get_pixmap(clip=rect + (1, 1, -1, -1), annots=False, colorspace=pdf.csGRAY)
        if pix.width and pix.height and pix.is_unicolor:
            covers.append(shape[1] + (-.5, -.5, .5, .5))
    return covers


class PDFText(str):
    """Use physical line geometry only where extracted text maps unambiguously."""

    def __new__(cls, page):
        lines = [line for line in map(clean, page.get_text().splitlines()) if line]
        value = super().__new__(cls, " ".join(lines))
        layouts = defaultdict(list)
        for block in page.get_text("dict", flags=pdf.TEXTFLAGS_TEXT)["blocks"]:
            for i, line in enumerate(block.get("lines", [])):
                content = clean("".join(s["text"] for s in line["spans"]))
                if tuple(line["dir"]) == (1, 0):
                    layouts[content].append((block["number"], i, pdf.Rect(line["bbox"])))
        value.lines = []
        value.covers = opaque_covers(page, [r for group in layouts.values() for _, _, r in group])
        start = 0
        for line in lines:
            choices = layouts[line]
            value.lines.append((start, start + len(line), choices[0] if len(choices) == 1 else None))
            start += len(line) + 1
        return value

    def check(self, hit, quote):
        pos = hit["offset"]
        rows = [row for start, end, row in self.lines if start < pos + len(quote) and end > pos]
        if any(row is None for row in rows):
            return "check_pdf_reading_order" if len(rows) > 1 else "anchored"
        hit["line_boxes"] = [list(r) for _, _, r in rows]
        if any(cover.contains(rect) for _, _, rect in rows for cover in self.covers):
            return "check_visibility"
        for (block, i, a), (other, j, b) in zip(rows, rows[1:]):
            overlap = min(a.x1, b.x1) - max(a.x0, b.x0)
            height = max(a.height, b.height)
            if (other != block or j != i + 1 or overlap < .5 * min(a.width, b.width)
                    or not .5 * height <= b.y0 - a.y0 <= 1.65 * height):
                return "check_pdf_reading_order"
        return "anchored"


def read_pdf(path, row, notes):
    if pdf is None:
        row["status"] = "need_pymupdf"
        return []
    with pdf.open(path) as doc:
        if doc.needs_pass:
            row["status"] = "encrypted"
            return []
        row.update(pages=len(doc), permissions=doc.permissions)
        if not doc.permissions & pdf.PDF_PERM_COPY:
            row["status"] = "copy_restricted"
            return []
        row.update(metadata=doc.metadata, no_text=[])
        texts = []
        for number, page in enumerate(doc, 1):
            text = PDFText(page)
            texts.append(text)
            if not text:
                row["no_text"].append(number)
            for annot in page.annots() or []:
                item = {"id": f"{row['sha256']}:p{number}:x{annot.xref}", "path": row["path"],
                        "sha256": row["sha256"], "page": number, "type": annot.type[1],
                        "rect": list(annot.rect), "vertices": annot.vertices, "info": annot.info,
                        "color": annot.colors, "note": annot.info.get("content", ""),
                        "anchor": "visual_check", "quote": ""}
                notes.append(item)
                try:
                    item["quote"], item["anchor"] = highlighted(page, annot, text.covers)
                except Exception as exc:
                    item["error"] = str(exc)
        if row["no_text"]:
            row["status"] = "check_image_pages"
        return texts


def locate(texts, quote, page):
    hits = []
    if not quote:
        return hits
    for number, text in enumerate(texts, 1):
        if page is not None and number != page:
            continue
        start = text.find(quote)
        while start != -1:
            hits.append({"page": number, "offset": start,
                         "context": text[max(0, start-45):start+len(quote)+45]})
            start = text.find(quote, start + 1)
    return hits


def anchor_export(entry, files, pages, origin):
    item = {"id": origin, "export": entry, "anchor": "invalid_entry", "quote": ""}
    if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
        return item
    name = entry["path"]
    row = files.get(name, {})
    item.update(path=name, sha256=row.get("sha256"), note=entry.get("note", ""), type=entry.get("type"))
    if name not in pages:
        item["anchor"] = "missing_or_unsupported_source"
        return item
    page = entry.get("page")
    if page is not None and (type(page) is not int or page < 1):
        return item
    if not isinstance(entry.get("quote"), str) or not clean(entry["quote"]):
        item["anchor"] = "missing_quote"
        return item
    quote = clean(entry["quote"])
    hits = locate(pages[name], quote, page)
    item["matches"] = hits
    if not entry.get("sha256"):
        item["anchor"] = "unbound_version"
    elif entry["sha256"] != item["sha256"]:
        item["anchor"] = "version_changed"
    elif len(hits) != 1:
        item["anchor"] = "ambiguous" if hits else "not_found"
    else:
        text = pages[name][hits[0]["page"] - 1]
        item["anchor"] = text.check(hits[0], quote) if isinstance(text, PDFText) else "anchored"
        if item["anchor"] == "anchored":
            item.update(quote=quote, page=hits[0]["page"])
    return item


def build(root, out, marks=None):
    if link(root.lstat()):
        raise ValueError("Use a regular source directory")
    root = root.resolve(strict=True)
    out = out.resolve()
    if not root.is_dir() or out == root or root in out.parents or out in root.parents:
        raise ValueError("Use separate input and output directories")
    rows = list(inventory(root))
    files = {r["path"]: r for r in rows}
    groups = defaultdict(list)
    notes, pages, issues = [], {}, []
    for row in rows:
        if "sha256" in row:
            groups[row["sha256"]].append(row["path"])
        else:
            issues.append(row["path"])
    for key, names in groups.items():
        try:
            with (root / names[0]).open("rb") as stream:
                is_pdf = b"%PDF-" in stream.read(1024)
        except OSError:
            is_pdf = any(Path(n).suffix.lower() == ".pdf" for n in names)
        extensions = {".pdf"} if is_pdf else {".md", ".txt"}
        name = next((n for n in names if Path(n).suffix.lower() in extensions), names[0])
        row, path = files[name], root / name
        texts = []
        try:
            if is_pdf or path.suffix.lower() == ".pdf":
                texts = read_pdf(path, row, notes)
            elif path.suffix.lower() in {".md", ".txt"}:
                texts = [clean(s) for s in path.read_text(encoding="utf-8-sig").split("\f")]
            else:
                row["status"] = "inventory_only"
            if digest(path) != key:
                raise ValueError("File changed during extraction")
        except Exception as exc:
            row.update(status="read_failed", error=str(exc))
            for item in notes:
                if item["sha256"] == key:
                    item.update(anchor="read_failed", quote="")
            texts = []
        if row["status"] != "indexed":
            issues.append(name)
        for n in names:
            if texts:
                pages[n] = texts
            if n != name:
                files[n].update(status="byte_alias", canonical=name)
    export = None
    if marks:
        raw = marks.read_bytes()
        entries = json.loads(raw.decode("utf-8-sig"))
        if not isinstance(entries, list):
            raise ValueError("Expected a JSON array of annotations")
        export = {"filename": marks.name, "sha256": hashlib.sha256(raw).hexdigest()}
        for i, entry in enumerate(entries):
            notes.append(anchor_export(entry, files, pages, f"{export['sha256']}#/{i}"))
    for item in notes:
        item["aliases"] = groups.get(item.get("sha256"), [])
        if item["anchor"] != "anchored":
            issues.append(item["id"])
    ledger = {"status": "partial" if issues or not notes else "indexed", "review": issues,
              "python": platform.python_version(), "extractor": digest(Path(__file__)),
              "pymupdf": getattr(pdf, "VersionBind", None), "marks": export,
              "files": rows, "annotations": notes,
              "changes": ["created ledger.json and notes.md in a fresh folder; source unchanged"],
              "recovery": "Keep originals. Rebuild in a new folder after resolving listed exceptions."}
    out.mkdir(parents=True, exist_ok=False)
    (out / "ledger.json").write_text(json.dumps(ledger, ensure_ascii=False, indent=2), encoding="utf-8")
    with (out / "notes.md").open("x", encoding="utf-8") as stream:
        for item in notes:
            entry = item.get("export")
            entry = entry if isinstance(entry, dict) else {}
            page = item.get("page")
            label = f"p{page}" if page else "待复核"
            if not page and type(entry.get("page")) is int:
                label += f"（原记录 p{entry['page']}）"
            stream.write(f"## {item['anchor']} · {item.get('path', 'unknown')} · {label}\n\n")
            stream.write(f"    {item['id']}\n\n")
            if not item["quote"] and entry.get("quote"):
                stream.write(f"    原记录引文（仅供核查）: {json.dumps(entry['quote'], ensure_ascii=False)}\n\n")
            for label in ("quote", "note"):
                stream.write(f"    {label}: {json.dumps(item.get(label), ensure_ascii=False)}\n\n")
    return ledger


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, (list, dict)):
        for child in value.values() if isinstance(value, dict) else value:
            yield from strings(child)


def find(ledger, terms, include_review=False, page=None):
    for item in ledger["annotations"]:
        if not include_review and item["anchor"] != "anchored":
            continue
        if page is not None and item.get("page") != page:
            continue
        fields = [item.get(k) for k in ("quote", "note", "type", "path", "aliases", "info")]
        entry = item.get("export")
        if isinstance(entry, dict):
            fields.extend(entry.get(k) for k in ("tags", "entity", "date", "url", "project"))
        if include_review:
            fields.extend([entry, item["anchor"]])
        haystack = "\n".join(strings(fields)).casefold()
        if all(term.casefold() in haystack for term in terms):
            yield item


def changes(ledger, root):
    if link(root.lstat()) or not root.is_dir():
        raise ValueError("Expected an ordinary directory")
    previous = {r["path"]: r.get("sha256") for r in ledger["files"]}
    current = {r["path"]: r.get("sha256") for r in inventory(root)}
    for name in sorted(previous.keys() | current.keys()):
        if name not in current:
            yield name, "missing"
        elif name not in previous:
            yield name, "added"
        elif not current[name] or not previous[name]:
            yield name, "unverified"
        elif current[name] != previous[name]:
            yield name, "changed"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    index = actions.add_parser("build")
    index.add_argument("source", type=Path)
    index.add_argument("output", type=Path)
    index.add_argument("--marks", type=Path)
    query = actions.add_parser("find")
    query.add_argument("ledger", type=Path)
    query.add_argument("terms", nargs="+")
    query.add_argument("--include-review", action="store_true")
    query.add_argument("--page", type=int, help="Physical page of an anchored result")
    check = actions.add_parser("verify")
    check.add_argument("ledger", type=Path)
    check.add_argument("source", type=Path)
    check.add_argument("--marks", type=Path)
    args = parser.parse_args()
    if args.action == "build":
        result = build(args.source, args.output, args.marks)
        print(result["status"], len(result["annotations"]), "annotations,", len(result["review"]), "review items")
    elif args.action == "verify":
        result = json.loads(args.ledger.read_text(encoding="utf-8"))
        diff = dict(changes(result, args.source))
        previous = (result.get("marks") or {}).get("sha256")
        same_export = previous == (digest(args.marks) if args.marks else None)
        print(json.dumps({"changes": diff, "same_export": same_export}, ensure_ascii=False))
        raise SystemExit(int(bool(diff) or not same_export))
    else:
        result = json.loads(args.ledger.read_text(encoding="utf-8"))
        print(json.dumps(list(find(result, args.terms, args.include_review, args.page)), ensure_ascii=False, indent=2))
