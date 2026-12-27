"""Evidence-backed inventory, auto-extraction, organization, search and recovery for research files."""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
import hashlib
from html import unescape
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import tempfile
import unicodedata
import xml.etree.ElementTree as ET
import zipfile

DOI = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)?(10\.\d{4,9}/[^\s]+)$", re.I)
DOI_SEARCH = re.compile(r"(?:https?://(?:dx\.)?doi\.org/|doi\s*[:：]\s*|\b)(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)", re.I)
ARXIV = re.compile(r"^(?:https?://arxiv\.org/(?:abs|pdf)/|arxiv:\s*)?((?:\d{4}\.\d{4,5}|[a-z.-]+/\d{7}))(v\d+)?(?:\.pdf)?$", re.I)
ARXIV_SEARCH = re.compile(
    r"(?:https?://(?:www\.)?arxiv\.org/(?:abs|pdf)/|arXiv\s*[:：]\s*)((?:\d{4}\.\d{4,5}|[a-z.-]+/\d{7})(?:v\d+)?)",
    re.I,
)
REFERENCES_HEADING = re.compile(
    r"^\s*(?:#{1,6}\s+)?(?:\d+(?:\.\d+)*\.?\s+)?"
    r"(?:references|bibliography|literature cited|works cited|参考文献|引用文献)\s*(?:[:：.]|$)",
    re.I,
)
TEXT_SUFFIXES = {".txt", ".md", ".markdown", ".rst", ".tex", ".csv", ".tsv", ".bib", ".ris", ".html", ".htm", ".json"}
SUFFIX_TYPES = {
    ".csv": "data", ".tsv": "data", ".parquet": "data",
    ".ipynb": "code", ".py": "code", ".r": "code", ".sh": "code",
    ".bib": "metadata", ".ris": "metadata",
    ".pptx": "slides", ".key": "slides",
}
KINDS = {
    "paper", "preprint", "conference", "thesis", "supplement",
    "revision", "slides", "notes", "dataset", "data", "code",
    "metadata", "report", "scan", "other",
}
FIELDS = {
    "title", "first_author", "authors", "year", "venue", "doi", "arxiv",
    "kind", "version", "project", "tags", "relation_to", "preferred",
}
CSL_KINDS = {
    "article-journal": "paper", "journal-article": "paper", "article": "paper",
    "paper-conference": "conference", "inproceedings": "conference",
    "thesis": "thesis", "phdthesis": "thesis", "mastersthesis": "thesis",
    "dataset": "dataset", "software": "code", "report": "report", "techreport": "report",
    "preprint": "preprint", "presentation": "slides",
}
TAG_SYNONYMS = {
    "llms": "llm",
    "large language models": "llm",
    "large language model": "llm",
    "natural language processing": "nlp",
    "machine learning": "machine-learning",
    "deep learning": "deep-learning",
    "computer vision": "computer-vision",
    "reinforcement learning": "reinforcement-learning",
    "transformers": "transformer",
    "neural networks": "neural-network",
    "graph neural networks": "gnn",
    "retrieval augmented generation": "rag",
    "retrieval-augmented generation": "rag",
}
MOJIBAKE_RE = re.compile(r"(?:\ufffd|锟斤拷|烫烫烫|锘|Ã[\x80-\xbf]|Â[\x80-\xbf]|â€[\x93-\x9f])")
VERSION_PATTERNS = [
    (re.compile(r"\b(camera[\s_-]*ready)\b", re.I), "camera-ready"),
    (re.compile(r"\b(author[\s_-]*accepted|accepted[\s_-]*manuscript|accepted)\b", re.I), "accepted"),
    (re.compile(r"\b(revised(?:[\s_-]*v?\d+)?|revision[\s_-]*\d+|r\d+)\b", re.I), "revised"),
    (re.compile(r"(修订版|修改稿|二稿|三稿)"), "revised"),
    (re.compile(r"(正式版|终稿|出版版|录用版)"), "published"),
    (re.compile(r"(预印本)"), "preprint"),
    (re.compile(r"(初稿|草稿)"), "draft"),
    (re.compile(r"\b(preprint)\b", re.I), "preprint"),
    (re.compile(r"\b(published|final|proceedings|erratum|corrigendum)\b", re.I), None),
    (re.compile(r"(?:^|[\s._-])(v\d+(?:\.\d+)?)(?:$|[\s._-])", re.I), None),
]
GENERIC_TITLES = {
    "untitled", "document", "document1", "slide 1", "powerpoint presentation",
    "microsoft word", "new document", "paper", "manuscript", "draft",
}


def sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def linklike(path: Path) -> bool:
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    )


def portable_relative(value: str) -> tuple[str, ...]:
    if not isinstance(value, str):
        raise ValueError("Path must be text")
    parsed = PurePosixPath(value)
    if (parsed.is_absolute() or not parsed.parts or ".." in parsed.parts
            or "\\" in value or ":" in value or parsed.as_posix() != value):
        raise ValueError(f"Invalid relative path: {value!r}")
    return parsed.parts


def contained(base: Path, relative: str, create: bool = False) -> Path:
    parts = portable_relative(relative)
    current = base
    for index, part in enumerate(parts):
        current = current / part
        if os.path.lexists(current) and linklike(current):
            raise OSError(f"Link/reparse point refused: {current}")
        if create and index < len(parts) - 1:
            current.mkdir(exist_ok=True)
    return current


def safe_part(value, limit: int = 70) -> str:
    clean = unicodedata.normalize("NFC", str(value))
    clean = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]', "-", clean)
    clean = re.sub(r"\s+", " ", clean).strip(" .")[:limit].rstrip(" .")
    if not clean:
        return "unknown"
    if re.fullmatch(r"(?i:con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])", clean.split(".")[0]):
        return "_" + clean
    return clean


def normalize_token(value: str) -> str:
    return re.sub(r"[^\w]+", "", unicodedata.normalize("NFKC", str(value)).casefold())


def clean_doi(raw: str) -> str | None:
    if not isinstance(raw, str):
        return None
    cleaned = raw.strip().rstrip(".,;)]}>\"'")
    match = DOI.fullmatch(cleaned)
    return match[1].lower() if match else None


def clean_arxiv(raw: str) -> str | None:
    if not isinstance(raw, str):
        return None
    cleaned = raw.strip().rstrip(".,;)]}>\"'")
    match = ARXIV.fullmatch(cleaned)
    return (match[1].lower() + (match[2] or "").lower()) if match else None


def normalize_tags(raw_tags: list[str], limit: int = 8) -> list[str]:
    seen = set()
    result = []
    for item in raw_tags:
        if not isinstance(item, str):
            continue
        cleaned = re.sub(r"^[\s•·\-*#]+|[\s.,;；，]+$", "", unicodedata.normalize("NFKC", item))
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        if not cleaned or len(cleaned) > 48:
            continue
        folded = cleaned.casefold()
        canonical = TAG_SYNONYMS.get(folded, cleaned)
        key = canonical.casefold()
        if key not in seen:
            seen.add(key)
            result.append(canonical)
        if len(result) >= limit:
            break
    return result


def first_author_surname(author: str) -> str:
    cleaned = re.sub(r"\s+", " ", author).strip()
    if not cleaned:
        return ""
    if "," in cleaned:
        return cleaned.split(",", 1)[0].strip()
    # Keep CJK full names intact when there are no spaces
    if " " not in cleaned:
        return cleaned
    return cleaned.split()[-1].strip()


def split_authors(raw: str) -> list[str]:
    if not isinstance(raw, str):
        return []
    text = re.sub(r"\s+", " ", raw).strip()
    if not text:
        return []
    if ";" in text or "；" in text:
        parts = re.split(r"[;；]+", text)
    elif " and " in text.lower():
        parts = re.split(r"\s+and\s+", text, flags=re.I)
    elif "、" in text:
        parts = text.split("、")
    elif "," in text:
        pieces = [p.strip() for p in text.split(",") if p.strip()]
        # Distinguish "Last, First" (single author) from "Alice A, Bob B"
        if len(pieces) == 2 and " " not in pieces[0] and len(pieces[1].split()) <= 2:
            parts = [f"{pieces[1]} {pieces[0]}"]
        else:
            parts = pieces
    else:
        parts = [text]
    cleaned = []
    for part in parts:
        name = re.sub(r"[\d*†‡§]+$", "", part).strip(" ,.;:()[]{}")
        if name and len(name) <= 80:
            cleaned.append(name)
    return list(dict.fromkeys(cleaned))


def _try_import_pymupdf():
    try:
        import pymupdf  # type: ignore
        return pymupdf
    except Exception:
        try:
            import fitz  # type: ignore
            return fitz
        except Exception:
            return None


