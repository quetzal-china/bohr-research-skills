"""Direct-input inspector for research frontier & trend analysis corpora (stdlib-only)."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re
import sys

DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s,;)}\]\"'<>]+)", re.I)
YEAR_RE = re.compile(r"\b((?:19|20)\d{2})\b")
DATE_KEYS = ("year", "pubyear", "publication_year", "online_year", "print_year", "preprint_year", "date", "issued")


def _extract_year(val) -> int | None:
    if type(val) is int and 1900 <= val <= 2035:
        return val
    if isinstance(val, str):
        m = YEAR_RE.search(val)
        if m:
            y = int(m.group(1))
            if 1900 <= y <= 2035:
                return y
    if isinstance(val, dict):
        dp = val.get("date-parts")
        if isinstance(dp, list) and dp and isinstance(dp[0], list) and dp[0] and isinstance(dp[0][0], int):
            return dp[0][0]
    return None


def _norm_doi(val) -> str | None:
    if not isinstance(val, str):
        return None
    s = re.sub(r"^(?:doi:\s*|https?://(?:dx\.)?doi\.org/)", "", val.strip(), flags=re.I)
    m = DOI_RE.fullmatch(s)
    return m.group(1).lower() if m else None


def inspect_trend_inputs(materials_dir: Path) -> dict:
    """Inspect corpus files for year distribution, missing years, date-convention splits, and duplicate DOIs."""
    if not materials_dir.is_dir():
        raise ValueError(f"Materials directory not found: {materials_dir}")
    materials_dir = materials_dir.resolve()
    files: list[dict] = []
    year_counts: Counter[int] = Counter()
    missing_year_records = 0
    total_records = 0
    multi_date_conflicts: list[dict] = []
    by_doi: dict[str, list[str]] = defaultdict(list)

    def _process_row(row: dict, rel: str, idx: int):
        nonlocal total_records, missing_year_records
        total_records += 1
        lc = {str(k).lower().strip(): v for k, v in row.items()}
        years_found: dict[str, int] = {}
        for k in DATE_KEYS:
            if k in lc and lc[k] not in (None, ""):
                y = _extract_year(lc[k])
                if y is not None:
                    years_found[k] = y
        if years_found:
            primary_y = next(iter(years_found.values()))
            year_counts[primary_y] += 1
            if len(set(years_found.values())) > 1:
                multi_date_conflicts.append({"file": rel, "row": idx, "years": years_found})
        else:
            missing_year_records += 1
        for dk in ("doi", "citation_doi"):
            d = _norm_doi(lc.get(dk))
            if d:
                by_doi[d].append(f"{rel}#{idx}")
                break

    for p in sorted(materials_dir.rglob("*")):
        if not p.is_file() or p.is_symlink():
            continue
        rel = p.relative_to(materials_dir).as_posix()
        ext = p.suffix.lower()
        raw = p.read_bytes()
        entry: dict = {"path": rel, "ext": ext, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}

        if ext in {".csv", ".tsv"}:
            text = raw.decode("utf-8-sig", errors="replace")
            rows = list(csv.DictReader(text.splitlines(), delimiter="\t" if ext == ".tsv" else ","))
            entry.update(kind=ext[1:], rows=len(rows), headers=list(rows[0].keys())[:12] if rows else [])
            for i, r in enumerate(rows, 1):
                _process_row(r, rel, i)
        elif ext in {".json", ".jsonl"}:
            text = raw.decode("utf-8-sig", errors="replace")
            try:
                data = [json.loads(ln) for ln in text.splitlines() if ln.strip()] if ext == ".jsonl" else json.loads(text)
                items = []
                if isinstance(data, list):
                    items = [x for x in data if isinstance(x, dict)]
                elif isinstance(data, dict):
                    for key in ("records", "items", "results", "papers", "documents", "sources"):
                        if isinstance(data.get(key), list):
                            items = [x for x in data[key] if isinstance(x, dict)]
                            break
                    if not items and isinstance(data.get("message"), dict) and isinstance(data["message"].get("items"), list):
                        items = [x for x in data["message"]["items"] if isinstance(x, dict)]
                    elif not items and isinstance(data.get("resultList"), dict) and isinstance(data["resultList"].get("result"), list):
                        items = [x for x in data["resultList"]["result"] if isinstance(x, dict)]
                entry.update(kind=ext[1:], rows=len(items))
                for i, r in enumerate(items, 1):
                    _process_row(r, rel, i)
            except json.JSONDecodeError as exc:
                entry.update(kind="invalid_json", error=str(exc))
        elif ext == ".bib":
            text = raw.decode("utf-8-sig", errors="replace")
            entries = re.findall(r"@\w+\s*\{\s*([^,\s]+)\s*,(.*?)\n\}", text, flags=re.S)
            entry.update(kind="bib", rows=len(entries))
            for i, (key, body) in enumerate(entries, 1):
                ym = re.search(r"year\s*=\s*[\{\"]?(\d{4})", body, re.I)
                dm = re.search(r"doi\s*=\s*[\{\"]([^\}\"]+)[\}\"]", body, re.I)
                _process_row({"id": key, "year": ym.group(1) if ym else "", "doi": dm.group(1) if dm else ""}, rel, i)
        elif ext in {".txt", ".md"}:
            text = raw.decode("utf-8-sig", errors="replace")
            dois = sorted({m.group(1).rstrip(".,;)").lower() for m in DOI_RE.finditer(text)})
            years = sorted({int(m.group(1)) for m in YEAR_RE.finditer(text) if 1900 <= int(m.group(1)) <= 2035})
            entry.update(kind="text", chars=len(text), dois_found=len(dois), years_mentioned=years[:10])
        else:
            entry["kind"] = "other"
        files.append(entry)

    sorted_years = sorted(year_counts.keys())
    year_gaps = []
    if len(sorted_years) >= 2:
        year_gaps = [y for y in range(sorted_years[0], sorted_years[-1] + 1) if y not in year_counts]
    latest_year_lag_alert = None
    if len(sorted_years) >= 3:
        prev_avg = (year_counts[sorted_years[-2]] + year_counts[sorted_years[-3]]) / 2.0
        last_cnt = year_counts[sorted_years[-1]]
        if prev_avg > 0 and last_cnt < 0.65 * prev_avg:
            latest_year_lag_alert = {
                "latest_year": sorted_years[-1],
                "latest_count": last_cnt,
                "prior_two_year_avg": round(prev_avg, 2),
                "note": "Final year dropped >35% vs prior 2-year average; treat as potential indexing-lag truncation before declaring a decline.",
            }
    dup_dois = [{"doi": d, "rows": rs} for d, rs in sorted(by_doi.items()) if len(rs) > 1]

    return {
        "materials_root": str(materials_dir),
        "summary": {
            "total_files": len(files),
            "structured_records": total_records,
            "distinct_years": len(sorted_years),
            "year_span": [sorted_years[0], sorted_years[-1]] if sorted_years else None,
            "missing_year_records": missing_year_records,
            "missing_intermediate_years": year_gaps,
            "multi_date_convention_conflicts": len(multi_date_conflicts),
            "duplicate_doi_clusters": len(dup_dois),
            "latest_year_indexing_lag_flag": latest_year_lag_alert is not None,
            "trend_evaluable_hint": len(sorted_years) >= 2,
        },
        "year_distribution": {str(y): year_counts[y] for y in sorted_years},
        "latest_year_lag_alert": latest_year_lag_alert,
        "multi_date_conflicts": multi_date_conflicts[:20],
        "duplicate_dois": dup_dois[:20],
        "files": files,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--materials", type=Path, required=True, help="Directory with trend corpus files")
    parser.add_argument("--out", type=Path, help="Optional JSON output path")
    args = parser.parse_args(argv)
    try:
        report = inspect_trend_inputs(args.materials)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"{exc}\n")
    text = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
        print(json.dumps(report["summary"], ensure_ascii=False))
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
