#!/usr/bin/env python3
"""Direct-input inspector for reading-annotations libraries (stdlib-first, optional PyMuPDF)."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

DOI_RE = re.compile(r"\b10\.\d{4,9}/[^\s\"'<>),;]+", re.IGNORECASE)
CONCEPT_RE = re.compile(r"(?:#([A-Za-z0-9_-]{3,32})|\[\[([^\]]{2,48})\]\]|\b(?:concept|topic|tag|keyword)s?\s*:\s*([^\n;]{3,80}))", re.IGNORECASE)


def _sha256_16(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def _norm_note(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", text.lower())).strip()


def _extract_note_blocks(path: Path, txt: str) -> list[dict[str, str]]:
    blocks: list[dict[str, str]] = []
    if path.suffix.lower() == ".json":
        try:
            obj = json.loads(txt)
            items = obj if isinstance(obj, list) else (
                obj.get("notes") or obj.get("annotations") or obj.get("highlights") or obj.get("entries") or []
                if isinstance(obj, dict) else []
            )
            for idx, it in enumerate(items[:200]):
                if isinstance(it, dict):
                    body = str(it.get("quote") or it.get("text") or it.get("note") or it.get("content") or "").strip()
                    if len(body) >= 20:
                        blocks.append({"loc": f"{path.name}[{idx}]", "norm": _norm_note(body), "preview": body[:90]})
        except Exception:
            pass
    else:
        for idx, para in enumerate(re.split(r"\n\s*\n", txt)):
            body = para.strip()
            if len(body) >= 25:
                blocks.append({"loc": f"{path.name}#p{idx + 1}", "norm": _norm_note(body), "preview": body[:90]})
    return blocks


def _probe_pdf_annotations(path: Path) -> dict[str, Any]:
    info: dict[str, Any] = {"pymupdf": False}
    try:
        import fitz  # type: ignore
        with fitz.open(str(path)) as doc:
            info["pymupdf"] = True
            info["pages"] = len(doc)
            annots = 0
            text_chars = 0
            for pg in doc:
                text_chars += len((pg.get_text("text") or "").strip())
                annots += sum(1 for _ in (pg.annots() or []))
            info["pdf_annot_count"] = annots
            info["text_chars"] = text_chars
    except Exception:
        pass
    return info


def inspect_dir(root: Path) -> dict[str, Any]:
    if not root.exists():
        raise FileNotFoundError(f"Input path does not exist: {root}")
    files_out: list[dict[str, Any]] = []
    warnings: list[str] = []
    hash_map: dict[str, list[str]] = {}
    concept_to_files: dict[str, set[str]] = defaultdict(set)
    doi_to_files: dict[str, set[str]] = defaultdict(set)
    note_clusters: dict[str, list[str]] = defaultdict(list)
    case_summary: dict[str, Any] | None = None

    items = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
    base = root.parent if root.is_file() else root
    for p in items:
        if any(part in {"__pycache__", ".git"} for part in p.parts) or p.suffix.lower() in {".pyc", ".pyo"}:
            continue
        rel = p.relative_to(base).as_posix()
        ext = p.suffix.lower()
        h16 = _sha256_16(p)
        hash_map.setdefault(h16, []).append(rel)
        detail: dict[str, Any] = {
            "path": rel,
            "kind": "json" if ext == ".json" else ("pdf" if ext == ".pdf" else ("text" if ext in {".md", ".txt", ".csv", ".tsv", ".yaml", ".yml", ".bib"} else "other")),
            "bytes": p.stat().st_size,
            "sha256_16": h16,
        }
        if detail["kind"] in {"json", "text"}:
            txt = p.read_text(encoding="utf-8", errors="replace")
            if p.name != "case.json":
                for d in set(DOI_RE.findall(txt)):
                    doi_to_files[d.rstrip(".,;:").lower()].add(rel)
                for m in CONCEPT_RE.finditer(txt):
                    raw_c = m.group(1) or m.group(2) or m.group(3) or ""
                    for tok in re.split(r"[,，;/]+", raw_c):
                        c = tok.strip().lower()
                        if 2 <= len(c) <= 40:
                            concept_to_files[c].add(rel)
                for nb in _extract_note_blocks(p, txt):
                    if len(nb["norm"]) >= 20:
                        note_clusters[nb["norm"][:120]].append(nb["loc"])
            if detail["kind"] == "json":
                try:
                    obj = json.loads(txt)
                    if isinstance(obj, dict):
                        detail["top_keys"] = sorted(obj.keys())[:30]
                        if p.name == "case.json" and "case_id" in obj:
                            oc = obj.get("output_contract")
                            case_summary = {
                                "path": rel,
                                "case_id": obj.get("case_id"),
                                "output_contract_keys": (
                                    sorted(oc.keys()) if isinstance(oc, dict) else list(oc) if isinstance(oc, list) else type(oc).__name__
                                ),
                            }
                except Exception as exc:
                    detail["json_error"] = str(exc)
            else:
                detail["lines"] = txt.count("\n") + (1 if txt else 0)
                detail["chars"] = len(txt)
        elif detail["kind"] == "pdf":
            detail["pdf_probe"] = _probe_pdf_annotations(p)
            warnings.append(f"{rel}: PDF present — inspect real pages/annotations/text layer before indexing")
        files_out.append(detail)

    dups = {h: fs for h, fs in hash_map.items() if len(fs) > 1}
    if dups:
        warnings.append(f"exact_duplicate_files: {list(dups.values())[:8]} — merge under canonical record while keeping aliases")
    dup_notes = [locs for locs in note_clusters.values() if len(locs) > 1]
    if dup_notes:
        warnings.append(f"duplicate_note_clusters: {len(dup_notes)} repeated note/highlight cluster(s) detected: {dup_notes[:5]}")
    shared_concepts = {c: sorted(fs) for c, fs in concept_to_files.items() if len(fs) > 1}
    shared_dois = {d: sorted(fs) for d, fs in doi_to_files.items() if len(fs) > 1}

    return {
        "input_root": str(root),
        "summary": {
            "total_files": len(files_out),
            "duplicate_hash_groups": len(dups),
            "duplicate_note_clusters": len(dup_notes),
            "shared_concept_links": len(shared_concepts),
            "shared_doi_links": len(shared_dois),
        },
        "shared_concepts_across_files": dict(list(shared_concepts.items())[:25]),
        "shared_dois_across_files": dict(list(shared_dois.items())[:20]),
        "duplicate_note_clusters": dup_notes[:15],
        "case": case_summary,
        "warnings": warnings,
        "files": files_out,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_dir", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    try:
        report = inspect_dir(args.input_dir)
    except Exception as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1
    rendered = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered + "\n", encoding="utf-8")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
