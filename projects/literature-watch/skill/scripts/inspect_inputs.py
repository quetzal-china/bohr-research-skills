#!/usr/bin/env python3
"""Direct-input literature watch snapshot, feed & source-failure inspector (stdlib-only)."""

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
CORRECTION_RE = re.compile(r"\b(retract\w*|corrigend\w*|errat\w*|correction|expression\s+of\s+concern|withdrawn)\b", re.IGNORECASE)
ERROR_STATUS_RE = re.compile(r"(?:^|[^A-Za-z0-9])(timeout|timed?\s*out|error|failed|truncat\w*|rate[_\s-]*limit|429|503|504|unauthorized|forbidden|partial)(?:$|[^A-Za-z0-9])", re.IGNORECASE)
VERSION_RE = re.compile(r"\b(v\d+|rev\d*|preprint|revised|updated)\b", re.IGNORECASE)


def _sha256_short(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def _extract_items(obj: Any) -> list[dict[str, Any]]:
    if isinstance(obj, list):
        return [x for x in obj if isinstance(x, dict)]
    if isinstance(obj, dict):
        for k in ("records", "items", "events", "observations", "papers", "entries", "results", "hits", "snapshot", "batch", "articles"):
            v = obj.get(k)
            if isinstance(v, list) and v and isinstance(v[0], dict):
                return [x for x in v if isinstance(x, dict)]
    return []


def _date_precision(val: str) -> str:
    s = val.strip()
    if re.fullmatch(r"\d{4}", s):
        return "year_only"
    if re.fullmatch(r"\d{4}-\d{2}", s):
        return "year_month"
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return "date"
    if re.match(r"\d{4}-\d{2}-\d{2}[T\s]\d{2}:\d{2}", s):
        return "datetime"
    return "other"


def inspect_directory(input_dir: Path) -> dict[str, Any]:
    files_summary: list[dict[str, Any]] = []
    doi_sources: dict[str, list[str]] = defaultdict(list)
    correction_hits: list[dict[str, Any]] = []
    source_failures: list[dict[str, Any]] = []
    date_precisions: dict[str, int] = defaultdict(int)
    version_hits: list[dict[str, Any]] = []

    for path in sorted(input_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(input_dir).as_posix()
        ext = path.suffix.lower()
        entry: dict[str, Any] = {"path": rel, "ext": ext, "size_bytes": path.stat().st_size, "sha256": _sha256_short(path)}

        records: list[dict[str, Any]] = []
        raw_text = ""
        if ext == ".json":
            try:
                raw_text = path.read_text(encoding="utf-8-sig")
                obj = json.loads(raw_text)
                if isinstance(obj, dict):
                    entry["top_keys"] = list(obj.keys())[:20]
                    # Check explicit source status / error blocks
                    for sk in ("status", "error", "errors", "failures", "source_status", "sources"):
                        val = obj.get(sk)
                        if val is not None and ERROR_STATUS_RE.search(json.dumps(val, ensure_ascii=False)):
                            source_failures.append({"path": rel, "field": sk, "detail": str(val)[:180]})
                records = _extract_items(obj)
            except Exception as exc:
                entry["parse_error"] = str(exc)
        elif ext == ".jsonl":
            try:
                raw_text = path.read_text(encoding="utf-8-sig")
                records = [json.loads(ln) for ln in raw_text.splitlines() if ln.strip()]
                records = [r for r in records if isinstance(r, dict)]
            except Exception as exc:
                entry["parse_error"] = str(exc)
        elif ext in {".csv", ".tsv"}:
            try:
                raw_text = path.read_text(encoding="utf-8-sig")
                delim = "\t" if ext == ".tsv" else ","
                records = list(csv.DictReader(raw_text.splitlines(), delimiter=delim))
            except Exception as exc:
                entry["parse_error"] = str(exc)
        elif ext in {".txt", ".md"}:
            try:
                raw_text = path.read_text(encoding="utf-8-sig")
                if ERROR_STATUS_RE.search(raw_text):
                    source_failures.append({"path": rel, "field": "text", "detail": "contains timeout/error/truncation cue"})
            except Exception:
                pass

        if records:
            entry["record_count"] = len(records)
            entry["sample_fields"] = list(records[0].keys())[:20]
            for idx, rec in enumerate(records):
                rid = str(rec.get("id") or rec.get("record_id") or rec.get("doi") or f"row_{idx + 1}")
                blob = json.dumps(rec, ensure_ascii=False)
                for doi in set(DOI_RE.findall(blob)):
                    doi_sources[doi.lower()].append(f"{rel}:{rid}")
                if CORRECTION_RE.search(blob):
                    correction_hits.append({"path": rel, "id": rid, "title": str(rec.get("title", ""))[:100]})
                if VERSION_RE.search(f"{rec.get('version', '')} {rec.get('title', '')} {rec.get('status', '')}"):
                    version_hits.append({"path": rel, "id": rid, "version": rec.get("version")})
                if ERROR_STATUS_RE.search(str(rec.get("status", "")) + " " + str(rec.get("error", ""))):
                    source_failures.append({"path": rel, "id": rid, "detail": str(rec.get("status") or rec.get("error"))[:120]})
                for dk in ("date", "published", "pub_date", "updated", "observed_at", "ingested_at", "created_at", "year"):
                    dv = rec.get(dk)
                    if dv not in (None, ""):
                        date_precisions[_date_precision(str(dv))] += 1

        files_summary.append(entry)

    cross_file_dois = {d: locs for d, locs in doi_sources.items() if len(locs) > 1}
    return {
        "input_dir": str(input_dir),
        "total_files": len(files_summary),
        "source_failures_or_truncations": source_failures[:30],
        "correction_or_retraction_cues": correction_hits[:30],
        "version_cues_count": len(version_hits),
        "repeated_or_cross_snapshot_dois": dict(list(cross_file_dois.items())[:40]),
        "date_precision_distribution": dict(date_precisions),
        "files": files_summary,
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
