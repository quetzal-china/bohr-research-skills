#!/usr/bin/env python3
"""Deterministic longitudinal trend metrics: rolling growth, indexing-lag truncation, tiny-baseline guard, synonym-drift, venue-scope shift, bursts & group concentration (stdlib-only)."""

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


def _norm_topic_key(topic: str) -> str:
    s = re.sub(r"[^a-z0-9]+", " ", topic.lower()).strip()
    if s.endswith("s") and len(s) > 4:
        s = s[:-1]
    return s


def _acronym_of(topic: str) -> str:
    words = [w for w in re.split(r"[^A-Za-z0-9]+", topic) if w]
    if len(words) < 2:
        return ""
    return "".join(w[0].lower() for w in words)


def _detect_synonym_splits(topics: list[str]) -> list[dict[str, Any]]:
    """Detect probable synonym/formatting splits (hyphen/plural/case variants or acronym vs full phrase)."""
    by_norm: dict[str, list[str]] = defaultdict(list)
    acronyms: dict[str, list[str]] = defaultdict(list)
    for t in topics:
        by_norm[_norm_topic_key(t)].append(t)
        acr = _acronym_of(t)
        if len(acr) >= 2:
            acronyms[acr].append(t)

    splits: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, ...]] = set()
    for variants in by_norm.values():
        if len(variants) >= 2:
            key = tuple(sorted(variants))
            if key not in seen_pairs:
                seen_pairs.add(key)
                splits.append({"reason": "lexical_variant", "variants": sorted(variants)})
    topic_lower = {t.lower().rstrip("s"): t for t in topics}
    for acr, full_list in acronyms.items():
        if acr in topic_lower:
            short_t = topic_lower[acr]
            group = sorted({short_t, *full_list})
            if len(group) >= 2 and tuple(group) not in seen_pairs:
                seen_pairs.add(tuple(group))
                splits.append({"reason": "acronym_full_form_split", "variants": group})
    return splits