def probe_pdf(path: Path, max_pages: int = 3) -> tuple[str, list[tuple[int, str]], dict[str, str]]:
    """Inspect a PDF file. Returns (pdf_state, [(page_num, text), ...], info_dict)."""
    with path.open("rb") as file:
        head = file.read(1024)
        if b"%PDF-" not in head:
            return "invalid_pdf_signature", [], {}
        file.seek(0)
        raw_sample = file.read(262144)

    info: dict[str, str] = {}
    pages: list[tuple[int, str]] = []
    encrypted_marker = b"/Encrypt" in raw_sample

    fitz = _try_import_pymupdf()
    if fitz is not None:
        try:
            doc = fitz.open(str(path))
            try:
                if doc.is_encrypted:
                    return "pdf_encrypted_or_restricted", [], {}
                meta = doc.metadata or {}
                for k, v in meta.items():
                    if isinstance(v, str) and v.strip():
                        info[k.lower()] = v.strip()
                count = min(len(doc), max_pages)
                for idx in range(count):
                    text = doc[idx].get_text("text") or ""
                    pages.append((idx + 1, text))
                first_text = pages[0][1].strip() if pages else ""
                if not first_text and encrypted_marker:
                    return "pdf_encrypted_or_restricted", [], info
                state = "pdf_first_page_text_present" if first_text else "pdf_first_page_no_text"
                return state, pages, info
            finally:
                doc.close()
        except Exception as exc:
            diag = str(exc).casefold()
            if "password" in diag or "encrypt" in diag or encrypted_marker:
                return "pdf_encrypted_or_restricted", [], {}
            if not shutil.which("pdftotext"):
                return "pdf_parse_failed", [], info
            # Fall through to pdftotext probe if installed

    executable = shutil.which("pdftotext")
    if executable:
        try:
            result = subprocess.run(
                [executable, "-f", "1", "-l", str(max_pages), "-enc", "UTF-8", str(path), "-"],
                capture_output=True, timeout=12, check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return "pdf_text_probe_failed", [], info
        if result.returncode:
            diagnostic = result.stderr.decode("utf-8", "replace").casefold()
            if "password" in diagnostic or "encrypted" in diagnostic or encrypted_marker:
                return "pdf_encrypted_or_restricted", [], info
            return "pdf_parse_failed", [], info
        decoded = result.stdout.decode("utf-8-sig", "replace")
        raw_pages = decoded.split("\x0c")
        if raw_pages and not raw_pages[-1].strip():
            raw_pages.pop()
        for idx, page_text in enumerate(raw_pages[:max_pages], start=1):
            pages.append((idx, page_text))
        # Also parse simple PDF info fields from raw bytes
        info.update(_parse_pdf_raw_info(raw_sample))
        first_text = pages[0][1].strip() if pages else ""
        state = "pdf_first_page_text_present" if first_text else "pdf_first_page_no_text"
        return state, pages, info

    info.update(_parse_pdf_raw_info(raw_sample))
    if encrypted_marker:
        return "pdf_encrypted_or_restricted", [], info
    return "pdf_text_probe_unavailable", [], info


def _parse_pdf_raw_info(raw: bytes) -> dict[str, str]:
    info: dict[str, str] = {}
    for key in (b"Title", b"Author", b"Subject", b"Keywords", b"CreationDate"):
        match = re.search(rb"/" + key + rb"\s*\(([^()]{1,400})\)", raw)
        if match:
            val = match.group(1)
            try:
                if val.startswith(b"\xfe\xff"):
                    text = val[2:].decode("utf-16-be", "replace")
                else:
                    text = val.decode("utf-8", "replace")
            except Exception:
                continue
            text = re.sub(r"\\([()\\])", r"\1", text).strip()
            if text:
                info[key.decode("ascii").lower()] = text
    return info


def pdf_state(path: Path) -> str:
    state, _, _ = probe_pdf(path, max_pages=1)
    return state


def read_text_with_anomalies(path: Path, max_bytes: int = 262144) -> tuple[str, list[str], str]:
    """Read a text file, detecting empty_file and mojibake_encoding. Returns (text, anomalies, encoding)."""
    anomalies: list[str] = []
    with path.open("rb") as handle:
        raw = handle.read(max_bytes)
    if not raw:
        return "", ["empty_file"], "empty"
    if b"\x00" in raw[:4096]:
        anomalies.append("corrupted_file")
        return raw.decode("latin-1", "replace"), anomalies, "binary"
    try:
        text = raw.decode("utf-8-sig")
        encoding = "utf-8"
        if MOJIBAKE_RE.search(text):
            anomalies.append("mojibake_encoding")
        return text, anomalies, encoding
    except UnicodeDecodeError:
        anomalies.append("mojibake_encoding")
        for fallback in ("gb18030", "gbk", "cp1252", "latin-1"):
            try:
                return raw.decode(fallback), anomalies, fallback
            except UnicodeDecodeError:
                continue
        return raw.decode("latin-1", "replace"), anomalies, "latin-1"


def detect_file_anomalies(path: Path, size: int, p_state: str | None) -> list[str]:
    anomalies: list[str] = []
    if size == 0:
        anomalies.append("empty_file")
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        if p_state == "invalid_pdf_signature" or p_state == "pdf_parse_failed":
            anomalies.append("corrupted_file")
        elif p_state == "pdf_encrypted_or_restricted":
            anomalies.append("encrypted_pdf")
        elif p_state == "pdf_first_page_no_text":
            anomalies.append("scanned_no_text_layer")
    elif suffix in {".docx", ".pptx", ".xlsx"} and size > 0:
        try:
            with zipfile.ZipFile(path) as archive:
                names = set(archive.namelist())
                required = {".docx": "word/document.xml", ".pptx": "ppt/presentation.xml", ".xlsx": "xl/workbook.xml"}[suffix]
                if required not in names:
                    anomalies.append("corrupted_file")
        except (zipfile.BadZipFile, OSError):
            anomalies.append("corrupted_file")
    elif suffix == ".json" and size > 0:
        text, txt_anomalies, _ = read_text_with_anomalies(path, max_bytes=524288)
        anomalies.extend(a for a in txt_anomalies if a not in anomalies)
        if size <= 524288:
            try:
                json.loads(text)
            except json.JSONDecodeError:
                if "corrupted_file" not in anomalies:
                    anomalies.append("corrupted_file")
    elif suffix in TEXT_SUFFIXES and size > 0:
        _, txt_anomalies, _ = read_text_with_anomalies(path, max_bytes=65536)
        anomalies.extend(a for a in txt_anomalies if a not in anomalies)
    return anomalies


def inventory(source: Path):
    def visit(folder: Path):
        try:
            entries = sorted(folder.iterdir(), key=lambda item: (item.name.casefold(), item.name))
        except PermissionError as error:
            yield folder, "permission_denied", str(error)
            return
        except OSError as error:
            yield folder, "unreadable_directory", str(error)
            return
        for path in entries:
            try:
                if linklike(path):
                    yield path, "skipped_link", None
                elif path.is_dir():
                    yield from visit(path)
                elif stat.S_ISREG(path.lstat().st_mode):
                    yield path, "file", None
                else:
                    yield path, "skipped_special", None
            except PermissionError as error:
                yield path, "permission_denied", str(error)
            except OSError as error:
                yield path, "inventory_failed", str(error)

    for path, state, error in visit(source):
        relative = path.relative_to(source).as_posix()
        row: dict = {"source_path": relative, "status": state, "anomalies": []}
        if state == "permission_denied":
            row["anomalies"].append("permission_denied")
        if state == "file":
            try:
                info = path.stat()
                row.update(bytes=info.st_size, mode=oct(stat.S_IMODE(info.st_mode)), sha256=sha256(path))
                p_state = None
                if path.suffix.lower() == ".pdf":
                    p_state = pdf_state(path)
                    row["pdf_state"] = p_state
                row["anomalies"] = detect_file_anomalies(path, info.st_size, p_state)
            except PermissionError as failure:
                row.update(status="unreadable_file", error=str(failure))
                row["anomalies"].append("permission_denied")
            except OSError as failure:
                row.update(status="unreadable_file", error=str(failure))
        if error:
            row["error"] = error
        yield row


# ---------------------------------------------------------------------------
# Multi-format bibliographic catalog & document metadata auto-extraction
# ---------------------------------------------------------------------------

def _parse_bibtex(text: str, rel: str) -> list[dict]:
    records = []
    entry_re = re.compile(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", re.I)
    pos = 0
    while True:
        match = entry_re.search(text, pos)
        if not match:
            break
        entry_type = match.group(1).lower()
        key = match.group(2).strip()
        start = match.end()
        depth = 1
        idx = start
        while idx < len(text) and depth > 0:
            ch = text[idx]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            idx += 1
        body = text[start:max(start, idx - 1)]
        pos = idx
        if entry_type in {"comment", "preamble", "string"}:
            continue
        fields = _parse_bibtex_fields(body)
        rec = _catalog_record_from_map(
            fields,
            locator=f"{rel}#bib:{key}",
            kind_hint=CSL_KINDS.get(entry_type),
        )
        if rec:
            rec["_entry_key"] = key
            records.append(rec)
    return records


def _parse_bibtex_fields(body: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    i, n = 0, len(body)
    while i < n:
        while i < n and body[i] in " \t\r\n,":
            i += 1
        if i >= n:
            break
        name_start = i
        while i < n and (body[i].isalnum() or body[i] in "_-"):
            i += 1
        name = body[name_start:i].strip().lower()
        while i < n and body[i] in " \t\r\n":
            i += 1
        if not name or i >= n or body[i] != "=":
            while i < n and body[i] != ",":
                i += 1
            continue
        i += 1
        while i < n and body[i] in " \t\r\n":
            i += 1
        if i >= n:
            break
        if body[i] == "{":
            depth = 1
            i += 1
            val_start = i
            while i < n and depth > 0:
                if body[i] == "{":
                    depth += 1
                elif body[i] == "}":
                    depth -= 1
                i += 1
            val = body[val_start:max(val_start, i - 1)]
        elif body[i] == '"':
            i += 1
            val_start = i
            while i < n and body[i] != '"':
                if body[i] == "\\" and i + 1 < n:
                    i += 2
                else:
                    i += 1
            val = body[val_start:i]
            i += 1
        else:
            val_start = i
            while i < n and body[i] not in ",\r\n":
                i += 1
            val = body[val_start:i]
        val = re.sub(r"[{}]", "", re.sub(r"\s+", " ", val)).strip()
        if val:
            fields[name] = val
    return fields


def _parse_ris(text: str, rel: str) -> list[dict]:
    records = []
    current: dict[str, list[str]] = defaultdict(list)
    rec_num = 0
    for line in text.splitlines():
        match = re.match(r"^([A-Z0-9]{2})\s{1,2}-\s*(.*)$", line)
        if not match:
            continue
        tag, val = match.group(1), match.group(2).strip()
        if tag == "TY":
            if current:
                rec_num += 1
                rec = _ris_to_record(current, f"{rel}#ris:record-{rec_num}")
                if rec:
                    records.append(rec)
                current = defaultdict(list)
            current[tag].append(val)
        elif tag == "ER":
            if current:
                rec_num += 1
                rec = _ris_to_record(current, f"{rel}#ris:record-{rec_num}")
                if rec:
                    records.append(rec)
                current = defaultdict(list)
        elif val:
            current[tag].append(val)
    if current:
        rec_num += 1
        rec = _ris_to_record(current, f"{rel}#ris:record-{rec_num}")
        if rec:
            records.append(rec)
    return records


def _ris_to_record(tags: dict[str, list[str]], locator: str) -> dict | None:
    ris_kinds = {"JOUR": "paper", "CONF": "conference", "CPAPER": "conference", "THES": "thesis", "DATA": "dataset", "RPRT": "report", "COMP": "code"}
    title = (tags.get("TI") or tags.get("T1") or [""])[0]
    authors = tags.get("AU") or tags.get("A1") or []
    year_raw = (tags.get("PY") or tags.get("Y1") or [""])[0]
    venue = (tags.get("JO") or tags.get("JF") or tags.get("T2") or [""])[0]
    doi = (tags.get("DO") or [""])[0]
    urls = tags.get("UR") or []
    arxiv = ""
    for u in urls:
        if m := ARXIV_SEARCH.search(u):
            arxiv = m.group(1)
            break
    fields = {
        "title": title,
        "author": "; ".join(authors),
        "year": year_raw,
        "venue": venue,
        "doi": doi,
        "arxiv": arxiv,
        "keywords": "; ".join(tags.get("KW") or []),
    }
    ty = (tags.get("TY") or [""])[0].upper()
    return _catalog_record_from_map(fields, locator=locator, kind_hint=ris_kinds.get(ty))


def _parse_csl_json(text: str, rel: str) -> list[dict]:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return []
    if isinstance(payload, dict):
        items = next(
            (payload[k] for k in ("items", "records", "entries", "documents") if isinstance(payload.get(k), list)),
            None,
        )
        if items is None:
            return []
    elif isinstance(payload, list):
        items = payload
    else:
        return []
    if not items or not all(isinstance(x, dict) for x in items):
        return []
    # Heuristic: must look bibliographic (at least one item has title/DOI/author)
    if not any(any(k in item for k in ("title", "DOI", "doi", "author", "container-title")) for item in items):
        return []
    records = []
    for idx, item in enumerate(items):
        loc = f"{rel}#/{idx}"
        authors = []
        first = ""
        if isinstance(item.get("author"), list):
            for i, a in enumerate(item["author"]):
                if not isinstance(a, dict):
                    continue
                fam = str(a.get("family") or "").strip()
                giv = str(a.get("given") or "").strip()
                lit = str(a.get("literal") or "").strip()
                name = " ".join(p for p in (giv, fam) if p) if fam else lit
                if name:
                    authors.append(name)
                    if i == 0:
                        first = fam or lit
        year = None
        issued = item.get("issued")
        if isinstance(issued, dict):
            parts = issued.get("date-parts")
            if isinstance(parts, list) and parts and isinstance(parts[0], list) and parts[0]:
                m = re.match(r"([12]\d{3})", str(parts[0][0]))
                if m:
                    year = int(m.group(1))
        if year is None and item.get("year"):
            m = re.match(r"([12]\d{3})", str(item["year"]))
            if m:
                year = int(m.group(1))
        arxiv = ""
        for cand in (item.get("arxiv"), item.get("URL"), item.get("url")):
            if isinstance(cand, str) and (m := ARXIV_SEARCH.search(cand)):
                arxiv = m.group(1)
                break
        rec = _catalog_record_from_map(
            {
                "title": str(item.get("title") or ""),
                "authors_list": authors,
                "first_author": first,
                "year": str(year or ""),
                "venue": str(item.get("container-title") or item.get("venue") or ""),
                "doi": str(item.get("DOI") or item.get("doi") or ""),
                "arxiv": arxiv,
                "kind": CSL_KINDS.get(str(item.get("type") or "").lower(), ""),
                "project": str(item.get("project") or ""),
                "keywords": "; ".join(item.get("keyword", [])) if isinstance(item.get("keyword"), list) else str(item.get("keyword") or item.get("tags") or ""),
                "file": str(item.get("file") or item.get("source_path") or item.get("filename") or ""),
                "version": str(item.get("version") or ""),
            },
            locator=loc,
            kind_hint="preprint" if arxiv and not item.get("type") else None,
        )
        if rec:
            records.append(rec)
    return records


def _parse_tabular_catalog(text: str, rel: str, delimiter: str) -> list[dict]:
    records = []
    reader = csv.DictReader(text.splitlines(), delimiter=delimiter)
    if not reader.fieldnames:
        return []
    col_aliases = {
        "title": {"title", "paper_title", "document_title", "标题", "题名", "文献标题"},
        "author": {"author", "authors", "作者", "第一作者"},
        "first_author": {"first_author", "lead_author", "第一作者"},
        "year": {"year", "pub_year", "date", "年份", "发表年份"},
        "venue": {"venue", "journal", "conference", "booktitle", "container-title", "期刊", "会议", "出处"},
        "doi": {"doi"},
        "arxiv": {"arxiv", "arxiv_id", "eprint"},
        "kind": {"kind", "type", "doc_type", "category", "类型", "文献类型"},
        "project": {"project", "topic", "theme", "项目", "主题", "专题"},
        "keywords": {"tags", "tag", "keywords", "keyword", "标签", "关键词"},
        "version": {"version", "edition", "stage", "版本"},
        "file": {"file", "filename", "file_name", "path", "source_path", "relative_path", "文件名", "路径"},
        "preferred": {"preferred", "canonical", "is_preferred", "首选"},
        "relation_to": {"relation_to", "related_to", "关联文件"},
    }
    header_map: dict[str, str] = {}
    for col in reader.fieldnames:
        if not col:
            continue
        norm = col.strip().casefold()
        for target, aliases in col_aliases.items():
            if norm in aliases and target not in header_map:
                header_map[target] = col
    # Require at least one bibliographic/catalog identifier column
    if not ({"title", "doi", "arxiv", "file"} & header_map.keys()):
        return []
    for row_idx, row in enumerate(reader, start=2):
        mapped = {k: (row.get(col) or "").strip() for k, col in header_map.items()}
        rec = _catalog_record_from_map(mapped, locator=f"{rel}#row-{row_idx}")
        if rec:
            records.append(rec)
    return records


def _catalog_record_from_map(fields: dict, locator: str, kind_hint: str | None = None) -> dict | None:
    out: dict = {}
    ev: dict[str, str] = {}

    def put(field: str, val, suffix: str = ""):
        if val is None or val == "" or val == []:
            return
        out[field] = val
        ev[field] = f"{locator}{suffix}"

    title = str(fields.get("title") or "").strip()
    if title:
        put("title", title)
    authors_list = fields.get("authors_list")
    if isinstance(authors_list, list) and authors_list:
        authors = [a.strip() for a in authors_list if isinstance(a, str) and a.strip()]
    else:
        authors = split_authors(str(fields.get("author") or ""))
    if authors:
        put("authors", authors)
    first = str(fields.get("first_author") or "").strip() or (first_author_surname(authors[0]) if authors else "")
    if first:
        put("first_author", first)
    year_raw = str(fields.get("year") or "")
    if m := re.search(r"\b([12]\d{3})\b", year_raw):
        put("year", int(m.group(1)))
    venue = str(fields.get("venue") or fields.get("journal") or fields.get("booktitle") or "").strip()
    if venue:
        put("venue", venue)
    if doi := clean_doi(str(fields.get("doi") or "")):
        put("doi", doi)
    arxiv_raw = str(fields.get("arxiv") or fields.get("eprint") or "")
    if not arxiv_raw and fields.get("url"):
        if m := ARXIV_SEARCH.search(str(fields["url"])):
            arxiv_raw = m.group(1)
    if arxiv := clean_arxiv(arxiv_raw):
        put("arxiv", arxiv)
    kind_raw = str(fields.get("kind") or "").strip().lower()
    kind_val = CSL_KINDS.get(kind_raw, kind_raw) if kind_raw else (kind_hint or "")
    if kind_val in KINDS:
        put("kind", kind_val)
    project = str(fields.get("project") or "").strip()
    if project:
        put("project", project)
    kw_raw = str(fields.get("keywords") or "")
    if kw_raw:
        tags = normalize_tags(re.split(r"[,;；、|]+", kw_raw))
        if tags:
            put("tags", tags)
    version = str(fields.get("version") or "").strip()
    if version:
        put("version", version)
    pref_raw = str(fields.get("preferred") or "").strip().lower()
    if pref_raw in {"true", "yes", "1"}:
        put("preferred", True)
    elif pref_raw in {"false", "no", "0"}:
        put("preferred", False)
    rel_to = str(fields.get("relation_to") or "").strip()
    if rel_to:
        try:
            portable_relative(rel_to)
            put("relation_to", rel_to)
        except ValueError:
            pass
    if not out:
        return None
    out["evidence"] = ev
    file_hint = str(fields.get("file") or "").strip()
    if file_hint:
        out["_file_hint"] = file_hint.replace("\\", "/")
    out["_locator"] = locator
    return out


def _extract_docx_lines(path: Path) -> tuple[list[tuple[str, str]], dict[str, str], list[str]]:
    """Return ([(locator_suffix, line), ...], core_props, anomalies)."""
    lines: list[tuple[str, str]] = []
    props: dict[str, str] = {}
    anomalies: list[str] = []
    try:
        with zipfile.ZipFile(path) as archive:
            if "docProps/core.xml" in archive.namelist():
                try:
                    root = ET.fromstring(archive.read("docProps/core.xml"))
                    for elem in root.iter():
                        tag = elem.tag.split("}")[-1].lower()
                        text = (elem.text or "").strip()
                        if text and tag in {"title", "creator", "subject", "keywords", "created"}:
                            props[tag] = text
                except ET.ParseError:
                    pass
            if "word/document.xml" not in archive.namelist():
                return [], props, ["corrupted_file"]
            doc_root = ET.fromstring(archive.read("word/document.xml"))
            p_idx = 0
            for elem in doc_root.iter():
                if elem.tag.endswith("}p"):
                    p_idx += 1
                    txt = "".join(t.text or "" for t in elem.iter() if t.tag.endswith("}t")).strip()
                    if txt:
                        lines.append((f"p-{p_idx}", txt))
                    if len(lines) >= 80:
                        break
    except (zipfile.BadZipFile, ET.ParseError, OSError):
        anomalies.append("corrupted_file")
    return lines, props, anomalies


def _extract_pptx_lines(path: Path) -> tuple[list[tuple[str, str]], dict[str, str], list[str]]:
    lines: list[tuple[str, str]] = []
    props: dict[str, str] = {}
    anomalies: list[str] = []
    try:
        with zipfile.ZipFile(path) as archive:
            if "docProps/core.xml" in archive.namelist():
                try:
                    root = ET.fromstring(archive.read("docProps/core.xml"))
                    for elem in root.iter():
                        tag = elem.tag.split("}")[-1].lower()
                        text = (elem.text or "").strip()
                        if text and tag in {"title", "creator", "subject", "keywords", "created"}:
                            props[tag] = text
                except ET.ParseError:
                    pass
            slide_names = sorted(
                (n for n in archive.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                key=lambda s: int(re.search(r"(\d+)", s).group(1)),
            )
            if not slide_names and "ppt/presentation.xml" not in archive.namelist():
                return [], props, ["corrupted_file"]
            for s_idx, sname in enumerate(slide_names[:3], start=1):
                sroot = ET.fromstring(archive.read(sname))
                texts = [t.text.strip() for t in sroot.iter() if t.tag.endswith("}t") and t.text and t.text.strip()]
                for line in texts[:20]:
                    lines.append((f"slide-{s_idx}", line))
    except (zipfile.BadZipFile, ET.ParseError, OSError):
        anomalies.append("corrupted_file")
    return lines, props, anomalies


def _extract_html_meta_and_lines(text: str) -> tuple[dict[str, tuple[str, str]], list[tuple[str, str]]]:
    meta: dict[str, tuple[str, str]] = {}
    authors: list[str] = []
    for match in re.finditer(r"<meta\b[^>]*>", text, re.I):
        tag = match.group(0)
        name_m = re.search(r'(?:name|property)\s*=\s*["\']([^"\']+)["\']', tag, re.I)
        cont_m = re.search(r'content\s*=\s*["\']([^"\']+)["\']', tag, re.I)
        if not name_m or not cont_m:
            continue
        key = name_m.group(1).strip().lower()
        val = unescape(cont_m.group(1)).strip()
        if not val:
            continue
        if key == "citation_author":
            authors.append(val)
        elif key in {
            "citation_title", "dc.title", "citation_doi", "citation_arxiv_id",
            "citation_publication_date", "citation_date", "citation_journal_title",
            "citation_conference_title", "keywords",
        }:
            meta.setdefault(key, (val, f"meta:{key}"))
    if authors:
        meta["citation_authors"] = ("; ".join(authors), "meta:citation_author")
    if "citation_title" not in meta:
        t_m = re.search(r"<title[^>]*>(.*?)</title>", text, re.I | re.S)
        if t_m:
            t_val = re.sub(r"\s+", " ", unescape(t_m.group(1))).strip()
            if t_val:
                meta["html_title"] = (t_val, "tag:title")
    stripped = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", " ", text, flags=re.I | re.S)
    stripped = unescape(re.sub(r"<[^>]+>", "\n", stripped))
    lines = []
    for idx, line in enumerate(stripped.splitlines(), start=1):
        clean = re.sub(r"\s+", " ", line).strip()
        if clean:
            lines.append((f"line-{idx}", clean))
        if len(lines) >= 60:
            break
    return meta, lines


def _extract_fields_from_lines(
    rel: str,
    lines: list[tuple[str, str]],
    info: dict[str, str] | None = None,
    info_locator: str = "pdf-info",
) -> tuple[dict, dict[str, str]]:
    """Extract strictly evidence-backed fields from front-matter lines and optional embedded info."""
    fields: dict = {}
    evidence: dict[str, str] = {}
    info = info or {}

    def put(name: str, val, loc: str):
        if name in fields or val is None or val == "" or val == []:
            return
        fields[name] = val
        evidence[name] = loc

    # Stop scanning body after References/Bibliography heading to prevent cited-paper pollution
    front: list[tuple[str, str]] = []
    for loc_suffix, line in lines:
        if REFERENCES_HEADING.match(line):
            break
        front.append((loc_suffix, line))

    # 1. Explicit key-value metadata lines (Markdown/TXT/YAML frontmatter/headers)
    for loc_suffix, line in front[:60]:
        loc = f"{rel}#{loc_suffix}"
        if m := re.match(r"^(?:title|标题|题名)\s*[:：]\s*(.+)$", line, re.I):
            cand = m.group(1).strip().strip('"\'')
            if cand and cand.casefold() not in GENERIC_TITLES:
                put("title", cand, loc)
        elif m := re.match(r"^(?:authors?|作者)\s*[:：]\s*(.+)$", line, re.I):
            alist = split_authors(m.group(1))
            if alist:
                put("authors", alist, loc)
                put("first_author", first_author_surname(alist[0]), loc)
        elif m := re.match(r"^(?:year|date|年份|日期|published)\s*[:：]\s*(.+)$", line, re.I):
            if ym := re.search(r"\b([12]\d{3})\b", m.group(1)):
                put("year", int(ym.group(1)), loc)
        elif m := re.match(r"^(?:venue|journal|conference|proceedings|期刊|会议)\s*[:：]\s*(.+)$", line, re.I):
            put("venue", m.group(1).strip(), loc)
        elif m := re.match(r"^(?:project|topic|项目|专题)\s*[:：]\s*(.+)$", line, re.I):
            put("project", m.group(1).strip(), loc)
        elif m := re.match(r"^(?:kind|type|类型)\s*[:：]\s*(.+)$", line, re.I):
            kv = CSL_KINDS.get(m.group(1).strip().lower(), m.group(1).strip().lower())
            if kv in KINDS:
                put("kind", kv, loc)
        elif m := re.match(r"^(?:version|版本)\s*[:：]\s*(.+)$", line, re.I):
            put("version", m.group(1).strip(), loc)
        elif m := re.match(r"^(?:keywords?|index terms|tags?|关键词|标签)\s*[:：]\s*(.+)$", line, re.I):
            tags = normalize_tags(re.split(r"[,;；、|·]+", m.group(1)))
            if tags:
                put("tags", tags, loc)

        # DOI & arXiv anywhere in front matter (before References)
        if "doi" not in fields:
            if dm := DOI_SEARCH.search(line):
                if d := clean_doi(dm.group(1)):
                    put("doi", d, loc)
        if "arxiv" not in fields:
            if am := ARXIV_SEARCH.search(line):
                if a := clean_arxiv(am.group(1)):
                    put("arxiv", a, loc)
                    if vm := re.search(r"(v\d+)$", a):
                        put("version", vm.group(1), loc)
        # arXiv stamp date (e.g. "12 Jun 2017")
        if "year" not in fields:
            if sm := re.search(r"arXiv:\S+\s+\[[^\]]+\]\s+\d{1,2}\s+[A-Za-z]{3}\s+([12]\d{3})", line, re.I):
                put("year", int(sm.group(1)), loc)

    # 2. Embedded document properties (PDF /Info, DOCX/PPTX core.xml, HTML meta)
    if info:
        if "title" in info:
            cand = info["title"].strip()
            if cand and cand.casefold() not in GENERIC_TITLES and not cand.lower().startswith("microsoft word"):
                put("title", cand, f"{rel}#{info_locator}")
        if "author" in info or "creator" in info:
            alist = split_authors(info.get("author") or info.get("creator") or "")
            if alist:
                put("authors", alist, f"{rel}#{info_locator}")
                put("first_author", first_author_surname(alist[0]), f"{rel}#{info_locator}")
        for dk in ("creationdate", "created", "date"):
            if dk in info and "year" not in fields:
                if ym := re.search(r"(19\d{2}|20\d{2})", info[dk]):
                    put("year", int(ym.group(1)), f"{rel}#{info_locator}")
        if "keywords" in info and "tags" not in fields:
            tags = normalize_tags(re.split(r"[,;；、|]+", info["keywords"]))
            if tags:
                put("tags", tags, f"{rel}#{info_locator}")

    # 3. Markdown H1 heading or clean first front-matter title line
    if "title" not in fields:
        for loc_suffix, line in front[:10]:
            if m := re.match(r"^#\s+(.+)$", line):
                cand = m.group(1).strip()
                if cand and cand.casefold() not in GENERIC_TITLES:
                    put("title", cand, f"{rel}#{loc_suffix}")
                    break
    if "title" not in fields:
        skip_title_re = re.compile(
            r"^(?:doi\b|arxiv\b|https?://|abstract\b|摘要|copyright|©|published\b|preprint\b|page\s+\d+|[\d\s\-/.]+$)"
            r"|^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+$"
            r"|^[A-Za-z_\u4e00-\u9fff]{1,20}\s*[:：]\s*",
            re.I,
        )
        for loc_suffix, line in front[:5]:
            cand = line.strip(" -–—•*")
            if 8 <= len(cand) <= 180 and cand.casefold() not in GENERIC_TITLES and not skip_title_re.search(cand):
                put("title", cand, f"{rel}#{loc_suffix}")
                break

    # 4. Version cues in front matter or filename (only explicit version markers)
    if "version" not in fields:
        for loc_suffix, line in front[:25]:
            for rx, label in VERSION_PATTERNS:
                if m := rx.search(line):
                    put("version", label or m.group(1).lower(), f"{rel}#{loc_suffix}")
                    break
            if "version" in fields:
                break
    if "version" not in fields:
        stem = Path(rel).stem
        for rx, label in VERSION_PATTERNS:
            if m := rx.search(stem):
                put("version", label or m.group(1).lower(), f"{rel}#filename")
                break

    # 5. Document kind cues (strictly evidence-backed from text/identifiers)
    if "kind" not in fields:
        joined_head = "\n".join(line for _, line in front[:35])
        first_loc = f"{rel}#{front[0][0]}" if front else f"{rel}#file"
        if "arxiv" in fields or re.search(r"\b(?:preprint|biorxiv|medrxiv|chemrxiv|ssrn)\b|预印本", joined_head, re.I):
            loc = evidence.get("arxiv") or _find_cue_loc(rel, front[:35], r"\b(?:preprint|biorxiv|medrxiv|chemrxiv|ssrn)\b|预印本") or first_loc
            put("kind", "preprint", loc)
        elif re.search(r"\b(?:supplementary|supplemental|appendix|supporting information)\b|补充材料|附录", joined_head, re.I):
            loc = _find_cue_loc(rel, front[:35], r"\b(?:supplementary|supplemental|appendix|supporting information)\b|补充材料|附录") or first_loc
            put("kind", "supplement", loc)
        elif re.search(r"\b(?:phd thesis|master'?s thesis|dissertation)\b|学位论文|博士论文|硕士论文", joined_head, re.I):
            loc = _find_cue_loc(rel, front[:35], r"\b(?:phd thesis|master'?s thesis|dissertation)\b|学位论文|博士论文|硕士论文") or first_loc
            put("kind", "thesis", loc)
        elif re.search(r"\b(?:proceedings of|conference on|neurips|icml|iclr|cvpr|acl|emnlp|aaai|sigmod|sosp|osdi|kdd)\b|会议论文", joined_head, re.I):
            loc = _find_cue_loc(rel, front[:35], r"\b(?:proceedings of|conference on|neurips|icml|iclr|cvpr|acl|emnlp|aaai|sigmod|sosp|osdi|kdd)\b|会议论文") or first_loc
            put("kind", "conference", loc)
        elif re.search(r"\b(?:technical report|lab report|progress report)\b|技术报告|实验报告|研究报告", joined_head, re.I):
            loc = _find_cue_loc(rel, front[:35], r"\b(?:technical report|lab report|progress report)\b|技术报告|实验报告|研究报告") or first_loc
            put("kind", "report", loc)
        elif re.search(r"\b(?:reading notes|meeting notes|research notes|workorder|version notes)\b|阅读笔记|会议纪要|工作单|版本说明", joined_head, re.I):
            loc = _find_cue_loc(rel, front[:35], r"\b(?:reading notes|meeting notes|research notes|workorder|version notes)\b|阅读笔记|会议纪要|工作单|版本说明") or first_loc
            put("kind", "notes", loc)
        elif "doi" in fields or re.search(r"\b(?:abstract|journal of|transactions on)\b|摘要", joined_head, re.I):
            loc = evidence.get("doi") or _find_cue_loc(rel, front[:35], r"\b(?:abstract|journal of|transactions on)\b|摘要") or first_loc
            put("kind", "paper", loc)

    return fields, evidence


def _find_cue_loc(rel: str, lines: list[tuple[str, str]], pattern: str) -> str | None:
    rx = re.compile(pattern, re.I)
    for loc_suffix, line in lines:
        if rx.search(line):
            return f"{rel}#{loc_suffix}"
    return None


def extract_metadata(source: Path, extra_catalogs: list[Path] | None = None) -> tuple[dict, dict]:
    """Auto-extract draft metadata.json and diagnostic report from a mixed research directory.

    Returns (metadata_dict, extraction_report_dict).
    """
    if linklike(source):
        raise ValueError("Source root must be a regular directory")
    source = source.resolve(strict=True)
    if not source.is_dir():
        raise ValueError("Source root must be a directory")

    catalog_records: list[dict] = []
    catalog_sources: list[str] = []

    def ingest_catalog_file(path: Path, rel_label: str):
        suffix = path.suffix.lower()
        try:
            text, _, _ = read_text_with_anomalies(path, max_bytes=2 * 1024 * 1024)
        except OSError:
            return
        found: list[dict] = []
        if suffix == ".bib":
            found = _parse_bibtex(text, rel_label)
        elif suffix == ".ris":
            found = _parse_ris(text, rel_label)
        elif suffix == ".json":
            found = _parse_csl_json(text, rel_label)
        elif suffix == ".csv":
            found = _parse_tabular_catalog(text, rel_label, ",")
        elif suffix == ".tsv":
            found = _parse_tabular_catalog(text, rel_label, "\t")
        if found:
            catalog_sources.append(rel_label)
            catalog_records.extend(found)

    for extra in extra_catalogs or []:
        if extra.is_file() and not linklike(extra):
            ingest_catalog_file(extra, extra.name)

    inv_rows = list(inventory(source))
    # First pass: collect companion bibliographic catalogs inside source
    for row in inv_rows:
        if row["status"] != "file":
            continue
        rel = row["source_path"]
        path = contained(source, rel)
        if path.suffix.lower() in {".bib", ".ris", ".json", ".csv", ".tsv"}:
            ingest_catalog_file(path, rel)

    # Index catalog records by DOI, arXiv, file hint, and normalized title
    by_doi: dict[str, list[dict]] = defaultdict(list)
    by_arxiv: dict[str, list[dict]] = defaultdict(list)
    by_file: dict[str, list[dict]] = defaultdict(list)
    by_basename: dict[str, list[dict]] = defaultdict(list)
    by_title: dict[str, list[dict]] = defaultdict(list)
    for rec in catalog_records:
        if "doi" in rec:
            by_doi[rec["doi"]].append(rec)
        if "arxiv" in rec:
            by_arxiv[rec["arxiv"]].append(rec)
            by_arxiv[re.sub(r"v\d+$", "", rec["arxiv"])].append(rec)
        if hint := rec.get("_file_hint"):
            by_file[hint.casefold()].append(rec)
            by_basename[Path(hint).name.casefold()].append(rec)
        if "title" in rec:
            nt = normalize_token(rec["title"])
            if len(nt) >= 12:
                by_title[nt].append(rec)

    metadata: dict[str, dict] = {}
    file_reports: list[dict] = []

    for row in inv_rows:
        rel = row["source_path"]
        freport: dict = {
            "source_path": rel,
            "status": row["status"],
            "anomalies": list(row.get("anomalies", [])),
            "extracted_fields": [],
            "catalog_matches": [],
            "notes": [],
        }
        if row["status"] != "file":
            if "error" in row:
                freport["error"] = row["error"]
            file_reports.append(freport)
            continue

        path = contained(source, rel)
        suffix = path.suffix.lower()
        lines: list[tuple[str, str]] = []
        info: dict[str, str] = {}
        info_loc = "doc-info"
        fields: dict = {}
        evidence: dict[str, str] = {}

        if row.get("bytes", 0) == 0:
            if "empty_file" not in freport["anomalies"]:
                freport["anomalies"].append("empty_file")
        elif suffix == ".pdf":
            p_state, pages, pdf_info = probe_pdf(path, max_pages=3)
            freport["pdf_state"] = p_state
            info = pdf_info
            info_loc = "pdf-info"
            for page_num, page_text in pages:
                for line in page_text.splitlines():
                    clean = re.sub(r"\s+", " ", line).strip()
                    if clean:
                        lines.append((f"page-{page_num}", clean))
            if p_state == "pdf_first_page_no_text" and not any(t.strip() for _, t in pages):
                if "scanned_no_text_layer" not in freport["anomalies"]:
                    freport["anomalies"].append("scanned_no_text_layer")
                fields["kind"] = "scan"
                evidence["kind"] = f"{rel}#pdf-probe:no_text_layer"
            elif p_state == "pdf_encrypted_or_restricted":
                if "encrypted_pdf" not in freport["anomalies"]:
                    freport["anomalies"].append("encrypted_pdf")
            elif p_state in {"invalid_pdf_signature", "pdf_parse_failed"}:
                if "corrupted_file" not in freport["anomalies"]:
                    freport["anomalies"].append("corrupted_file")
        elif suffix == ".docx":
            lines, info, doc_anom = _extract_docx_lines(path)
            info_loc = "core.xml"
            freport["anomalies"].extend(a for a in doc_anom if a not in freport["anomalies"])
        elif suffix == ".pptx":
            lines, info, ppt_anom = _extract_pptx_lines(path)
            info_loc = "core.xml"
            freport["anomalies"].extend(a for a in ppt_anom if a not in freport["anomalies"])
            fields["kind"] = "slides"
            evidence["kind"] = f"file extension {suffix}"
        elif suffix in {".html", ".htm"}:
            text, txt_anom, enc = read_text_with_anomalies(path)
            freport["encoding"] = enc
            freport["anomalies"].extend(a for a in txt_anom if a not in freport["anomalies"])
            hmeta, lines = _extract_html_meta_and_lines(text)
            for key, dest in (
                ("citation_title", "title"), ("html_title", "title"),
                ("citation_journal_title", "venue"), ("citation_conference_title", "venue"),
            ):
                if key in hmeta and dest not in fields:
                    fields[dest], evidence[dest] = hmeta[key][0], f"{rel}#{hmeta[key][1]}"
            if "citation_authors" in hmeta:
                alist = split_authors(hmeta["citation_authors"][0])
                if alist:
                    fields["authors"] = alist
                    evidence["authors"] = f"{rel}#{hmeta['citation_authors'][1]}"
                    fields["first_author"] = first_author_surname(alist[0])
                    evidence["first_author"] = f"{rel}#{hmeta['citation_authors'][1]}"
            if "citation_doi" in hmeta:
                if d := clean_doi(hmeta["citation_doi"][0]):
                    fields["doi"] = d
                    evidence["doi"] = f"{rel}#{hmeta['citation_doi'][1]}"
            if "citation_arxiv_id" in hmeta:
                if a := clean_arxiv(hmeta["citation_arxiv_id"][0]):
                    fields["arxiv"] = a
                    evidence["arxiv"] = f"{rel}#{hmeta['citation_arxiv_id'][1]}"
            for dk in ("citation_publication_date", "citation_date"):
                if dk in hmeta and "year" not in fields:
                    if ym := re.search(r"\b([12]\d{3})\b", hmeta[dk][0]):
                        fields["year"] = int(ym.group(1))
                        evidence["year"] = f"{rel}#{hmeta[dk][1]}"
            if "keywords" in hmeta:
                tags = normalize_tags(re.split(r"[,;；、|]+", hmeta["keywords"][0]))
                if tags:
                    fields["tags"] = tags
                    evidence["tags"] = f"{rel}#{hmeta['keywords'][1]}"
        elif suffix in {".txt", ".md", ".markdown", ".rst", ".tex"}:
            text, txt_anom, enc = read_text_with_anomalies(path)
            freport["encoding"] = enc
            freport["anomalies"].extend(a for a in txt_anom if a not in freport["anomalies"])
            for idx, line in enumerate(text.splitlines()[:120], start=1):
                clean = re.sub(r"\s+", " ", line).strip()
                if clean:
                    lines.append((f"line-{idx}", clean))
        elif suffix in {".bib", ".ris"}:
            _, txt_anom, enc = read_text_with_anomalies(path)
            freport["encoding"] = enc
            freport["anomalies"].extend(a for a in txt_anom if a not in freport["anomalies"])
            fields["kind"] = "metadata"
            evidence["kind"] = f"file extension {suffix}"
        elif suffix in SUFFIX_TYPES:
            fields["kind"] = SUFFIX_TYPES[suffix]
            evidence["kind"] = f"file extension {suffix}"

        if lines or info:
            ext_fields, ext_ev = _extract_fields_from_lines(rel, lines, info=info, info_locator=info_loc)
            for k, v in ext_fields.items():
                if k not in fields:
                    fields[k] = v
                    evidence[k] = ext_ev[k]

        # Cross-reference companion catalogs (skip matching a catalog file against itself)
        if suffix not in {".bib", ".ris", ".csv", ".tsv", ".json"}:
            matched_recs: list[tuple[str, dict]] = []
            if rel.casefold() in by_file:
                matched_recs.extend((f"path:{rel}", r) for r in by_file[rel.casefold()])
            elif Path(rel).name.casefold() in by_basename and len(by_basename[Path(rel).name.casefold()]) == 1:
                matched_recs.extend((f"filename:{Path(rel).name}", r) for r in by_basename[Path(rel).name.casefold()])
            if "doi" in fields and fields["doi"] in by_doi:
                matched_recs.extend((f"doi:{fields['doi']}", r) for r in by_doi[fields["doi"]])
            if "arxiv" in fields:
                arx = fields["arxiv"]
                base = re.sub(r"v\d+$", "", arx)
                for key in (arx, base):
                    if key in by_arxiv:
                        matched_recs.extend((f"arxiv:{key}", r) for r in by_arxiv[key])
                        break
            if not matched_recs and "title" in fields:
                nt = normalize_token(fields["title"])
                if nt in by_title:
                    matched_recs.extend((f"title:{nt[:24]}", r) for r in by_title[nt])

            # Deduplicate matched catalog records by locator
            uniq_matches: dict[str, tuple[str, dict]] = {}
            for basis, rec in matched_recs:
                uniq_matches.setdefault(rec["_locator"], (basis, rec))
            freport["catalog_matches"] = [
                {"locator": loc, "basis": basis} for loc, (basis, _) in uniq_matches.items()
            ]
            if len(uniq_matches) == 1:
                basis, rec = next(iter(uniq_matches.values()))
                for k, v in rec.items():
                    if k.startswith("_") or k == "evidence":
                        continue
                    if k not in fields or (k == "kind" and fields[k] in {"scan", "paper", "other"}):
                        fields[k] = v
                        evidence[k] = f"{rec['evidence'][k]}; matched via {basis}"
            elif len(uniq_matches) > 1:
                freport["notes"].append("ambiguous_catalog_match")

        if fields:
            entry = {**fields, "evidence": evidence}
            metadata[rel] = entry
            freport["extracted_fields"] = sorted(fields.keys())
        file_reports.append(freport)

    report = {
        "source_root": source.name,
        "total_entries": len(inv_rows),
        "extracted_files": len(metadata),
        "catalog_sources": catalog_sources,
        "catalog_records_indexed": len(catalog_records),
        "anomaly_files": sum(1 for item in file_reports if item["anomalies"]),
        "files": file_reports,
    }
    return metadata, report


def merge_metadata(auto_meta: dict, manual_meta: dict) -> dict:
    """Merge user/manual metadata on top of auto-extracted draft; manual fields take precedence."""
    merged = json.loads(json.dumps(auto_meta))
    for rel, rec in manual_meta.items():
        if rel not in merged:
            merged[rel] = json.loads(json.dumps(rec))
            continue
        base = merged[rel]
        base_ev = base.setdefault("evidence", {})
        rec_ev = rec.get("evidence", {}) if isinstance(rec.get("evidence"), dict) else {}
        for k, v in rec.items():
            if k == "evidence":
                continue
            base[k] = v
            if k in rec_ev:
                base_ev[k] = rec_ev[k]
    return merged


def read_metadata(path: Path | None) -> dict:
    if path is None:
        return {}
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("Metadata must be a JSON object keyed by input path")
    for relative, fields in data.items():
        portable_relative(relative)
        if not isinstance(fields, dict):
            raise ValueError(f"Expected metadata fields for {relative}")
    return data


def enrich(row: dict, record: dict, notes: list[str]) -> dict:
    metadata: dict = {}
    if not isinstance(record.get("evidence", {}), dict):
        notes.append("invalid_evidence_map")
        record = {}
    evidence = record.get("evidence", {})
    for field in sorted(FIELDS & record.keys()):
        val = record[field]
        loc = evidence.get(field)
        if val is None or val == "" or val == []:
            continue
        if not isinstance(loc, str) or not loc.strip():
            notes.append(f"missing_evidence:{field}")
            continue
        if field in {"tags", "authors"}:
            if not isinstance(val, list) or not val or not all(isinstance(x, str) and x.strip() for x in val):
                notes.append(f"invalid_field:{field}")
                continue
            val = list(dict.fromkeys(item.strip() for item in val))
        elif field == "preferred":
            if not isinstance(val, bool):
                notes.append(f"invalid_field:{field}")
                continue
        elif not isinstance(val, str) and not (field == "year" and type(val) is int):
            notes.append(f"invalid_field:{field}")
            continue
        else:
            val = str(val).strip()
        if field == "doi":
            match = DOI.fullmatch(val)
            if not match:
                notes.append("invalid_doi")
                continue
            val = match[1].lower()
        if field == "arxiv":
            match = ARXIV.fullmatch(val)
            if not match:
                notes.append("invalid_arxiv")
                continue
            val = match[1].lower() + (match[2] or "").lower()
        if field == "year" and not re.fullmatch(r"[12]\d{3}", val):
            notes.append("invalid_year")
            continue
        if field == "kind" and val not in KINDS:
            notes.append("invalid_kind")
            continue
        metadata[field] = {"value": val, "source": loc}
    suffix = Path(row["source_path"]).suffix.lower()
    if "kind" not in metadata and suffix in SUFFIX_TYPES:
        metadata["kind"] = {"value": SUFFIX_TYPES[suffix], "source": f"file extension {suffix}"}
    return metadata


def value(row: dict, field: str, default=None):
    return row.get("metadata", {}).get(field, {}).get("value", default)


def preference(row: dict):
    return (
        not value(row, "preferred", False),
        -len(row["metadata"]),
        row["source_path"].casefold(),
        row["source_path"],
    )


def identity(row: dict) -> set[str]:
    ids = set()
    if doi := value(row, "doi"):
        ids.add("doi:" + doi)
    if arxiv := value(row, "arxiv"):
        ids.add("arxiv:" + re.sub(r"v\d+$", "", arxiv))
    if value(row, "title") and value(row, "first_author") and value(row, "year"):
        title = normalize_token(value(row, "title"))
        author = normalize_token(value(row, "first_author"))
        if len(title) >= 8 and author:
            ids.add(f"title-author-year:{title}|{author}|{value(row, 'year')}")
    elif value(row, "title"):
        title = normalize_token(value(row, "title"))
        if len(title) >= 16:
            ids.add(f"title:{title}")
    return ids


def assign_destinations(rows: list[dict], hierarchy: tuple[str, ...]):
    hashes = defaultdict(list)
    families = defaultdict(list)
    by_path = {row["source_path"]: row for row in rows}
    for row in rows:
        hashes[row["sha256"]].append(row)
        for key in sorted(identity(row)):
            families[key].append(row)
        row["relationships"] = []
        row["assessment"] = "distinct_bytes"
        row["exact_duplicate_of"] = None
        row["duplicate_group"] = None
        row["preferred_source"] = None

    for digest, matches in hashes.items():
        if len(matches) == 1:
            continue
        group_id = digest[:16]
        first, *remaining = sorted(matches, key=preference)
        first["assessment"] = "exact_duplicate_canonical"
        first["duplicate_group"] = group_id
        for duplicate in remaining:
            duplicate["assessment"] = "exact_duplicate"
            duplicate["exact_duplicate_of"] = first["source_path"]
            duplicate["duplicate_group"] = group_id
        for field in ("title", "doi", "arxiv", "kind", "version"):
            values = {str(value(item, field)).casefold() for item in matches if value(item, field)}
            if len(values) > 1:
                for item in matches:
                    item["uncertainty"].append(f"conflicting_exact_alias_metadata:{field}")

    for key, matches in sorted(families.items()):
        if len({row["sha256"] for row in matches}) < 2:
            continue
        main = [row for row in matches if row["assessment"] != "exact_duplicate" and value(row, "kind") != "supplement"]
        marked = [row for row in main if value(row, "preferred", False)]
        weak_basis = key.startswith(("title-author-year:", "title:"))
        preferred = marked[0]["source_path"] if len(marked) == 1 and not weak_basis else None
        sources = sorted(row["source_path"] for row in matches)
        for row in matches:
            row["relationships"].append({
                "basis": key,
                "status": "possible_related_versions_or_roles",
                "members": sources,
            })
            if preferred:
                row["preferred_source"] = preferred
    for row in rows:
        target = value(row, "relation_to")
        if target:
            if target in by_path and target != row["source_path"]:
                row["relationships"].append({
                    "basis": row["metadata"]["relation_to"]["source"],
                    "status": "documented_relation",
                    "members": [row["source_path"], target],
                })
            else:
                row["uncertainty"].append("relation_target_unavailable")

    used = set()
    for row in sorted(rows, key=preference):
        original = Path(row["source_path"])
        project = safe_part(value(row, "project", "unassigned"), 35)
        kind = value(row, "kind", "unclassified")
        year = value(row, "year", "unknown-year")
        role = {"project": project, "kind": kind, "year": year}
        prefixes = ["library", *(role[key] for key in hierarchy)]
        if row["assessment"] == "exact_duplicate":
            prefixes = ["duplicates", row["sha256"][:16]]
        author = value(row, "first_author")
        version = value(row, "version")
        name = " - ".join(filter(None, [author, value(row, "year"), value(row, "title", original.stem), version]))
        name = safe_part(name, 85)
        ext = safe_part(original.suffix.lower(), 14) if original.suffix else ""
        if ext and not ext.startswith("."):
            ext = "." + ext
        candidate = "/".join([*prefixes, name + ext])
        folded = candidate.casefold()
        if folded in used:
            row["uncertainty"].append("destination_name_collision")
            fingerprint = hashlib.sha256(row["source_path"].encode()).hexdigest()
            for length in range(10, 65, 2):
                candidate = "/".join([*prefixes, f"{name}--{fingerprint[:length]}{ext}"])
                folded = candidate.casefold()
                if folded not in used:
                    break
            else:
                raise ValueError(f"Could not allocate unique path for {row['source_path']}")
        used.add(folded)
        row["destination_path"] = candidate


def copy_checked(source: Path, target: Path, expected: str) -> str:
    if os.path.lexists(target):
        if target.is_file() and sha256(target) == expected:
            return "already_present"
        raise FileExistsError(f"Destination exists with different content: {target.name}")
    with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".incoming-", delete=False) as temp:
        staged = Path(temp.name)
        try:
            with source.open("rb") as contents:
                shutil.copyfileobj(contents, temp, length=1024 * 1024)
            temp.flush()
            os.fsync(temp.fileno())
            temp.close()
            if sha256(staged) != expected:
                raise OSError("Source differed from inventory during copy")
            try:
                os.link(staged, target)
            except FileExistsError:
                if not linklike(target) and target.is_file() and sha256(target) == expected:
                    return "already_present"
                raise
            return "copied"
        finally:
            staged.unlink(missing_ok=True)


def write_text_atomic(path: Path, content: str, encoding: str = "utf-8"):
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding=encoding, newline="", delete=False) as file:
        temporary = Path(file.name)
        try:
            file.write(content)
            file.flush()
            file.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def write_json(path: Path, data):
    write_text_atomic(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def _render_folder_tree(paths: list[str]) -> str:
    tree: dict = {}
    for p in sorted(paths):
        node = tree
        for part in p.split("/"):
            node = node.setdefault(part, {})
    lines: list[str] = []

    def walk(node: dict, prefix: str = ""):
        items = list(node.items())
        for idx, (name, children) in enumerate(items):
            last = idx == len(items) - 1
            connector = "└── " if last else "├── "
            lines.append(f"{prefix}{connector}{name}{'/' if children else ''}")
            if children:
                walk(children, prefix + ("    " if last else "│   "))

    walk(tree)
    return "\n".join(lines) if lines else "(empty)"


def render_before_after_report(result: dict, hierarchy: tuple[str, ...]) -> str:
    rows = result["files"]
    counts = result["counts"]
    kind_counts: dict[str, int] = defaultdict(int)
    dup_clusters: dict[str, list[dict]] = defaultdict(list)
    near_clusters: dict[str, dict] = {}
    anomaly_rows: list[dict] = []
    destinations: list[str] = []

    for row in rows:
        k = value(row, "kind", "unclassified") if "metadata" in row else row["status"]
        kind_counts[k] += 1
        if dest := row.get("destination_path"):
            destinations.append(dest)
        if grp := row.get("duplicate_group"):
            dup_clusters[grp].append(row)
        for rel_info in row.get("relationships", []):
            basis = rel_info["basis"]
            near_clusters.setdefault(basis, {
                "basis": basis,
                "status": rel_info["status"],
                "members": rel_info["members"],
                "preferred": row.get("preferred_source"),
            })
            if row.get("preferred_source") and not near_clusters[basis]["preferred"]:
                near_clusters[basis]["preferred"] = row["preferred_source"]
        if (row.get("anomalies") or row.get("uncertainty") or row.get("error")
                or row["status"] not in {"planned", "copied", "already_present"}):
            anomaly_rows.append(row)

    def esc(cell: str) -> str:
        return str(cell).replace("|", "\\|").replace("\n", " ")

    lines = [
        "# Research Library Organization Report (Before / After)",
        "",
        "## 1. Run Summary",
        f"- **Mode**: `{result['mode']}`",
        f"- **Overall Status**: `{result['status']}`",
        f"- **Hierarchy**: `{', '.join(hierarchy)}`",
        f"- **Total Input Entries**: {len(rows)}",
        f"- **Status Counts**: " + ", ".join(f"`{k}`: {v}" for k, v in sorted(counts.items())),
        f"- **Exact Duplicate Clusters (SHA-256)**: {len(dup_clusters)}",
        f"- **Near-Duplicate / Version Clusters**: {len(near_clusters)}",
        f"- **Entries with Anomalies / Warnings / Errors**: {len(anomaly_rows)}",
        "",
        "## 2. File Types Distribution",
        "| Kind / State | Count |",
        "|---|---|",
    ]
    for k, v in sorted(kind_counts.items()):
        lines.append(f"| `{esc(k)}` | {v} |")

    lines.extend([
        "",
        "## 3. Target Folder Tree (After)",
        "```text",
        _render_folder_tree(destinations),
        "```",
        "",
        "## 4. Before -> After Mapping (Provenance & Permissions)",
        "| Source Path | Destination Path | Kind | Version | SHA-256 (12) | Mode | Status |",
        "|---|---|---|---|---|---|---|",
    ])
    for row in rows:
        lines.append(
            f"| `{esc(row['source_path'])}` "
            f"| `{esc(row.get('destination_path', '-'))}` "
            f"| `{esc(value(row, 'kind', 'unclassified') if 'metadata' in row else '-')}` "
            f"| `{esc(value(row, 'version', '-') if 'metadata' in row else '-')}` "
            f"| `{esc((row.get('sha256') or '-')[:12])}` "
            f"| `{esc(row.get('mode', '-'))}` "
            f"| `{esc(row['status'])}` |"
        )

    lines.extend(["", "## 5. Exact Duplicate Clusters (SHA-256)"])
    if not dup_clusters:
        lines.append("No exact byte-identical duplicates detected.")
    else:
        lines.extend([
            "| Cluster ID | Canonical Kept | Quarantined Duplicates | Alias Metadata Conflicts |",
            "|---|---|---|---|",
        ])
        for grp, members in sorted(dup_clusters.items()):
            canon = next((m["source_path"] for m in members if m["assessment"] == "exact_duplicate_canonical"), "-")
            dups = ", ".join(f"`{m['source_path']}`" for m in members if m["assessment"] == "exact_duplicate")
            conflicts = sorted({u for m in members for u in m.get("uncertainty", []) if u.startswith("conflicting_exact_alias_metadata:")})
            lines.append(f"| `{grp}` | `{esc(canon)}` | {dups or '-'} | {', '.join(conflicts) or 'none'} |")

    lines.extend(["", "## 6. Near-Duplicate & Version Clusters (All Distinct Hashes Preserved)"])
    if not near_clusters:
        lines.append("No near-duplicate or documented version clusters detected.")
    else:
        lines.extend([
            "| Cluster Basis | Relation Type | Members | Evidenced Preferred |",
            "|---|---|---|---|",
        ])
        for basis, info in sorted(near_clusters.items()):
            members_str = ", ".join(f"`{esc(m)}`" for m in info["members"])
            pref = f"`{esc(info['preferred'])}`" if info.get("preferred") else "unconfirmed"
            lines.append(f"| `{esc(basis)}` | `{esc(info['status'])}` | {members_str} | {pref} |")

    lines.extend(["", "## 7. Anomalies, Uncertainties & Exception Handling"])
    if not anomaly_rows:
        lines.append("No anomalies, warnings, or errors recorded.")
    else:
        lines.extend([
            "| Source Path | Status | Anomalies | Uncertainty / Warnings | Error |",
            "|---|---|---|---|---|",
        ])
        for row in anomaly_rows:
            anoms = ", ".join(row.get("anomalies", [])) or "-"
            unc = ", ".join(row.get("uncertainty", [])) or "-"
            err = row.get("error", "-")
            lines.append(
                f"| `{esc(row['source_path'])}` | `{esc(row['status'])}` "
                f"| `{esc(anoms)}` | `{esc(unc)}` | {esc(err)} |"
            )

    lines.extend([
        "",
        "## 8. Verification, Search & Rollback",
        "- **Idempotency**: Re-running `apply` with the same source, metadata, and hierarchy reuses verified copies (`already_present`) without duplicating or clobbering files.",
        "- **Search Index**: Query `library-index.json` via `python organize.py search --index <output>/library-index.json --query <term>`.",
        "- **Rollback**: Remove only tool-created unmodified copies using `python organize.py rollback --output <output>` (audited via `operations.jsonl`, recorded to `recovery.json`).",
        "",
    ])
    return "\n".join(lines)


def organize(
    source: Path,
    output: Path,
    metadata_path: Path | None = None,
    *,
    apply: bool = False,
    hierarchy: tuple[str, ...] = ("project", "kind", "year"),
    auto_extract: bool = False,
):
    if linklike(source):
        raise ValueError("Source root must be a regular directory")
    if os.path.lexists(output) and linklike(output):
        raise ValueError("Output root must be a regular directory")
    source, output = source.resolve(strict=True), output.resolve()
    if not source.is_dir() or source == output or source in output.parents or output in source.parents:
        raise ValueError("Source and output must be disjoint directories")

    manual_metadata = read_metadata(metadata_path)
    extraction_report = None
    if auto_extract:
        auto_meta, extraction_report = extract_metadata(source)
        metadata = merge_metadata(auto_meta, manual_metadata)
    else:
        metadata = manual_metadata

    rows = list(inventory(source))
    for row in rows:
        row["uncertainty"] = []
        if row["status"] == "file":
            row["metadata"] = enrich(row, metadata.get(row["source_path"], {}), row["uncertainty"])
            row["missing"] = sorted({"title", "authors", "year", "venue", "doi", "kind"} - row["metadata"].keys())
            if row.get("pdf_state") not in (None, "pdf_first_page_text_present"):
                row["uncertainty"].append(row["pdf_state"])
            for flag in row.get("anomalies", []):
                if flag in {"encrypted_pdf", "scanned_no_text_layer", "corrupted_file", "mojibake_encoding", "empty_file", "permission_denied"}:
                    if flag not in row["uncertainty"]:
                        row["uncertainty"].append(flag)
    ready = [row for row in rows if row["status"] == "file"]
    assign_destinations(ready, hierarchy)

    output.mkdir(parents=True, exist_ok=True)
    if extraction_report is not None:
        write_json(contained(output, "auto-metadata.json"), metadata)
        write_json(contained(output, "auto-extraction-report.json"), extraction_report)

    manifest = contained(output, "library-index.json")
    ledger_path = contained(output, "operations.jsonl")
    output_log = ledger_path.open("a", encoding="utf-8") if apply else None
    try:
        for row in ready:
            row["status"] = "planned"
            if apply:
                try:
                    target = contained(output, row["destination_path"], create=True)
                    original = contained(source, row["source_path"])
                    row["status"] = copy_checked(original, target, row["sha256"])
                except OSError as error:
                    row.update(status="copy_failed", error=str(error))
                output_log.write(json.dumps({
                    key: row[key] for key in ("source_path", "destination_path", "sha256", "status")
                }, ensure_ascii=False) + "\n")
                output_log.flush()
    finally:
        if output_log:
            output_log.close()

    counts = defaultdict(int)
    for row in rows:
        counts[row["status"]] += 1
    result = {
        "mode": "apply" if apply else "plan",
        "hierarchy": list(hierarchy),
        "counts": dict(counts),
        "status": "partial" if any(state not in {"planned", "copied", "already_present"} for state in counts) else "complete",
        "unknown_metadata_paths": sorted(metadata.keys() - {row["source_path"] for row in rows}),
        "files": rows,
    }
    write_json(manifest, result)

    # Write CSV atomically (preserve original first 8 columns, append useful query columns)
    csv_lines: list[str] = []
    import io
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "source_path", "destination_path", "status", "sha256",
        "kind", "title", "doi", "tags",
        "year", "first_author", "version", "assessment", "duplicate_group", "anomalies",
    ])
    for row in rows:
        record = [row.get(field, "") or "" for field in ("source_path", "destination_path", "status", "sha256")]
        record.extend(str(value(row, field, "") or "") if "metadata" in row else "" for field in ("kind", "title", "doi"))
        record.append(" | ".join(value(row, "tags", [])) if "metadata" in row else "")
        record.extend(str(value(row, field, "") or "") if "metadata" in row else "" for field in ("year", "first_author", "version"))
        record.append(row.get("assessment", "") or "")
        record.append(row.get("duplicate_group", "") or "")
        record.append(" | ".join(row.get("anomalies", [])))
        writer.writerow(["'" + item if item.startswith(("=", "+", "-", "@", "\t", "\r", "\n")) else item for item in record])
    write_text_atomic(contained(output, "library-index.csv"), buf.getvalue(), encoding="utf-8-sig")

    # Write human-readable before/after report
    write_text_atomic(contained(output, "before-after-report.md"), render_before_after_report(result, hierarchy))
    return result


def search_index(
    index_path: Path,
    *,
    query: str | None = None,
    tag: str | None = None,
    kind: str | None = None,
    year: str | None = None,
    author: str | None = None,
    doi: str | None = None,
    arxiv: str | None = None,
    project: str | None = None,
    duplicate_group: str | None = None,
    anomaly: str | None = None,
    status: str | None = None,
    version: str | None = None,
    missing: str | None = None,
) -> dict:
    """Query library-index.json by structured facets or free text, returning exact paths & evidence locators."""
    data = json.loads(index_path.read_text(encoding="utf-8-sig"))
    files = data.get("files", [])
    norm_doi = clean_doi(doi) if doi else None
    norm_arxiv = clean_arxiv(arxiv) if arxiv else None
    q_fold = query.casefold().strip() if query else None
    matches = []

    for row in files:
        hit_fields: list[str] = []

        if kind:
            rk = str(value(row, "kind", "") or "").casefold()
            if rk != kind.casefold().strip():
                continue
            hit_fields.append("kind")

        if year:
            ry = str(value(row, "year", "") or "")
            if ry != str(year).strip():
                continue
            hit_fields.append("year")

        if project:
            rp = str(value(row, "project", "") or "").casefold()
            if project.casefold().strip() not in rp:
                continue
            hit_fields.append("project")

        if version:
            rv = str(value(row, "version", "") or "").casefold()
            if version.casefold().strip() not in rv:
                continue
            hit_fields.append("version")

        if status:
            if str(row.get("status", "")).casefold() != status.casefold().strip():
                continue
            hit_fields.append("status")

        if tag:
            tf = tag.casefold().strip()
            rtags = [str(t).casefold() for t in (value(row, "tags", []) or [])]
            if not any(tf in t for t in rtags):
                continue
            hit_fields.append("tags")

        if author:
            af = author.casefold().strip()
            candidates = [str(value(row, "first_author", "") or "")] + [str(a) for a in (value(row, "authors", []) or [])]
            if not any(af in c.casefold() for c in candidates):
                continue
            hit_fields.append("authors")

        if doi:
            rdoi = str(value(row, "doi", "") or "").casefold()
            target = (norm_doi or doi).casefold().strip()
            if not rdoi or target not in rdoi:
                continue
            hit_fields.append("doi")

        if arxiv:
            rarx = str(value(row, "arxiv", "") or "").casefold()
            target = (norm_arxiv or arxiv).casefold().strip()
            if not rarx or target not in rarx:
                continue
            hit_fields.append("arxiv")

        if duplicate_group:
            dg = duplicate_group.casefold().strip()
            row_dg = (row.get("duplicate_group") or "").casefold()
            rels = row.get("relationships", [])
            if dg in {"any", "exact"}:
                if not row_dg:
                    continue
            elif dg in {"near", "related", "version"}:
                if not rels:
                    continue
            else:
                in_exact = bool(row_dg and row_dg.startswith(dg))
                in_rel = any(dg in str(r.get("basis", "")).casefold() for r in rels)
                if not (in_exact or in_rel):
                    continue
            hit_fields.append("duplicate_group")

        if anomaly:
            af = anomaly.casefold().strip()
            row_anoms = [str(a).casefold() for a in row.get("anomalies", [])]
            row_unc = [str(u).casefold() for u in row.get("uncertainty", [])]
            bad_status = row.get("status") not in {"planned", "copied", "already_present"}
            if af == "any":
                if not (row_anoms or row_unc or bad_status or row.get("error")):
                    continue
            else:
                if af not in row_anoms and not any(af in u for u in row_unc) and str(row.get("status", "")).casefold() != af:
                    continue
            hit_fields.append("anomaly")

        if missing:
            mf = missing.casefold().strip()
            if mf not in [str(m).casefold() for m in row.get("missing", [])]:
                continue
            hit_fields.append("missing")

        if q_fold:
            q_hits = []
            for key in ("source_path", "destination_path", "sha256", "status", "assessment", "error"):
                if q_fold in str(row.get(key, "") or "").casefold():
                    q_hits.append(key)
            for fname, fobj in row.get("metadata", {}).items():
                if q_fold in json.dumps(fobj.get("value"), ensure_ascii=False).casefold():
                    q_hits.append(f"metadata.{fname}")
                elif q_fold in str(fobj.get("source", "")).casefold():
                    q_hits.append(f"evidence.{fname}")
            if any(q_fold in str(a).casefold() for a in row.get("anomalies", [])):
                q_hits.append("anomalies")
            if any(q_fold in str(u).casefold() for u in row.get("uncertainty", [])):
                q_hits.append("uncertainty")
            if not q_hits:
                continue
            hit_fields.extend(q_hits)

        matches.append({
            "source_path": row["source_path"],
            "destination_path": row.get("destination_path"),
            "status": row.get("status"),
            "sha256": row.get("sha256"),
            "assessment": row.get("assessment"),
            "duplicate_group": row.get("duplicate_group"),
            "exact_duplicate_of": row.get("exact_duplicate_of"),
            "preferred_source": row.get("preferred_source"),
            "metadata": row.get("metadata", {}),
            "relationships": row.get("relationships", []),
            "anomalies": row.get("anomalies", []),
            "uncertainty": row.get("uncertainty", []),
            "missing": row.get("missing", []),
            "matched_fields": list(dict.fromkeys(hit_fields)),
        })

    active_filters = {
        k: v for k, v in (
            ("query", query), ("tag", tag), ("kind", kind), ("year", year),
            ("author", author), ("doi", doi), ("arxiv", arxiv), ("project", project),
            ("duplicate_group", duplicate_group), ("anomaly", anomaly),
            ("status", status), ("version", version), ("missing", missing),
        ) if v is not None
    }
    return {
        "index": index_path.name,
        "filters": active_filters,
        "total_files": len(files),
        "matched_count": len(matches),
        "matches": matches,
    }


def format_search_table(payload: dict) -> str:
    lines = [
        f"Matched {payload['matched_count']} / {payload['total_files']} entries (filters: {payload['filters']})",
        "| Source Path | Destination Path | Kind | Year | Title | Evidence Sample |",
        "|---|---|---|---|---|---|",
    ]
    for m in payload["matches"]:
        meta = m.get("metadata", {})
        kind = meta.get("kind", {}).get("value", "-")
        year = meta.get("year", {}).get("value", "-")
        title = meta.get("title", {}).get("value", "-")
        ev = next((f"{k}@{v['source']}" for k, v in meta.items() if isinstance(v, dict) and v.get("source")), "-")
        lines.append(
            f"| {m['source_path']} | {m.get('destination_path') or '-'} | {kind} | {year} | {title} | {ev} |"
        )
    return "\n".join(lines)


def rollback(output: Path):
    if linklike(output):
        raise ValueError("Output root must be a regular directory")
    output = output.resolve(strict=True)
    log_path = contained(output, "operations.jsonl")
    if not log_path.is_file():
        raise ValueError("No operations.jsonl found")
    latest = {}
    with log_path.open(encoding="utf-8") as file:
        for line in file:
            try:
                operation = json.loads(line)
            except json.JSONDecodeError:
                raise ValueError("Operations log is incomplete; inspect it before recovery")
            if operation["status"] in ("copied", "removed", "already_absent"):
                latest[operation["destination_path"]] = operation
    results = []
    with log_path.open("a", encoding="utf-8") as ledger:
        for relative, operation in sorted(latest.items()):
            if operation["status"] in {"removed", "already_absent"}:
                continue
            try:
                parts = portable_relative(relative)
                if (len(parts) < 2 or parts[0] not in {"library", "duplicates"}
                        or any(part != part.rstrip(" .") for part in parts)):
                    raise ValueError("Path is outside managed output folders")
                target = contained(output, relative)
                if not target.exists():
                    state = "already_absent"
                elif not target.is_file() or sha256(target) != operation["sha256"]:
                    state = "preserved_changed"
                else:
                    target.unlink()
                    state = "removed"
            except (OSError, ValueError) as error:
                results.append({**operation, "status": "recovery_failed", "error": str(error)})
                continue
            event = {**operation, "status": state}
            if state in {"removed", "already_absent"}:
                ledger.write(json.dumps(event, ensure_ascii=False) + "\n")
                ledger.flush()
            results.append(event)
    write_json(contained(output, "recovery.json"), {"records": results})
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)

    ext = actions.add_parser("extract-meta", help="Auto-extract evidence-backed draft metadata.json from mixed files")
    ext.add_argument("--source", type=Path, required=True)
    ext.add_argument("--output", type=Path, required=True, help="Output path for draft metadata.json")
    ext.add_argument("--report", type=Path, help="Optional output path for extraction diagnostic report JSON")
    ext.add_argument("--catalog", type=Path, action="append", default=[], help="Optional external .bib/.ris/.json/.csv/.tsv catalog")

    for action in ("plan", "apply"):
        command = actions.add_parser(action)
        command.add_argument("--source", type=Path, required=True)
        command.add_argument("--output", type=Path, required=True)
        command.add_argument("--metadata", type=Path)
        command.add_argument("--hierarchy", default="project,kind,year")
        command.add_argument("--auto-extract", action="store_true", help="Auto-extract draft metadata from source before applying")

    srch = actions.add_parser("search", help="Query library-index.json by facets or text")
    srch.add_argument("--index", type=Path, required=True)
    srch.add_argument("--query")
    srch.add_argument("--tag")
    srch.add_argument("--kind")
    srch.add_argument("--year")
    srch.add_argument("--author")
    srch.add_argument("--doi")
    srch.add_argument("--arxiv")
    srch.add_argument("--project")
    srch.add_argument("--duplicate-group")
    srch.add_argument("--anomaly")
    srch.add_argument("--status")
    srch.add_argument("--version")
    srch.add_argument("--missing")
    srch.add_argument("--format", choices=("json", "table"), default="json")

    actions.add_parser("rollback").add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.action == "extract-meta":
            meta, report = extract_metadata(args.source, extra_catalogs=args.catalog)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            write_json(args.output, meta)
            report_path = args.report or args.output.with_name(args.output.stem + "-report.json")
            report_path.parent.mkdir(parents=True, exist_ok=True)
            write_json(report_path, report)
            print(json.dumps({
                "total_entries": report["total_entries"],
                "extracted_files": report["extracted_files"],
                "catalog_sources": report["catalog_sources"],
                "anomaly_files": report["anomaly_files"],
                "metadata_path": args.output.name,
                "report_path": report_path.name,
            }, ensure_ascii=False))
            return 0
        if args.action == "search":
            payload = search_index(
                args.index,
                query=args.query, tag=args.tag, kind=args.kind, year=args.year,
                author=args.author, doi=args.doi, arxiv=args.arxiv, project=args.project,
                duplicate_group=args.duplicate_group, anomaly=args.anomaly,
                status=args.status, version=args.version, missing=args.missing,
            )
            if args.format == "table":
                print(format_search_table(payload))
            else:
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            return 0
        if args.action == "rollback":
            results = rollback(args.output)
            print(json.dumps({"recovery_entries": len(results)}, ensure_ascii=False))
            return int(any(record["status"] in {"recovery_failed", "preserved_changed"} for record in results))
        hierarchy = tuple(args.hierarchy.split(","))
        if len(set(hierarchy)) != len(hierarchy) or set(hierarchy) - {"project", "kind", "year"}:
            raise ValueError("Hierarchy must use unique project, kind and/or year components")
        result = organize(
            args.source, args.output, args.metadata,
            apply=args.action == "apply", hierarchy=hierarchy, auto_extract=args.auto_extract,
        )
        print(json.dumps({key: result[key] for key in ("status", "mode", "counts")}, ensure_ascii=False))
        return int(result["status"] == "partial")
    except (OSError, ValueError) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
