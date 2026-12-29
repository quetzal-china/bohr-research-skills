#!/usr/bin/env python3
"""Direct-input CSV/TSV/SQLite/JSON statistical dataset inspector (stdlib-only, read-only DB)."""

from __future__ import annotations

import argparse
import csv
import json
import math
import sqlite3
import statistics
import sys
from collections import Counter
from pathlib import Path
from typing import Any

MISSING_TOKENS = {"", "na", "n/a", "nan", "null", "none", ".", "-", "--", "#n/a", "missing"}


def _is_missing(val: Any) -> bool:
    if val is None:
        return True
    return str(val).strip().lower() in MISSING_TOKENS


def _profile_rows(rows: list[dict[str, Any]], headers: list[str]) -> dict[str, Any]:
    n_rows = len(rows)
    row_tuples = [tuple(str(r.get(h, "")) for h in headers) for r in rows]
    exact_dup_rows = n_rows - len(set(row_tuples))
    cols: dict[str, Any] = {}
    repeated_id_candidates: list[dict[str, Any]] = []

    for h in headers[:40]:
        vals = [r.get(h) for r in rows]
        missing_n = sum(1 for v in vals if _is_missing(v))
        non_missing = [str(v).strip() for v in vals if not _is_missing(v)]
        nums: list[float] = []
        parse_fail = 0
        zeros = 0
        for s in non_missing:
            try:
                f = float(s)
                if math.isfinite(f):
                    nums.append(f)
                    if f == 0.0:
                        zeros += 1
                else:
                    parse_fail += 1
            except ValueError:
                parse_fail += 1

        col_info: dict[str, Any] = {
            "non_missing": len(non_missing),
            "missing": missing_n,
            "unique": len(set(non_missing)),
        }
        if nums and parse_fail == 0:
            col_info["inferred_type"] = "numeric"
            col_info["zeros"] = zeros
            col_info["min"] = min(nums)
            col_info["median"] = round(statistics.median(nums), 6)
            col_info["max"] = max(nums)
        else:
            col_info["inferred_type"] = "mixed" if nums else "categorical"
            top_vals = Counter(non_missing).most_common(6)
            col_info["top_values"] = {k: c for k, c in top_vals}
            if nums:
                col_info["numeric_count"] = len(nums)
                col_info["non_numeric_count"] = parse_fail

        hl = h.lower()
        if any(tok in hl for tok in ("id", "subject", "patient", "mouse", "unit", "sample", "donor", "loom", "site")):
            if col_info["unique"] < len(non_missing):
                repeated_id_candidates.append({
                    "column": h,
                    "non_missing": len(non_missing),
                    "unique": col_info["unique"],
                    "note": "repeated_ids_detected_check_paired_or_technical_replicates",
                })
        cols[h] = col_info

    return {
        "row_count": n_rows,
        "column_count": len(headers),
        "exact_duplicate_rows": exact_dup_rows,
        "repeated_id_candidates": repeated_id_candidates,
        "columns": cols,
    }


def _inspect_sqlite(path: Path) -> dict[str, Any]:
    uri = f"file:{path.resolve().as_posix()}?mode=ro"
    tables: dict[str, Any] = {}
    conn = sqlite3.connect(uri, uri=True)
    try:
        cur = conn.cursor()
        tbl_names = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        for t in tbl_names:
            cols = [r[1] for r in cur.execute(f'PRAGMA table_info("{t}")')]
            cnt = cur.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
            tables[t] = {"row_count": cnt, "columns": cols}
    finally:
        conn.close()
    return {"path": path.name, "tables": tables}


def inspect_directory(input_dir: Path) -> dict[str, Any]:
    csv_tables: list[dict[str, Any]] = []
    sqlite_dbs: list[dict[str, Any]] = []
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
                prof = _profile_rows(rows, headers)
                prof["path"] = rel
                csv_tables.append(prof)
            except Exception as exc:
                other_files.append({"path": rel, "error": str(exc)})
        elif ext in {".db", ".sqlite", ".sqlite3"}:
            try:
                db_info = _inspect_sqlite(path)
                db_info["path"] = rel
                sqlite_dbs.append(db_info)
            except Exception as exc:
                other_files.append({"path": rel, "error": str(exc)})
        else:
            other_files.append({"path": rel, "size_bytes": path.stat().st_size})

    # Cross-check row counts if both CSV and SQLite exist
    reconciliation_notes: list[str] = []
    if csv_tables and sqlite_dbs:
        csv_counts = {t["path"]: t["row_count"] for t in csv_tables}
        db_counts = {
            f"{db['path']}::{tbl}": info["row_count"]
            for db in sqlite_dbs
            for tbl, info in db["tables"].items()
        }
        reconciliation_notes.append(f"both_csv_and_sqlite_present: csv={csv_counts}, sqlite={db_counts} (reconcile keys & values explicitly)")

    return {
        "input_dir": str(input_dir),
        "csv_tables": csv_tables,
        "sqlite_databases": sqlite_dbs,
        "reconciliation_notes": reconciliation_notes,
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
