#!/usr/bin/env python3
"""Direct-input inspector for multi-paper claim-graph cases (stdlib-only)."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

DOI_RE = re.compile(r"\b10\.\d{4,9}/[^\s\"'<>),;]+", re.IGNORECASE)


def _sha256_16(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def _extract_paragraphs(obj: Any) -> list[dict[str, Any]]:
    """Best-effort extraction of (source_id, paragraph_id, chars) from common manifest/material JSON shapes."""
    rows: list[dict[str, Any]] = []
    if not isinstance(obj, dict):
        return rows
    sources = obj.get("sources")
    if isinstance(sources, list):
        for s in sources:
            if not isinstance(s, dict):
                continue
            sid = s.get("source_id") or s.get("id") or "unknown"
            paras = s.get("paragraphs") or []
            if isinstance(paras, list):
                for p in paras:
                    if isinstance(p, dict):
                        pid = p.get("paragraph_id") or p.get("id")
                        txt = str(p.get("text") or p.get("content") or "")
                        rows.append({"source_id": str(sid), "paragraph_id": str(pid), "chars": len(txt)})
    elif isinstance(obj.get("paragraphs"), list):
        sid = str(obj.get("source_id") or obj.get("id") or "single")
        for p in obj["paragraphs"]:
            if isinstance(p, dict):
                pid = p.get("paragraph_id") or p.get("id")
                txt = str(p.get("text") or p.get("content") or "")
                rows.append({"source_id": sid, "paragraph_id": str(pid), "chars": len(txt)})
    return rows


def inspect_json(path: Path) -> dict[str, Any]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    info: dict[str, Any] = {
        "kind": "json",
        "bytes": path.stat().st_size,
        "sha256_16": _sha256_16(path),
        "dois": sorted({d.rstrip(".,;:") for d in DOI_RE.findall(raw)})[:20],
    }
    try:
        obj = json.loads(raw)
    except Exception as exc:
        info["json_error"] = str(exc)
        return info
    if isinstance(obj, dict):
        info["top_keys"] = sorted(obj.keys())[:30]
        if "case_id" in obj:
            info["case_id"] = obj["case_id"]
        if "output_contract" in obj:
            oc = obj["output_contract"]
            info["output_contract_keys"] = (
                sorted(oc.keys()) if isinstance(oc, dict) else list(oc) if isinstance(oc, list) else type(oc).__name__
            )
        if isinstance(obj.get("sources"), list):
            info["source_buckets"] = [
                {
                    "source_id": s.get("source_id") or s.get("id"),
                    "doi": s.get("doi"),
                    "title": (str(s.get("title", ""))[:80] if s.get("title") else None),
                    "author_count": len(s["authors"]) if isinstance(s.get("authors"), list) else None,
                    "paragraph_count": len(s["paragraphs"]) if isinstance(s.get("paragraphs"), list) else None,
                    "license": s.get("license"),
                }
                for s in obj["sources"]
                if isinstance(s, dict)
            ]
        # Flag root metadata risk on multi-source index files
        if any(k in obj for k in ("doi", "title", "authors")) and path.name in {"material.json", "corpus-manifest.json"}:
            info["root_metadata_warning"] = "Root doi/title/authors may belong to primary paper ONLY — verify per source bucket"
        paras = _extract_paragraphs(obj)
        if paras:
            info["paragraph_count"] = len(paras)
            info["sample_paragraph_ids"] = [p["paragraph_id"] for p in paras[:8]]
            info["_para_pairs"] = [(p["source_id"], p["paragraph_id"]) for p in paras]
    return info


def inspect_xml(path: Path) -> dict[str, Any]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    info: dict[str, Any] = {
        "kind": "xml",
        "bytes": path.stat().st_size,
        "sha256_16": _sha256_16(path),
        "dois": sorted({d.rstrip(".,;:") for d in DOI_RE.findall(raw)})[:20],
    }
    try:
        # Block DTD/entity expansion safely
        if "<!ENTITY" in raw:
            info["xml_note"] = "Contains XML ENTITY declarations; inspect raw safely without expansion"
            return info
        root = ET.fromstring(raw)
        tags: dict[str, int] = {}
        for el in root.iter():
            local = el.tag.split("}")[-1]
            tags[local] = tags.get(local, 0) + 1
        info["root_tag"] = root.tag.split("}")[-1]
        info["formula_tags"] = {k: tags[k] for k in ("inline-formula", "disp-formula", "math", "sub", "sup") if k in tags}
        info["paragraph_tags"] = tags.get("p", 0)
        info["table_wrap_tags"] = tags.get("table-wrap", 0)
    except Exception as exc:
        info["xml_error"] = str(exc)
    return info


def inspect_dir(root: Path) -> dict[str, Any]:
    if not root.exists():
        raise FileNotFoundError(f"Input path does not exist: {root}")
    files_out: list[dict[str, Any]] = []
    warnings: list[str] = []
    case_summary: dict[str, Any] | None = None
    pid_to_sources: dict[str, set[str]] = {}
    all_sources: set[str] = set()
    all_dois: set[str] = set()

    items = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
    base = root.parent if root.is_file() else root
    for p in items:
        if any(part in {"__pycache__", ".git"} for part in p.parts) or p.suffix.lower() in {".pyc", ".pyo"}:
            continue
        rel = p.relative_to(base).as_posix()
        ext = p.suffix.lower()
        if ext == ".json":
            detail = inspect_json(p)
            for sid, pid in detail.pop("_para_pairs", []):
                all_sources.add(sid)
                pid_to_sources.setdefault(pid, set()).add(sid)
            if p.name == "case.json" and "case_id" in detail:
                case_summary = {
                    "path": rel,
                    "case_id": detail.get("case_id"),
                    "output_contract_keys": detail.get("output_contract_keys"),
                }
            if detail.get("root_metadata_warning"):
                warnings.append(f"{rel}: {detail['root_metadata_warning']}")
        elif ext == ".xml":
            detail = inspect_xml(p)
            if detail.get("formula_tags"):
                warnings.append(f"{rel}: XML contains inline/display formulas or sub/sup ({detail['formula_tags']}) — check vs linearized text")
        else:
            raw = p.read_bytes()
            detail = {
                "kind": "text" if ext in {".md", ".txt", ".yaml", ".yml", ".csv", ".tsv"} else "binary_or_other",
                "bytes": len(raw),
                "sha256_16": _sha256_16(p),
            }
            if detail["kind"] == "text":
                txt = raw.decode("utf-8", errors="replace")
                detail["dois"] = sorted({d.rstrip(".,;:") for d in DOI_RE.findall(txt)})[:20]
        detail["path"] = rel
        all_dois.update(detail.get("dois", []))
        files_out.append(detail)

    shared_pids = sorted(pid for pid, sids in pid_to_sources.items() if len(sids) > 1)
    if shared_pids:
        warnings.append(
            f"overlapping_paragraph_ids: {len(shared_pids)} paragraph_id(s) appear in multiple sources ({shared_pids[:6]}); always key by (source_id, paragraph_id)"
        )

    return {
        "input_root": str(root),
        "summary": {
            "total_files": len(files_out),
            "source_ids": sorted(all_sources),
            "unique_dois": sorted(all_dois),
            "shared_paragraph_id_count": len(shared_pids),
            "xml_files": [f["path"] for f in files_out if f["kind"] == "xml"],
        },
        "case": case_summary,
        "warnings": warnings,
        "files": files_out,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_dir", type=Path, help="Input directory (e.g. /input) or single file")
    parser.add_argument("--out", type=Path, help="Optional JSON output path")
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
