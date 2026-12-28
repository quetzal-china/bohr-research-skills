#!/usr/bin/env python3
"""Automated data profiler and before/after lossless cleaning diff verifier (stdlib-only)."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re
import statistics
import sys
from typing import Any

MISSING_TOKENS = {"", "na", "n/a", "nan", "null", "none", "nd", "n.d.", "missing", "not_measured", "not_detected", "-", "--", "."}
SENTINEL_NUMBERS = {"-999", "-9999", "-99", "999", "9999", "99999", "-999.0", "-9999.0", "9999.0"}
EXCEL_SERIAL_MIN = 20000  # ~1954-10-02 in Excel 1900 epoch
EXCEL_SERIAL_MAX = 65000  # ~2077-12-16 in Excel 1900 epoch
DATE_COL_HINTS = ("date", "time", "timestamp", "day", "dt", "created", "collected", "sampled", "日期", "时间")
CENSORED_RE = re.compile(r"^\s*(<=?|>=?)\s*([+-]?\d+(?:[.,]\d+)?)\s*([A-Za-z%/µμ]+)?\s*$")
NUM_UNIT_RE = re.compile(r"^\s*([+-]?\d+(?:[.,]\d+)?)\s*([A-Za-z%µμ][A-Za-z0-9/%µμ.\-]*)\s*$")
EU_DECIMAL_RE = re.compile(r"^\s*[+-]?\d{1,3}(?:\.\d{3})+,\d+\s*$|^\s*[+-]?\d+,\d{1,2}\s*$")
US_THOUSANDS_RE = re.compile(r"^\s*[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?\s*$")
DATE_FORMATS = {
    "iso_ymd": re.compile(r"^\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:?\d{2})?)?$"),
    "slash_dmy_or_mdy": re.compile(r"^\d{1,2}/\d{1,2}/\d{2,4}$"),
    "slash_ymd": re.compile(r"^\d{4}/\d{1,2}/\d{1,2}$"),
    "dot_dmy": re.compile(r"^\d{1,2}\.\d{1,2}\.\d{2,4}$"),
}


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _read_table(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    delim = "\t" if path.suffix.lower() == ".tsv" else ","
    reader = csv.DictReader(text.splitlines(), delimiter=delim)
    headers = list(reader.fieldnames or [])
    rows = [dict(r) for r in reader]
    return headers, rows


def _excel_serial_to_iso(serial: float) -> str | None:
    """Convert an Excel 1900-epoch serial date (with 1900 leap-year bug offset) to ISO YYYY-MM-DD."""
    from datetime import date, timedelta
    try:
        days = int(serial)
        if not (EXCEL_SERIAL_MIN <= days <= EXCEL_SERIAL_MAX):
            return None
        return (date(1899, 12, 30) + timedelta(days=days)).isoformat()
    except (ValueError, OverflowError):
        return None


def _parse_float(val: str) -> float | None:
    s = val.strip()
    if not s:
        return None
    if US_THOUSANDS_RE.match(s):
        s = s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def profile_table(path: Path, key_cols: list[str] | None = None) -> dict[str, Any]:
    headers, rows = _read_table(path)
    col_profiles: dict[str, dict[str, Any]] = {}

    for col in headers:
        blanks = 0
        missing_tok = 0
        censored = 0
        zeros = 0
        nums: list[float] = []
        date_styles: Counter[str] = Counter()
        unit_suffixes: Counter[str] = Counter()
        eu_dec = 0
        us_thou = 0
        sentinel_hits: Counter[str] = Counter()
        excel_serials: list[str] = []
        col_is_date_hint = any(h in col.lower() for h in DATE_COL_HINTS)

        for r in rows:
            raw = str(r.get(col) or "").strip()
            if raw == "":
                blanks += 1
                continue
            if raw.casefold() in MISSING_TOKENS:
                missing_tok += 1
                continue
            if raw in SENTINEL_NUMBERS:
                sentinel_hits[raw] += 1
            if CENSORED_RE.match(raw):
                censored += 1
                continue
            for dname, rx in DATE_FORMATS.items():
                if rx.match(raw):
                    date_styles[dname] += 1
                    break
            if EU_DECIMAL_RE.match(raw):
                eu_dec += 1
            if US_THOUSANDS_RE.match(raw):
                us_thou += 1
            um = NUM_UNIT_RE.match(raw)
            if um:
                unit_suffixes[um.group(2)] += 1
                continue
            fval = _parse_float(raw)
            if fval is not None:
                nums.append(fval)
                if fval == 0.0:
                    zeros += 1
                if re.fullmatch(r"\d{5}(?:\.0+)?", raw) and EXCEL_SERIAL_MIN <= fval <= EXCEL_SERIAL_MAX:
                    if col_is_date_hint:
                        excel_serials.append(raw)

        prof: dict[str, Any] = {
            "non_empty": len(rows) - blanks,
            "blanks": blanks,
            "missing_tokens": missing_tok,
            "censored_lod_uloq": censored,
            "numeric_count": len(nums),
            "true_zero_count": zeros,
        }
        if nums:
            s_nums = sorted(nums)
            prof["numeric_summary"] = {
                "min": s_nums[0],
                "median": statistics.median(s_nums),
                "mean": round(statistics.fmean(s_nums), 6),
                "max": s_nums[-1],
            }
        if date_styles:
            prof["date_formats"] = dict(date_styles)
            if len(date_styles) > 1:
                prof["mixed_date_formats"] = True
        if unit_suffixes:
            prof["embedded_units"] = dict(unit_suffixes)
            if len(unit_suffixes) > 1:
                prof["mixed_embedded_units"] = True
        if eu_dec and (nums or us_thou):
            prof["mixed_decimal_conventions"] = {"eu_comma_decimal": eu_dec, "dot_or_us_numeric": len(nums)}
        if sentinel_hits:
            prof["sentinel_suspects"] = dict(sentinel_hits)
        if excel_serials:
            samples = [
                {"raw": s, "iso_1900_epoch": _excel_serial_to_iso(float(s))}
                for s in excel_serials[:3]
            ]
            prof["excel_serial_dates"] = {"count": len(excel_serials), "samples": samples}
            date_styles["excel_serial"] += len(excel_serials)
            prof["date_formats"] = dict(date_styles)
            if len(date_styles) > 1:
                prof["mixed_date_formats"] = True
        col_profiles[col] = prof

    pk_report: dict[str, Any] = {}
    if key_cols:
        missing_key_cols = [c for c in key_cols if c not in headers]
        if missing_key_cols:
            pk_report["missing_key_columns"] = missing_key_cols
        else:
            key_rows: dict[tuple[str, ...], list[dict[str, str]]] = defaultdict(list)
            raw_exact_keys: set[tuple[str, ...]] = set()
            casefold_keys: set[tuple[str, ...]] = set()
            empty_keys = 0
            for r in rows:
                k_raw = tuple(str(r.get(c) or "") for c in key_cols)
                k = tuple(part.strip() for part in k_raw)
                raw_exact_keys.add(k_raw)
                casefold_keys.add(tuple(part.casefold() for part in k))
                if any(part == "" for part in k):
                    empty_keys += 1
                key_rows[k].append(r)
            whitespace_collisions = len(raw_exact_keys) - len(key_rows)
            case_collisions = len(key_rows) - len(casefold_keys)
            dup_keys = {k: rs for k, rs in key_rows.items() if len(rs) > 1}
            exact_dups = 0
            conflicting_dups = 0
            for rs in dup_keys.values():
                if len({json.dumps(r, sort_keys=True) for r in rs}) == 1:
                    exact_dups += 1
                else:
                    conflicting_dups += 1
            pk_report = {
                "key_columns": key_cols,
                "unique_keys": len(key_rows),
                "empty_key_rows": empty_keys,
                "duplicate_key_groups": len(dup_keys),
                "exact_duplicate_groups": exact_dups,
                "conflicting_duplicate_groups": conflicting_dups,
                "whitespace_key_collisions": max(0, whitespace_collisions),
                "case_key_collisions": max(0, case_collisions),
            }

    return {
        "file": str(path),
        "sha256": _sha256(path),
        "row_count": len(rows),
        "columns": headers,
        "column_profiles": col_profiles,
        "primary_key": pk_report,
    }


def diff_clean(
    raw_path: Path,
    clean_path: Path | None = None,
    key_cols: list[str] | None = None,
    ledger_path: Path | None = None,
) -> dict[str, Any]:
    raw_prof = profile_table(raw_path, key_cols)
    out: dict[str, Any] = {"raw": raw_prof, "alerts": []}
    for col, cp in raw_prof["column_profiles"].items():
        if cp.get("mixed_date_formats"):
            out["alerts"].append(f"raw.{col}: mixed date formats {cp['date_formats']}")
        if cp.get("mixed_embedded_units"):
            out["alerts"].append(f"raw.{col}: mixed embedded units {cp['embedded_units']}")
        if cp.get("mixed_decimal_conventions"):
            out["alerts"].append(f"raw.{col}: mixed decimal conventions {cp['mixed_decimal_conventions']}")
        if cp.get("sentinel_suspects"):
            out["alerts"].append(f"raw.{col}: potential numeric sentinel values {cp['sentinel_suspects']} (verify against data dictionary before treating as real measurements)")
        if cp.get("excel_serial_dates"):
            out["alerts"].append(f"raw.{col}: {cp['excel_serial_dates']['count']} Excel serial date suspect(s) detected (check 1900 vs 1904 epoch)")
    if raw_prof["primary_key"].get("conflicting_duplicate_groups"):
        out["alerts"].append(f"raw primary key has {raw_prof['primary_key']['conflicting_duplicate_groups']} conflicting duplicate group(s)")
    if raw_prof["primary_key"].get("whitespace_key_collisions"):
        out["alerts"].append(f"raw primary key has {raw_prof['primary_key']['whitespace_key_collisions']} trimmed-whitespace collision(s)")
    if raw_prof["primary_key"].get("case_key_collisions"):
        out["alerts"].append(f"raw primary key has {raw_prof['primary_key']['case_key_collisions']} case-normalization collision(s)")

    if clean_path is None:
        return out

    clean_prof = profile_table(clean_path, key_cols)
    out["clean"] = clean_prof
    row_delta = clean_prof["row_count"] - raw_prof["row_count"]
    dropped_or_added = {"raw_rows": raw_prof["row_count"], "clean_rows": clean_prof["row_count"], "row_delta": row_delta}

    # Check ledger row conservation if supplied
    if ledger_path is not None and ledger_path.is_file():
        dispositions: Counter[str] = Counter()
        ledger_rows = 0
        for ln in ledger_path.read_text(encoding="utf-8-sig").splitlines():
            if not ln.strip():
                continue
            obj = json.loads(ln)
            ledger_rows += 1
            dispositions[str(obj.get("disposition") or obj.get("status") or "unknown")] += 1
        dropped_or_added["ledger_rows"] = ledger_rows
        dropped_or_added["dispositions"] = dict(dispositions)
        dropped_or_added["row_conservation_ok"] = (ledger_rows == raw_prof["row_count"])
        dropped_or_added["row_conservation_ledger"] = {
            "raw_rows": raw_prof["row_count"],
            "clean_rows": clean_prof["row_count"],
            "sum_dispositions": sum(dispositions.values()),
            "dispositions": dict(dispositions),
            "balanced": (sum(dispositions.values()) == raw_prof["row_count"]),
        }
        if ledger_rows != raw_prof["row_count"]:
            out["alerts"].append(f"row_conservation_mismatch: ledger_rows={ledger_rows} != raw_rows={raw_prof['row_count']}")
        kept_cnt = dispositions.get("kept")
        if kept_cnt is not None and kept_cnt != clean_prof["row_count"]:
            out["alerts"].append(f"kept_count_mismatch: ledger kept={kept_cnt} != clean_rows={clean_prof['row_count']}")

    # Distribution & true-zero shift across shared numeric columns
    shifts: dict[str, Any] = {}
    for col in set(raw_prof["columns"]) & set(clean_prof["columns"]):
        r_cp = raw_prof["column_profiles"][col]
        c_cp = clean_prof["column_profiles"][col]
        entry: dict[str, Any] = {}
        if r_cp["true_zero_count"] != c_cp["true_zero_count"]:
            entry["true_zero_shift"] = {"raw": r_cp["true_zero_count"], "clean": c_cp["true_zero_count"]}
            if c_cp["true_zero_count"] > r_cp["true_zero_count"]:
                out["alerts"].append(f"{col}: true zero count increased ({r_cp['true_zero_count']} -> {c_cp['true_zero_count']}); check missing-to-zero coercion")
        if "numeric_summary" in r_cp and "numeric_summary" in c_cp:
            rs, cs = r_cp["numeric_summary"], c_cp["numeric_summary"]
            if rs["mean"] != cs["mean"] or rs["median"] != cs["median"]:
                entry["numeric_shift"] = {"raw": rs, "clean": cs}
        if entry:
            shifts[col] = entry

    out["reconciliation"] = dropped_or_added
    out["distribution_shifts"] = shifts
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", required=True, type=Path, help="Raw input CSV/TSV")
    parser.add_argument("--clean", type=Path, default=None, help="Cleaned output CSV/TSV")
    parser.add_argument("--key", type=str, default=None, help="Comma-separated primary key columns")
    parser.add_argument("--ledger", type=Path, default=None, help="Optional JSONL disposition ledger")
    parser.add_argument("--out", type=Path, default=None, help="Optional JSON report path")
    args = parser.parse_args(argv)
    keys = [k.strip() for k in args.key.split(",") if k.strip()] if args.key else None
    report = diff_clean(args.raw, args.clean, keys, args.ledger)
    text = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
