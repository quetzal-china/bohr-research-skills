#!/usr/bin/env python3
"""Direct-input screening pool & candidate anomaly inspector (stdlib-only)."""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

DOI_RE = re.compile(r"\b10\.\d{4,9}/[-._;()/:A-Za-z0-9]+\b")
VERSION_RE = re.compile(r"\b(preprint|arxiv|v\d+|erratum|corrigendum|retract\w*|extended\s+version|workshop)\b", re.IGNORECASE)
REVIEWER_NAME_RE = re.compile(r"(?:review|screen|adjudicat|disagree|label|annot|vote|judge|protocol)", re.IGNORECASE)


def _norm_title(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()


def _extract_records_from_obj(obj: Any) -> list[dict[str, Any]]:
    if isinstance(obj, list) and obj and all(isinstance(x, dict) for x in obj[:10]):
        return [x for x in obj if isinstance(x, dict)]
    if isinstance(obj, dict):
        for k in ("candidates", "records", "papers", "items", "articles", "entries", "rows", "pool", "documents"):
            val = obj.get(k)
            if isinstance(val, list) and val and isinstance(val[0], dict):
                return [x for x in val if isinstance(x, dict)]
    return []


def _get_field(rec: dict[str, Any], names: tuple[str, ...]) -> str:
    low_map = {str(k).lower(): v for k, v in rec.items()}
    for n in names:
        if n in low_map and low_map[n] not in (None, ""):
            return str(low_map[n]).strip()
    return ""


def _analyze_records(records: list[dict[str, Any]], source_rel: str) -> dict[str, Any]:
    id_counts: dict[str, int] = defaultdict(int)
    doi_map: dict[str, list[str]] = defaultdict(list)
    title_map: dict[str, list[str]] = defaultdict(list)
    missing_abstract = 0
    missing_year = 0
    missing_doi = 0
    version_hits: list[str] = []

    for idx, rec in enumerate(records):
        rid = _get_field(rec, ("id", "record_id", "candidate_id", "paper_id", "doc_id", "uid")) or f"row_{idx + 1}"
        title = _get_field(rec, ("title", "paper_title", "name"))
        abstract = _get_field(rec, ("abstract", "summary", "snippet", "text"))
        year = _get_field(rec, ("year", "pub_year", "date", "published"))
        doi = _get_field(rec, ("doi", "identifier")).lower()
        if not doi:
            m = DOI_RE.search(f"{title} {abstract}")
            if m:
                doi = m.group(0).lower()

        id_counts[rid] += 1
        if doi:
            doi_map[doi].append(rid)
        else:
            missing_doi += 1
        nt = _norm_title(title)
        if nt:
            title_map[nt].append(rid)
        if not abstract:
            missing_abstract += 1
        if not year:
            missing_year += 1
        if VERSION_RE.search(f"{title} {abstract} {rec.get('venue', '')} {rec.get('source', '')}"):
            version_hits.append(rid)

    return {
        "source": source_rel,
        "record_count": len(records),
        "sample_fields": list(records[0].keys())[:25] if records else [],
        "duplicate_ids": {k: v for k, v in id_counts.items() if v > 1},
        "duplicate_dois": {k: v for k, v in doi_map.items() if len(v) > 1},
        "duplicate_normalized_titles": {k[:80]: v for k, v in title_map.items() if len(v) > 1},
        "missing_abstract_count": missing_abstract,
        "missing_year_count": missing_year,
        "missing_doi_count": missing_doi,
        "version_or_retraction_cue_ids": version_hits[:30],
    }


def inspect_directory(input_dir: Path) -> dict[str, Any]:
    candidate_pools: list[dict[str, Any]] = []
    reviewer_or_protocol_files: list[str] = []
    other_files: list[dict[str, Any]] = []
    budget_k_hints: list[Any] = []

    for path in sorted(input_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(input_dir).as_posix()
        ext = path.suffix.lower()
        if REVIEWER_NAME_RE.search(rel):
            reviewer_or_protocol_files.append(rel)

        if ext in {".csv", ".tsv"}:
            try:
                raw = path.read_text(encoding="utf-8-sig")
                delim = "\t" if ext == ".tsv" else ","
                rows = list(csv.DictReader(raw.splitlines(), delimiter=delim))
                if rows:
                    candidate_pools.append(_analyze_records(rows, rel))
                    continue
            except Exception as exc:
                other_files.append({"path": rel, "error": str(exc)})
                continue
        elif ext == ".jsonl":
            try:
                recs = [json.loads(ln) for ln in path.read_text(encoding="utf-8-sig").splitlines() if ln.strip()]
                recs = [r for r in recs if isinstance(r, dict)]
                if recs:
                    candidate_pools.append(_analyze_records(recs, rel))
                    continue
            except Exception as exc:
                other_files.append({"path": rel, "error": str(exc)})
                continue
        elif ext == ".json":
            try:
                obj = json.loads(path.read_text(encoding="utf-8-sig"))
                if isinstance(obj, dict):
                    for bk in ("k", "top_k", "budget", "reading_budget", "limit"):
                        if bk in obj and obj[bk] is not None:
                            budget_k_hints.append({"source": rel, "key": bk, "value": obj[bk]})
                recs = _extract_records_from_obj(obj)
                if recs:
                    candidate_pools.append(_analyze_records(recs, rel))
                    continue
                other_files.append({"path": rel, "json_keys": list(obj.keys())[:20] if isinstance(obj, dict) else type(obj).__name__})
                continue
            except Exception as exc:
                other_files.append({"path": rel, "error": str(exc)})
                continue
        other_files.append({"path": rel, "size_bytes": path.stat().st_size})

    return {
        "input_dir": str(input_dir),
        "total_candidate_pools": len(candidate_pools),
        "total_raw_candidates": sum(p["record_count"] for p in candidate_pools),
        "budget_k_hints": budget_k_hints,
        "reviewer_or_protocol_files": reviewer_or_protocol_files,
        "candidate_pools": candidate_pools,
        "other_files": other_files,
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
