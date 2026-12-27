#!/usr/bin/env python3
"""Direct-input inspector for bounded research-novelty cases (stdlib-only)."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

DOI_RE = re.compile(r"\b10\.\d{4,9}/[^\s\"'<>),;]+", re.IGNORECASE)


def _sha256_16(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def _norm_doi(doi: str) -> str:
    return doi.lower().rstrip(".,;:)]}>")


def inspect_dir(root: Path) -> dict[str, Any]:
    if not root.exists():
        raise FileNotFoundError(f"Input path does not exist: {root}")
    files_out: list[dict[str, Any]] = []
    warnings: list[str] = []
    all_dois: dict[str, list[str]] = {}
    hash_to_files: dict[str, list[str]] = {}
    case_summary: dict[str, Any] | None = None
    record_count = 0
    unique_works: set[str] = set()

    items = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
    base = root.parent if root.is_file() else root
    for p in items:
        if any(part in {"__pycache__", ".git"} for part in p.parts) or p.suffix.lower() in {".pyc", ".pyo"}:
            continue
        rel = p.relative_to(base).as_posix()
        ext = p.suffix.lower()
        h16 = _sha256_16(p)
        hash_to_files.setdefault(h16, []).append(rel)
        detail: dict[str, Any] = {
            "path": rel,
            "kind": "json" if ext == ".json" else ("text" if ext in {".md", ".txt", ".csv", ".tsv", ".yaml", ".yml", ".bib"} else "binary_or_other"),
            "bytes": p.stat().st_size,
            "sha256_16": h16,
        }
        if detail["kind"] in {"json", "text"}:
            raw = p.read_text(encoding="utf-8", errors="replace")
            detail["chars"] = len(raw)
            dois = sorted({_norm_doi(d) for d in DOI_RE.findall(raw)})[:30]
            detail["dois"] = dois
            for d in dois:
                all_dois.setdefault(d, []).append(rel)
            if ext == ".json":
                try:
                    obj = json.loads(raw)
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
                        # Probe records/sources lists for dedup insight (e.g. 9 sources / 10 records)
                        for key in ("records", "sources", "papers", "literature"):
                            arr = obj.get(key)
                            if isinstance(arr, list) and arr and isinstance(arr[0], dict):
                                record_count += len(arr)
                                detail[f"{key}_count"] = len(arr)
                                seen_ids: dict[str, int] = {}
                                for item in arr:
                                    cid = item.get("canonical_work") or item.get("doi") or item.get("work_id") or item.get("id")
                                    if cid:
                                        norm = _norm_doi(str(cid))
                                        unique_works.add(norm)
                                        seen_ids[norm] = seen_ids.get(norm, 0) + 1
                                dups = {k: v for k, v in seen_ids.items() if v > 1}
                                if dups:
                                    warnings.append(f"duplicate_records_in_{rel}: canonical work(s) appear multiple times: {dups}")
                except Exception as exc:
                    detail["json_error"] = str(exc)
        files_out.append(detail)

    exact_dups = {h: fs for h, fs in hash_to_files.items() if len(fs) > 1}
    if exact_dups:
        warnings.append(f"byte_identical_files: {list(exact_dups.values())[:5]} — deduplicate as single source representation")
    shared_dois = {d: fs for d, fs in all_dois.items() if len(fs) > 1}
    if shared_dois:
        warnings.append(f"shared_dois_across_files: {len(shared_dois)} DOI(s) appear in multiple files — check version/index merging")

    return {
        "input_root": str(root),
        "summary": {
            "total_files": len(files_out),
            "detected_record_count": record_count,
            "detected_unique_works": len(unique_works),
            "unique_dois": sorted(all_dois.keys()),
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
