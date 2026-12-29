#!/usr/bin/env python3
"""Direct-input library inventory & anomaly inspector (stdlib-first, optional PDF support)."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

DOI_RE = re.compile(r"\b10\.\d{4,9}/[-._;()/:A-Za-z0-9]+\b")
ARXIV_RE = re.compile(r"\barXiv:\s*\d{4}\.\d{4,5}(?:v\d+)?\b", re.IGNORECASE)
VERSION_CUE_RE = re.compile(r"(?:^|[_\-\s.])(v\d+|rev\d*|final|draft|copy|old|new|preprint|accepted|published|errat\w*)(?:$|[_\-\s.])", re.IGNORECASE)
ACL_NAME_RE = re.compile(r"(?:acl|perm|access|visib|restrict|manifest|policy|auth|confidential|embargo)", re.IGNORECASE)
TEXT_EXTS = {".txt", ".md", ".csv", ".tsv", ".json", ".jsonl", ".yaml", ".yml", ".xml", ".html", ".htm", ".tex", ".bib", ".ris"}


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _probe_pdf(path: Path) -> dict[str, Any]:
    info: dict[str, Any] = {"pages": None, "text_chars": 0, "empty_pages": [], "parser": "none", "sample_dois": []}
    try:
        import pymupdf  # type: ignore
        doc = pymupdf.open(str(path))
        try:
            info["parser"] = "pymupdf"
            info["pages"] = len(doc)
            texts = []
            for idx, page in enumerate(doc):
                t = page.get_text("text").strip()
                info["text_chars"] += len(t)
                if len(t) < 20:
                    info["empty_pages"].append(idx + 1)
                if idx < 10:
                    texts.append(t)
            joined = "\n".join(texts)
            info["sample_dois"] = sorted(set(DOI_RE.findall(joined)))[:10]
        finally:
            doc.close()
        return info
    except Exception:
        pass
    try:
        from pypdf import PdfReader  # type: ignore
        reader = PdfReader(str(path))
        info["parser"] = "pypdf"
        info["pages"] = len(reader.pages)
        texts = []
        for idx, page in enumerate(reader.pages):
            t = (page.extract_text() or "").strip()
            info["text_chars"] += len(t)
            if len(t) < 20:
                info["empty_pages"].append(idx + 1)
            if idx < 10:
                texts.append(t)
        joined = "\n".join(texts)
        info["sample_dois"] = sorted(set(DOI_RE.findall(joined)))[:10]
    except Exception:
        pass
    return info


def inspect_directory(input_dir: Path) -> dict[str, Any]:
    files_info: list[dict[str, Any]] = []
    by_hash: dict[str, list[str]] = defaultdict(list)
    by_stem: dict[str, list[str]] = defaultdict(list)
    acl_candidates: list[str] = []
    unreadable_or_scanned: list[dict[str, Any]] = []
    version_cues: list[dict[str, Any]] = []

    for path in sorted(input_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(input_dir).as_posix()
        ext = path.suffix.lower()
        size = path.stat().st_size
        digest = _sha256_file(path)
        by_hash[digest].append(rel)
        norm_stem = re.sub(r"[_\-\s.]?(?:v\d+|rev\d*|final|draft|copy|\(\d+\))$", "", path.stem, flags=re.IGNORECASE).lower()
        if norm_stem:
            by_stem[norm_stem].append(rel)

        entry: dict[str, Any] = {
            "path": rel,
            "ext": ext,
            "size_bytes": size,
            "sha256": digest[:16],
            "sha256_full": digest,
        }
        if ACL_NAME_RE.search(rel):
            acl_candidates.append(rel)
            entry["is_acl_or_manifest_candidate"] = True

        cues = VERSION_CUE_RE.findall(path.name)
        if cues:
            entry["filename_version_cues"] = cues
            version_cues.append({"path": rel, "cues": cues})

        if ext in TEXT_EXTS:
            try:
                raw = path.read_text(encoding="utf-8-sig")
                entry["readable"] = True
                entry["chars"] = len(raw)
                entry["lines"] = len(raw.splitlines())
                dois = sorted(set(DOI_RE.findall(raw)))[:10]
                arxivs = sorted(set(ARXIV_RE.findall(raw)))[:10]
                if dois:
                    entry["dois"] = dois
                if arxivs:
                    entry["arxiv_ids"] = arxivs
                if ext in {".csv", ".tsv"}:
                    delim = "\t" if ext == ".tsv" else ","
                    rows = list(csv.reader(raw.splitlines(), delimiter=delim))
                    entry["headers"] = rows[0][:30] if rows else []
                    entry["row_count"] = max(0, len(rows) - 1)
                elif ext == ".json":
                    try:
                        obj = json.loads(raw)
                        entry["json_type"] = type(obj).__name__
                        if isinstance(obj, dict):
                            entry["top_keys"] = list(obj.keys())[:25]
                        elif isinstance(obj, list):
                            entry["item_count"] = len(obj)
                    except Exception as exc:
                        entry["json_error"] = str(exc)
            except UnicodeDecodeError:
                entry["readable"] = False
                unreadable_or_scanned.append({"path": rel, "reason": "non_utf8_text"})
        elif ext == ".pdf":
            pdf_info = _probe_pdf(path)
            entry["pdf"] = pdf_info
            if pdf_info["parser"] == "none":
                unreadable_or_scanned.append({"path": rel, "reason": "no_pdf_parser_installed"})
            elif pdf_info["pages"] and pdf_info["text_chars"] < 30:
                unreadable_or_scanned.append({"path": rel, "reason": "scanned_or_empty_pdf_text"})
        else:
            entry["readable"] = False

        files_info.append(entry)

    exact_byte_duplicates = [
        {"sha256": h[:16], "paths": paths}
        for h, paths in by_hash.items()
        if len(paths) > 1
    ]
    same_stem_different_content = [
        {"stem": stem, "paths": paths}
        for stem, paths in by_stem.items()
        if len(paths) > 1 and len({f["sha256_full"] for f in files_info if f["path"] in paths}) > 1
    ]

    return {
        "input_dir": str(input_dir),
        "total_files": len(files_info),
        "acl_or_manifest_candidates": acl_candidates,
        "exact_byte_duplicates": exact_byte_duplicates,
        "same_stem_different_content": same_stem_different_content,
        "filename_version_cues": version_cues,
        "unreadable_or_scanned": unreadable_or_scanned,
        "files": files_info,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_dir", type=Path, help="Input directory (e.g. /input)")
    parser.add_argument("--out", type=Path, default=None, help="Optional JSON output path")
    args = parser.parse_args(argv)
    if not args.input_dir.exists():
        print(json.dumps({"error": f"input_dir not found: {args.input_dir}"}), file=sys.stderr)
        return 2
    report = inspect_directory(args.input_dir)
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
