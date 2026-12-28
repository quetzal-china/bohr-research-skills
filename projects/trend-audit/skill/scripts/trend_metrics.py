#!/usr/bin/env python3
"""Deterministic longitudinal trend metrics: rolling growth, indexing-lag truncation, bursts & group concentration (stdlib-only)."""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


def _load_records(path: Path) -> list[dict[str, Any]]:
    if path.suffix.lower() in {".csv", ".tsv"}:
        delim = "\t" if path.suffix.lower() == ".tsv" else ","
        return list(csv.DictReader(path.read_text(encoding="utf-8-sig").splitlines(), delimiter=delim))
    obj = json.loads(path.read_text(encoding="utf-8-sig"))
    if isinstance(obj, list):
        return [x for x in obj if isinstance(x, dict)]
    if isinstance(obj, dict):
        for k in ("records", "papers", "items", "rows", "corpus"):
            if isinstance(obj.get(k), list):
                return [x for x in obj[k] if isinstance(x, dict)]
    return []


def _parse_year(val: Any) -> int | None:
    if val is None:
        return None
    m = re.search(r"\b(19\d{2}|20\d{2})\b", str(val))
    return int(m.group(1)) if m else None


def compute_trends(
    records: list[dict[str, Any]],
    year_col: str = "year",
    topic_col: str = "topic",
    group_col: str = "group",
) -> dict[str, Any]:
    year_totals: Counter[int] = Counter()
    topic_by_year: dict[str, Counter[int]] = defaultdict(Counter)
    topic_groups: dict[str, Counter[str]] = defaultdict(Counter)
    missing_year = 0

    for rec in records:
        yr = _parse_year(rec.get(year_col) or rec.get("pub_year") or rec.get("date"))
        if yr is None:
            missing_year += 1
            continue
        year_totals[yr] += 1
        raw_t = rec.get(topic_col) or rec.get("method") or rec.get("keyword") or rec.get("keywords") or ""
        topics = [t.strip() for t in re.split(r"[;|,]", str(raw_t)) if t.strip()]
        grp = str(rec.get(group_col) or rec.get("author") or rec.get("affiliation") or rec.get("lab") or "").strip()
        for t in topics:
            topic_by_year[t][yr] += 1
            if grp:
                topic_groups[t][grp] += 1

    years = sorted(year_totals.keys())
    warnings: list[str] = []

    # 1. Latest-year indexing-lag truncation check
    indexing_lag_flag = False
    if len(years) >= 3:
        prev_avg = (year_totals[years[-2]] + year_totals[years[-3]]) / 2.0
        if prev_avg > 0 and year_totals[years[-1]] < 0.65 * prev_avg:
            indexing_lag_flag = True
            warnings.append(
                f"latest_year_indexing_lag: {years[-1]} total ({year_totals[years[-1]]}) dropped >35% below "
                f"{years[-3]}-{years[-2]} average ({prev_avg:.1f}) — treat final year as partial/truncated"
            )

    # 2. Rolling growth & burst detection (recent half vs earlier half)
    mid = max(1, len(years) // 2)
    early_years = years[:mid]
    recent_years = years[mid:]
    early_denom = sum(year_totals[y] for y in early_years)
    recent_denom = sum(year_totals[y] for y in recent_years)

    topic_stats: list[dict[str, Any]] = []
    burst_topics: list[str] = []
    concentrated_topics: list[dict[str, Any]] = []

    for topic, ycounts in sorted(topic_by_year.items()):
        c_early = sum(ycounts[y] for y in early_years)
        c_recent = sum(ycounts[y] for y in recent_years)
        sh_early = c_early / early_denom if early_denom > 0 else 0.0
        sh_recent = c_recent / recent_denom if recent_denom > 0 else 0.0
        pp_delta = (sh_recent - sh_early) * 100.0
        # Zero-baseline guard: never emit finite relative growth rate from baseline 0
        rel_growth = round((sh_recent - sh_early) / sh_early, 4) if sh_early > 0 else None

        # Single-group / lab concentration (HHI & top-1 share)
        gcounts = topic_groups.get(topic, Counter())
        gtot = sum(gcounts.values())
        top1_share = (gcounts.most_common(1)[0][1] / gtot) if gtot > 0 else None
        hhi = round(sum((c / gtot) ** 2 for c in gcounts.values()), 3) if gtot > 0 else None
        if gtot >= 3 and top1_share is not None and top1_share >= 0.60:
            concentrated_topics.append({"topic": topic, "top_group": gcounts.most_common(1)[0][0], "top1_share": round(top1_share, 3), "hhi": hhi, "n": gtot})
            warnings.append(f"single_group_concentration: topic '{topic}' has {top1_share:.0%} of papers from '{gcounts.most_common(1)[0][0]}' (n={gtot})")

        is_burst = (c_recent >= 3) and ((sh_early == 0.0 and sh_recent >= 0.15) or (sh_early > 0 and sh_recent / sh_early >= 1.8 and pp_delta >= 10.0))
        if is_burst:
            burst_topics.append(topic)

        topic_stats.append({
            "topic": topic,
            "early_count": c_early,
            "recent_count": c_recent,
            "early_share_pct": round(sh_early * 100.0, 2),
            "recent_share_pct": round(sh_recent * 100.0, 2),
            "pp_delta": round(pp_delta, 2),
            "relative_growth": rel_growth,
            "burst": is_burst,
            "top1_group_share": round(top1_share, 3) if top1_share is not None else None,
            "group_hhi": hhi,
        })

    return {
        "status": "ok" if not warnings else "warn",
        "summary": {
            "total_records": len(records),
            "dated_records": sum(year_totals.values()),
            "missing_year_records": missing_year,
            "year_span": [years[0], years[-1]] if years else [],
            "indexing_lag_flag": indexing_lag_flag,
            "burst_topics": burst_topics,
            "concentrated_topic_count": len(concentrated_topics),
        },
        "year_denominators": {str(y): year_totals[y] for y in years},
        "topic_metrics": topic_stats,
        "concentrated_topics": concentrated_topics,
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="CSV/TSV/JSON corpus file")
    parser.add_argument("--year-col", default="year")
    parser.add_argument("--topic-col", default="topic")
    parser.add_argument("--group-col", default="group")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    recs = _load_records(args.input)
    report = compute_trends(recs, args.year_col, args.topic_col, args.group_col)
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