def compute_trends(
    records: list[dict[str, Any]],
    year_col: str = "year",
    topic_col: str = "topic",
    group_col: str = "group",
    venue_col: str = "venue",
) -> dict[str, Any]:
    year_totals: Counter[int] = Counter()
    topic_by_year: dict[str, Counter[int]] = defaultdict(Counter)
    topic_groups: dict[str, Counter[str]] = defaultdict(Counter)
    venues_by_year: dict[int, Counter[str]] = defaultdict(Counter)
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
        ven = str(rec.get(venue_col) or rec.get("journal") or rec.get("conference") or rec.get("source") or "").strip()
        if ven:
            venues_by_year[yr][ven] += 1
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

    # 2. Rolling growth, tiny-baseline explosion guard & burst detection
    mid = max(1, len(years) // 2)
    early_years = years[:mid]
    recent_years = years[mid:]
    early_denom = sum(year_totals[y] for y in early_years)
    recent_denom = sum(year_totals[y] for y in recent_years)

    topic_stats: list[dict[str, Any]] = []
    burst_topics: list[str] = []
    concentrated_topics: list[dict[str, Any]] = []
    tiny_baseline_topics: list[str] = []

    for topic, ycounts in sorted(topic_by_year.items()):
        c_early = sum(ycounts[y] for y in early_years)
        c_recent = sum(ycounts[y] for y in recent_years)
        sh_early = c_early / early_denom if early_denom > 0 else 0.0
        sh_recent = c_recent / recent_denom if recent_denom > 0 else 0.0
        pp_delta = (sh_recent - sh_early) * 100.0
        # Zero-baseline guard: never emit finite relative growth rate from baseline 0
        rel_growth = round((sh_recent - sh_early) / sh_early, 4) if sh_early > 0 else None

        tiny_baseline_explosion = (0 < c_early <= 2) and (sh_early > 0) and (sh_recent / sh_early >= 3.0)
        if tiny_baseline_explosion:
            tiny_baseline_topics.append(topic)
            warnings.append(
                f"tiny_baseline_growth_explosion: topic '{topic}' grew from tiny baseline ({c_early} -> {c_recent}); "
                f"report raw counts and pp_delta ({pp_delta:+.2f}pp) instead of inflated % growth"
            )

        # Single-group / lab concentration (HHI & top-1 share)
        gcounts = topic_groups.get(topic, Counter())
        gtot = sum(gcounts.values())
        top1_share = (gcounts.most_common(1)[0][1] / gtot) if gtot > 0 else None
        hhi = round(sum((c / gtot) ** 2 for c in gcounts.values()), 3) if gtot > 0 else None
        if gtot >= 3 and top1_share is not None and top1_share >= 0.60:
            concentrated_topics.append({"topic": topic, "top_group": gcounts.most_common(1)[0][0], "top1_share": round(top1_share, 3), "hhi": hhi, "n": gtot})
            warnings.append(f"single_group_concentration: topic '{topic}' has {top1_share:.0%} of papers from '{gcounts.most_common(1)[0][0]}' (n={gtot}, HHI={hhi})")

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
            "tiny_baseline_explosion": tiny_baseline_explosion,
            "burst": is_burst,
            "top1_group_share": round(top1_share, 3) if top1_share is not None else None,
            "group_hhi": hhi,
        })

    # 3. Synonym-drift / keyword-split detection
    synonym_splits = _detect_synonym_splits(sorted(topic_by_year.keys()))
    if synonym_splits:
        warnings.append(
            f"synonym_drift_split: {len(synonym_splits)} potential topic/acronym split(s) detected "
            f"({synonym_splits[0]['variants']}) — run alias sensitivity check before declaring a trend"
        )

    # 4. Venue-scope shift detection (early vs recent venue mix)
    early_venues: Counter[str] = Counter()
    recent_venues: Counter[str] = Counter()
    for y in early_years:
        early_venues.update(venues_by_year[y])
    for y in recent_years:
        recent_venues.update(venues_by_year[y])
    venue_scope_shifts: list[dict[str, Any]] = []
    e_vtot = sum(early_venues.values())
    r_vtot = sum(recent_venues.values())
    if e_vtot >= 2 and r_vtot >= 2:
        for v in sorted(set(early_venues) | set(recent_venues)):
            e_sh = early_venues[v] / e_vtot
            r_sh = recent_venues[v] / r_vtot
            delta_pp = round((r_sh - e_sh) * 100.0, 2)
            if abs(delta_pp) >= 25.0:
                venue_scope_shifts.append({
                    "venue": v,
                    "early_share_pct": round(e_sh * 100.0, 2),
                    "recent_share_pct": round(r_sh * 100.0, 2),
                    "pp_delta": delta_pp,
                })
        if venue_scope_shifts:
            warnings.append(
                f"venue_scope_shift: corpus venue composition shifted >=25pp ({venue_scope_shifts[0]['venue']}: {venue_scope_shifts[0]['pp_delta']:+.1f}pp) — check if trend is a venue-mix artifact"
            )

    return {
        "status": "ok" if not warnings else "warn",
        "summary": {
            "total_records": len(records),
            "dated_records": sum(year_totals.values()),
            "missing_year_records": missing_year,
            "year_span": [years[0], years[-1]] if years else [],
            "indexing_lag_flag": indexing_lag_flag,
            "burst_topics": burst_topics,
            "tiny_baseline_topics": tiny_baseline_topics,
            "concentrated_topic_count": len(concentrated_topics),
            "synonym_split_count": len(synonym_splits),
            "venue_scope_shift_count": len(venue_scope_shifts),
        },
        "year_denominators": {str(y): year_totals[y] for y in years},
        "topic_metrics": topic_stats,
        "concentrated_topics": concentrated_topics,
        "synonym_split_candidates": synonym_splits,
        "venue_scope_shifts": venue_scope_shifts,
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="CSV/TSV/JSON corpus file")
    parser.add_argument("--year-col", default="year")
    parser.add_argument("--topic-col", default="topic")
    parser.add_argument("--group-col", default="group")
    parser.add_argument("--venue-col", default="venue")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    recs = _load_records(args.input)
    report = compute_trends(recs, args.year_col, args.topic_col, args.group_col, args.venue_col)
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
