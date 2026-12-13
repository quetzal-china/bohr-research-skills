"""Translate unambiguous CSL-JSON records into auditable library inventory entries."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
import hashlib
from html import unescape
import json
from pathlib import Path
import re
import shutil
import stat
import subprocess
import unicodedata

MAX_FRONT_LINES = 48
MAX_TEXT_BYTES = 16384
DOI_VALUE = r"10\.\d{4,9}/[-._;()/:A-Z0-9]+"
ARXIV_VALUE = r"(?:\d{4}\.\d{4,5}|[a-z.-]+/\d{7})(?:v\d+)?"
DOI_LINE = re.compile(rf"^(?:DOI\s*:\s*|https?://(?:dx\.)?doi\.org/)({DOI_VALUE})\s*$", re.I)
ARXIV_LINE = re.compile(rf"^arXiv\s*:\s*({ARXIV_VALUE})(?:\s+\[[^\]]+\](?:\s+[^\n]+)?)?\s*$", re.I)
ARXIV_URL = re.compile(rf"^https?://(?:www\.)?arxiv\.org/(?:abs|pdf)/({ARXIV_VALUE})(?:\.pdf)?/?$", re.I)
BODY = re.compile(
    r"^(?:(?:\d+(?:\.\d+)*\.?\s+)?(?:introduction|references|bibliography|literature cited)"
    r"\s*(?:[:：.]|$)|(?:abstract|摘要|参考文献)(?:\s|[:：.]|$))", re.I
)
CSL_KINDS = {"article-journal": "paper", "journal-article": "paper",
             "paper-conference": "conference", "thesis": "thesis",
             "dataset": "data", "software": "code"}


@dataclass(frozen=True)
class Record:
    fields: dict
    index: int
    keys: tuple[str, ...]

    @property
    def title(self):
        return str(self.fields.get("title", ""))

    def display(self):
        return {"index": self.index, "id": self.fields.get("id"), "title": self.title,
                "keys": self.keys}


def words(value):
    value = unescape(re.sub(r"<[^>]+>", "", value))
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", value).casefold()))


def normalize_doi(value):
    if isinstance(value, str):
        value = re.sub(r"^(?:doi\s*:\s*|https?://(?:dx\.)?doi\.org/)", "", value.strip(), flags=re.I)
        if re.fullmatch(DOI_VALUE, value, re.I):
            return value.lower()
    return None


def parse_records(path):
    raw = path.read_bytes()
    items = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(items, list) or any(not isinstance(item, dict) for item in items):
        raise ValueError("Export CSL-JSON as an array of bibliographic records")
    records = []
    for index, fields in enumerate(items):
        keys = []
        if doi := normalize_doi(fields.get("DOI")):
            keys.append("doi:" + doi)
        url = fields.get("URL")
        if isinstance(url, str) and (match := ARXIV_URL.fullmatch(url.strip())):
            keys.append("arxiv:" + match[1].lower())
        records.append(Record(fields, index, tuple(keys)))
    return records, hashlib.sha256(raw).hexdigest()


def front_text(path):
    if path.suffix.lower() == ".pdf":
        if (program := shutil.which("pdftotext")) is None:
            return None, "pdftotext_not_available"
        result = subprocess.run(
            [program, "-f", "1", "-l", "1", "-enc", "UTF-8", "-raw", str(path), "-"],
            capture_output=True, check=False, timeout=15,
        )
        if result.returncode:
            return None, "pdf_unreadable_or_encrypted"
        raw = result.stdout
    else:
        with path.open("rb") as file:
            raw = file.read(MAX_TEXT_BYTES + 1)
    # Poppler's raw reading order keeps narrow DOI sidebars separate.
    # The rotated arXiv stamp appears after body text. Accept only a complete
    # version/category/date stamp at the end of the first page.
    stamp = None
    if path.suffix.lower() == ".pdf":
        page = raw.decode("utf-8-sig").rstrip().splitlines()
        if len(page) >= 5:
            tail = " ".join(part.strip() for part in page[-5:])
            pattern = rf"arXiv:({ARXIV_VALUE}) \[[a-zA-Z.-]+\] \d{{1,2}} [A-Za-z]{{3}} \d{{4}}"
            if match := re.fullmatch(pattern, tail, flags=re.I):
                if re.search(r"v\d+$", match[1], flags=re.I):
                    stamp = (len(page) - 4, page[-5].strip())
    if len(raw) > MAX_TEXT_BYTES:
        # Never decode a split character or accept a clipped DOI as a whole line.
        end = max(raw.rfind(b"\n", 0, MAX_TEXT_BYTES), raw.rfind(b"\r", 0, MAX_TEXT_BYTES))
        raw = raw[:end + 1]
    text = raw.decode("utf-8-sig")
    lines = []
    for number, line in enumerate(text.splitlines()[:MAX_FRONT_LINES], start=1):
        line = line.strip()
        if BODY.match(line):
            break
        if line:
            lines.append((number, line))
    if stamp and stamp not in lines:
        lines.append(stamp)
    return lines, None if lines else "no_front_matter_text"


def signatures(lines):
    found = {}
    for number, line in lines:
        for label, expression in (("doi", DOI_LINE), ("arxiv", ARXIV_LINE)):
            if match := expression.fullmatch(line):
                found.setdefault(f"{label}:{match[1].lower()}", number)
    return found


def file_locator(path, line):
    area = "page 1 pdftotext -raw" if path.suffix.lower() == ".pdf" else "text"
    return f"{path.as_posix()}#{area}, line {line}"


def person_list(value):
    if not isinstance(value, list):
        return [], ""
    names, first = [], ""
    for index, author in enumerate(value):
        if not isinstance(author, dict):
            continue
        family = author.get("family")
        given = author.get("given")
        literal = author.get("literal")
        if isinstance(family, str) and family.strip():
            name = " ".join(part.strip() for part in (given, family) if isinstance(part, str) and part.strip())
            if index == 0:
                first = family.strip()
        elif isinstance(literal, str) and literal.strip():
            name = literal.strip()
            if index == 0:
                first = name
        else:
            continue
        names.append(name)
    return names, first


def in_front(term, text):
    return f" {term} " in f" {text} "


def inventory_row(record, local_path, identity, export_name):
    key, line = identity
    fields = record.fields
    values, evidence = {}, {}
    prefix = f"{export_name}#/{record.index}"
    local = file_locator(local_path, line)

    def add(name, value, pointer):
        values[name] = value
        evidence[name] = f"{prefix}/{pointer}; document link: {local}"

    add("title", record.title.strip(), "title")
    authors, first = person_list(fields.get("author"))
    if authors:
        add("authors", authors, "author")
    if first:
        add("first_author", first, "author/0")
    issued = fields.get("issued")
    parts = issued.get("date-parts") if isinstance(issued, dict) else None
    if (isinstance(parts, list) and parts and isinstance(parts[0], list) and parts[0]
            and type(parts[0][0]) is int and 1000 <= parts[0][0] <= 2999):
        add("year", parts[0][0], "issued/date-parts/0/0")
    venue = fields.get("container-title")
    if isinstance(venue, str) and venue.strip():
        add("venue", venue.strip(), "container-title")
    doi = normalize_doi(fields.get("DOI"))
    if key.startswith("doi:") and doi:
        add("doi", doi, "DOI")
    if key.startswith("arxiv:"):
        identifier = key.removeprefix("arxiv:")
        add("arxiv", identifier, "URL")
        add("kind", "preprint", "URL")
        if version := re.search(r"v\d+$", identifier):
            values["version"] = version[0]
            evidence["version"] = local
    else:
        csl_type = fields.get("type")
        if isinstance(csl_type, str) and csl_type in CSL_KINDS:
            add("kind", CSL_KINDS[csl_type], "type")
    values["evidence"] = evidence
    return values


def linklike(path):
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    )


def scan(source):
    def visit(folder):
        try:
            entries = sorted(folder.iterdir(), key=lambda item: (item.name.casefold(), item.name))
        except OSError:
            yield folder, "unreadable_directory"
            return
        for path in entries:
            try:
                if linklike(path):
                    yield path, "skipped_link"
                elif path.is_dir():
                    yield from visit(path)
                elif stat.S_ISREG(path.lstat().st_mode) and path.suffix.lower() in {".pdf", ".txt"}:
                    yield path, None
                else:
                    yield path, "unsupported_file_type"
            except OSError:
                yield path, "unreadable"

    yield from visit(source)


def digest_file(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_import(source, csl, output):
    review = json.loads((output / "import-review.json").read_text(encoding="utf-8"))
    if digest_file(csl) != review["export_sha256"]:
        raise ValueError("CSL export changed. Import again into a new directory.")
    expected = {row["source"]: row["sha256"] for row in review["files"] if row["status"] == "matched"}
    for path, reason in scan(source):
        name = path.relative_to(source).as_posix()
        if name in expected and not reason and digest_file(path) == expected[name]:
            del expected[name]
    if expected:
        raise ValueError("Re-import changed or missing documents: " + ", ".join(expected))
    return {"verified_documents": review["counts"].get("matched", 0)}


def import_csl(source, csl, output):
    if linklike(source):
        raise ValueError("Source must be a regular directory")
    source, csl, output = source.resolve(strict=True), csl.resolve(strict=True), output.resolve()
    if not source.is_dir() or output == source or source in output.parents or output in source.parents:
        raise ValueError("Source and new output directories must be disjoint")
    records, digest = parse_records(csl)
    keyed, titles = defaultdict(list), defaultdict(list)
    for record in records:
        titles[words(record.title)].append(record)
        for key in record.keys:
            keyed[key].append(record)
    inventory, review = {}, []
    for path, reason in scan(source):
        relative = path.relative_to(source)
        entry = {"source": relative.as_posix()}
        review.append(entry)
        if path == csl:
            entry["status"] = "metadata_export"
            continue
        if reason:
            entry["status"] = reason
            continue
        try:
            lines, reason = front_text(path)
        except (OSError, UnicodeError, subprocess.TimeoutExpired) as error:
            entry.update(status="unreadable", detail=str(error))
            continue
        if reason:
            entry["status"] = reason
            continue
        title_lines = [words(line) for _, line in lines[:6]]
        visible_titles = {
            " ".join(title_lines[start:end])
            for start in range(len(title_lines))
            for end in range(start + 1, min(start + 3, len(title_lines)) + 1)
        }
        tentative = sorted({record.index for title in visible_titles if title
                            for record in titles.get(title, [])})
        entry["title_only_candidates"] = [records[index].display() for index in tentative]
        ids = signatures(lines)
        entry["observed_signatures"] = [
            {"key": key, "location": file_locator(relative, line)} for key, line in ids.items()
        ]
        if not ids:
            entry["status"] = "no_document_identity"
            continue
        hits = {item.index: item for key in ids for item in keyed[key]}
        entry["candidates"] = [item.display() for item in hits.values()]
        if len(hits) != 1 or any(not keyed[key] for key in ids):
            entry["status"] = ("no_export_match" if not hits else "ambiguous_document_identity")
            continue
        record = next(iter(hits.values()))
        title = words(record.title)
        _, first = person_list(record.fields.get("author"))
        title_rows = {i for start in range(len(title_lines))
                      for end in range(start + 1, min(start + 3, len(title_lines)) + 1)
                      if " ".join(title_lines[start:end]) == title for i in range(start, end)}
        def corroborates(line):
            if in_front(words(first), words(line)):
                return True
            # Superscript affiliation numbers touch the surname in raw PDFs.
            if path.suffix.lower() != ".pdf":
                return False
            return bool(re.search(rf"(?:^| ){re.escape(words(first))}[0-9]{{1,2}}(?: |$)", words(line)))

        author_line = next((number for i, (number, line) in enumerate(lines[:12])
                            if i not in title_rows and number not in ids.values()
                            and words(first) and corroborates(line)), None)
        if (len(title.replace(" ", "")) < 8 or not first or title not in visible_titles
                or author_line is None):
            entry["status"] = "title_or_author_not_corroborated"
            continue
        # Prefer a version-specific identifier over a work-level DOI if both are present.
        key = next((key for key in ids if key.startswith("arxiv:") and re.search(r"v\d+$", key)), next(iter(ids)))
        try:
            entry["sha256"] = digest_file(path)
        except OSError:
            entry["status"] = "unreadable"
            continue
        entry["author_evidence"] = file_locator(relative, author_line)
        inventory[relative.as_posix()] = inventory_row(record, relative, (key, ids[key]), csl.name)
        entry["status"] = "matched"
        entry["same_title_other_records"] = [item.display() for item in titles[title] if item.index != record.index]

    output.mkdir(parents=True, exist_ok=False)
    counts = Counter(entry["status"] for entry in review)
    for filename, value in (
        ("inventory.json", inventory),
        ("import-review.json", {"export": csl.name, "export_sha256": digest,
                                "counts": counts, "files": review}),
    ):
        with (output / filename).open("x", encoding="utf-8") as file:
            file.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--csl", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path, help="New metadata-only output directory")
    parser.add_argument("--verify", action="store_true", help="Check export and matched source bytes against an existing import")
    args = parser.parse_args()
    try:
        action = verify_import if args.verify else import_csl
        counts = action(args.source, args.csl, args.out)
    except (OSError, ValueError) as error:
        parser.exit(2, f"{error}\n")
    print(json.dumps(counts, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
