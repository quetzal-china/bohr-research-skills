#!/usr/bin/env python3
"""Direct-input literature extraction table & normalization-hazard inspector (stdlib-only)."""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

MISSING_TOKENS = {"", "na", "n/a", "nan", "null", "none", ".", "-", "--", "#n/a", "nr", "not reported"}
LOD_RE = re.compile(r"^\s*(?:<=|>=|<|>|≤|≥)\s*[-+]?\d|^\s*(?:bdl|lod|nd|blq|<lod|<loq)\b", re.IGNORECASE)
UNCERT_RE = re.compile(r"±|\+/-|\+\s*\d[^/\s]*\s*/\s*-\s*\d|\[\s*[-+]?\d")
EU_DECIMAL_RE = re.compile(r"^\s*[-+]?\d+,\d{1,2}\s*$")
THOUSANDS_RE = re.compile(r"^\s*[-+]?\d{1,3}(?:,\d{3})+(?:\.\d+)?\s*$")


def _extract_rows(obj: Any) -> list[dict[str, Any]]:
    if isinstance(obj, list) and obj and isinstance(obj[0], dict):
        return [x for x in obj if isinstance(x, dict)]
    if isinstance(obj, dict):
        for k in ("rows", "records", "entries", "items", "measurements", "extractions", "data"):
            v = obj.get(k)
            if isinstance(v, list) and v and isinstance(v[0], dict):
                return [x for x in v if isinstance(x, dict)]
    return []


def _analyze_table(rows: list[dict[str, Any]], headers: list[str], rel: str) -> dict[str, Any]:
    unit_cols = [h for h in headers if any(tok in h.lower() for tok in ("unit", "uom", "scale"))]
    distinct_units: dict[str, list[str]] = {}
    case_unit_collisions: list[dict[str, Any]] = []

    for uc in unit_cols:
        uvals = sorted({str(r.get(uc, "")).strip() for r in rows if str(r.get(uc, "")).strip()})
        distinct_units[uc] = uvals[:40]
        by_low: dict[str, list[str]] = defaultdict(list)
        for u in uvals:
            by_low[u.lower()].append(u)
        for low_u, variants in by_low.items():
            if len(variants) > 1:
                case_unit_collisions.append({"column": uc, "lower": low_u, "variants": variants})

    lod_samples: list[dict[str, Any]] = []
    uncert_samples: list[dict[str, Any]] = []
    eu_decimal_samples: list[dict[str, Any]] = []
    thousands_samples: list[dict[str, Any]] = []
    missing_counts: dict[str, int] = defaultdict(int)
    zero_counts: dict[str, int] = defaultdict(int)

    for r_idx, row in enumerate(rows):
        for h in headers:
            raw = row.get(h)
            s = "" if raw is None else str(raw).strip()
            if s.lower() in MISSING_TOKENS:
                missing_counts[h] += 1
                continue
            if s in {"0", "0.0", "0.00"}:
                zero_counts[h] += 1
            if LOD_RE.search(s) and len(lod_samples) < 15:
                lod_samples.append({"row": r_idx + 1, "col": h, "raw": s})
            if UNCERT_RE.search(s) and len(uncert_samples) < 15:
                uncert_samples.append({"row": r_idx + 1, "col": h, "raw": s})
            if EU_DECIMAL_RE.match(s) and len(eu_decimal_samples) < 15:
                eu_decimal_samples.append({"row": r_idx + 1, "col": h, "raw": s})
            if THOUSANDS_RE.match(s) and len(thousands_samples) < 15:
                thousands_samples.append({"row": r_idx + 1, "col": h, "raw": s})

    return {
        "path": rel,
        "row_count": len(rows),
        "headers": headers[:40],
        "distinct_units": distinct_units,
        "case_sensitive_unit_traps": case_unit_collisions,
        "lod_or_censored_samples": lod_samples,
        "uncertainty_or_interval_samples": uncert_samples,
        "comma_decimal_samples": eu_decimal_samples,
        "thousands_separator_samples": thousands_samples,
        "missing_counts_by_col": {k: v for k, v in missing_counts.items() if v > 0},
        "explicit_zero_counts_by_col": {k: v for k, v in zero_counts.items() if v > 0},
    }


def inspect_directory(input_dir: Path) -> dict[str, Any]:
    tables: list[dict[str, Any]] = []
    other_files: list[dict[str, Any]] = []

    for path in sorted(input_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(input_dir).as_posix()
        ext = path.suffix.lower()
        if ext in {".csv", ".tsv"}:
            try:
                raw = path.read_text(encoding="utf-8-sig")
                delim = "\t" if ext == ".tsv" else ","
                reader = csv.DictReader(raw.splitlines(), delimiter=delim)
                headers = list(reader.fieldnames or [])
                rows = list(reader)
                tables.append(_analyze_table(rows, headers, rel))
                continue
            except Exception as exc:
                other_files.append({"path": rel, "error": str(exc)})
                continue
        elif ext == ".jsonl":
            try:
                rows = [json.loads(ln) for ln in path.read_text(encoding="utf-8-sig").splitlines() if ln.strip()]
                rows = [r for r in rows if isinstance(r, dict)]
                if rows:
                    headers = list(dict.fromkeys(k for r in rows[:20] for k in r.keys()))
                    tables.append(_analyze_table(rows, headers, rel))
                    continue
            except Exception as exc:
                other_files.append({"path": rel, "error": str(exc)})
                continue
        elif ext == ".json":
            try:
                obj = json.loads(path.read_text(encoding="utf-8-sig"))
                rows = _extract_rows(obj)
                if rows:
                    headers = list(dict.fromkeys(k for r in rows[:20] for k in r.keys()))
                    tables.append(_analyze_table(rows, headers, rel))
                    continue
                other_files.append({"path": rel, "json_keys": list(obj.keys())[:20] if isinstance(obj, dict) else type(obj).__name__})
                continue
            except Exception as exc:
                other_files.append({"path": rel, "error": str(exc)})
                continue
        other_files.append({"path": rel, "size_bytes": path.stat().st_size})

    return {
        "input_dir": str(input_dir),
        "table_count": len(tables),
        "total_raw_rows": sum(t["row_count"] for t in tables),
        "tables": tables,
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
