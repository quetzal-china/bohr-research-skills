"""Verify the retained public cells against the original HTML pages."""
from hashlib import sha256
from html import unescape
import re
import unicodedata
from urllib.request import urlopen, Request


def plain(text):
    text = re.sub(r'<[^>]+>', '', text)
    return ' '.join(unicodedata.normalize('NFKC', unescape(text)).split())


def extract(raw, anchor):
    """Section text or a numbered HTML row and cell, 1-based including header rows."""
    section, mark, cell_id = anchor.partition("@")
    match = re.search(r'<section\b[^>]*\bid="' + re.escape(section) + r'"[^>]*>', raw)
    if not match:
        raise ValueError("Section not found: " + section)
    body = raw[match.end():]
    depth = 1
    for tag in re.finditer(r'</?section\b', body):
        depth += -1 if tag[0].startswith("</") else 1
        if depth == 0:
            body = body[:tag.start()]
            break
    else:
        raise ValueError("Truncated section: " + section)
    if mark:
        i, j = map(int, cell_id.split("."))
        rows = re.findall(r'<tr\b[^>]*>(.*?)</tr>', body, re.S)
        cells = re.findall(r'<t[dh]\b[^>]*>(.*?)</t[dh]>', rows[i-1], re.S)
        body = cells[j-1]
    return plain(body)


def verify(data, folder=None):
    count = 0
    for doc in data["documents"]:
        key = doc["source_document_id"]
        if not re.fullmatch(r"PMC\d+", key):
            raise ValueError("Unsupported source")
        if folder:
            payload = (folder / (key + ".html")).read_bytes()
        else:
            url = f"https://pmc.ncbi.nlm.nih.gov/articles/{key}/"
            with urlopen(Request(url, headers={"User-Agent": "ResearchMatrix/1.0"}), timeout=45) as stream:
                payload = stream.read()
        raw = payload.decode("utf8")
        if f'name="citation_doi" content="{doc["study"]}"' not in raw:
            raise ValueError(f"{key} DOI mismatch or access denied")
        if doc["snapshot_sha256"] != sha256(payload).hexdigest():
            print(key, "HTML bytes differ, checking fields independently")
        for pid, snippet in doc["paragraphs"].items():
            text = extract(raw, pid.split("#")[0])
            if plain(snippet) not in text:
                raise ValueError(f"{key} {pid} source changed or evidence mismatch: {snippet!r}")
            count += 1
    return count

