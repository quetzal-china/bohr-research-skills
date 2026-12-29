#!/usr/bin/env python3
"""Cross-database query-equivalence, 6-link provenance trace, and systematic field-gap auditor (stdlib-only)."""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import sys
from typing import Any

SYNTAX_MISMATCH_RULES = {
    "crossref": [
        (re.compile(r"\b(?:TITLE|AUTH|PUB_YEAR|OPEN_ACCESS)\s*:", re.I), "Europe PMC field-colon syntax used on Crossref"),
        (re.compile(r"\bpublication_year\s*:", re.I), "OpenAlex filter syntax used on Crossref"),
    ],
    "europepmc": [
        (re.compile(r"\bquery\.(?:title|author|bibliographic)\b", re.I), "Crossref query.* parameter syntax used on Europe PMC"),
        (re.compile(r"\bfrom-pub-date\b", re.I), "Crossref date filter syntax used on Europe PMC"),
    ],
    "openalex": [
        (re.compile(r"\b(?:TITLE|PUB_YEAR)\s*:", re.I), "Europe PMC field-colon syntax used on OpenAlex"),
        (re.compile(r"\bquery\.title\b", re.I), "Crossref query.title syntax used on OpenAlex"),
    ],
}
YEAR_FILTER_RE = re.compile(r"\b((?:19|20)\d{2})\b")


def _extract_query_text(q: dict[str, Any]) -> str:
    req = q.get("request")
    if isinstance(req, str):
        return req.strip()
    if isinstance(req, dict):
        return json.dumps(req, ensure_ascii=False, sort_keys=True)
    for k in ("query", "expression", "q", "params", "parameters"):
        val = q.get(k)
        if isinstance(val, str) and val.strip():
            return val.strip()
        if isinstance(val, dict):
            return json.dumps(val, ensure_ascii=False, sort_keys=True)
    return ""


def audit_query_equivalence(queries: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit cross-database query syntax adaptation, copy-paste risk, and date/scope asymmetry."""
    warnings: list[str] = []
    by_source: dict[str, list[dict[str, Any]]] = defaultdict(list)
    literal_to_sources: dict[str, set[str]] = defaultdict(set)
    source_years: dict[str, set[str]] = defaultdict(set)
    syntax_alerts: list[dict[str, Any]] = []

    for q in queries:
        if not isinstance(q, dict):
            continue
        src = str(q.get("adapter") or q.get("source") or "unknown").lower()
        qid = str(q.get("id") or "unknown")
        qtxt = _extract_query_text(q)
        by_source[src].append({"id": qid, "text": qtxt, "outcome": q.get("outcome") or q.get("status")})
        if qtxt:
            norm = re.sub(r"\s+", " ", qtxt).strip()
            literal_to_sources[norm].add(src)
            for y in YEAR_FILTER_RE.findall(norm):
                source_years[src].add(y)
            for rx, msg in SYNTAX_MISMATCH_RULES.get(src, []):
                if rx.search(norm):
                    syntax_alerts.append({"query_id": qid, "source": src, "issue": msg})
                    warnings.append(f"query_syntax_mismatch({qid}/{src}): {msg}")

    unadapted_copy_paste = [
        {"query_text": txt[:120], "sources": sorted(srcs)}
        for txt, srcs in sorted(literal_to_sources.items())
        if len(srcs) > 1 and not re.fullmatch(r"10\.\d{4,9}/\S+", txt)
    ]
    for item in unadapted_copy_paste:
        warnings.append(f"unadapted_identical_query_across_sources: {item['sources']} share literal {item['query_text']!r}")

    year_sets = {s: ys for s, ys in source_years.items() if ys}
    scope_asymmetry = False
    if len(year_sets) >= 2 and len({frozenset(ys) for ys in year_sets.values()}) > 1:
        scope_asymmetry = True
        warnings.append(f"query_year_scope_asymmetry: { {s: sorted(ys) for s, ys in year_sets.items()} }")

    return {
        "sources_queried": sorted(by_source.keys()),
        "queries_per_source": {s: len(qs) for s, qs in sorted(by_source.items())},
        "syntax_alerts": syntax_alerts,
        "unadapted_copy_paste": unadapted_copy_paste,
        "year_scope_asymmetry": scope_asymmetry,
        "warnings": warnings,
    }


def audit_provenance_and_gaps(data: dict[str, Any]) -> dict[str, Any]:
    """Verify 6-link provenance trace, unique-per-source works, pairwise overlap, and systematic field gaps."""
    warnings: list[str] = []
    qlog = data.get("query_log") if isinstance(data.get("query_log"), list) else []
    works = data.get("works") if isinstance(data.get("works"), list) else []
    dedup = data.get("deduplication") if isinstance(data.get("deduplication"), list) else []

    query_eq = audit_query_equivalence(qlog)
    warnings.extend(query_eq["warnings"])

    valid_qids = {str(q.get("id")) for q in qlog if isinstance(q, dict) and q.get("id")}
    traced_works = 0
    untraced_works: list[str] = []
    source_work_sets: dict[str, set[str]] = defaultdict(set)
    source_field_counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    all_fields_seen: set[str] = set()

    for idx, w in enumerate(works):
        if not isinstance(w, dict):
            continue
        wid = str(w.get("work_id") or w.get("id") or f"work-{idx+1}")
        srcs = w.get("sources") if isinstance(w.get("sources"), list) else []
        for s in srcs:
            source_work_sets[str(s)].add(wid)

        fields = w.get("fields") if isinstance(w.get("fields"), dict) else {}
        has_link = False
        if fields:
            for fname, fobj in fields.items():
                all_fields_seen.add(fname)
                obs = fobj.get("observations") if isinstance(fobj, dict) and isinstance(fobj.get("observations"), list) else []
                for ob in obs:
                    if not isinstance(ob, dict):
                        continue
                    ob_src = str(ob.get("source") or "")
                    if ob_src:
                        source_field_counts[ob_src][fname] += 1
                    has_ptr = bool(ob.get("pointer") or ob.get("original_locator") or ob.get("original_field_locator"))
                    has_snap = bool(ob.get("snapshot_path") or ob.get("path") or ob.get("original_locator"))
                    qid_ok = (not valid_qids) or (str(ob.get("query_id") or "") in valid_qids)
                    if has_ptr and has_snap and qid_ok:
                        has_link = True
        else:
            # Support native output_contract work records carrying original_locator / provenance
            if any(w.get(k) for k in ("original_locator", "original_field_locators", "provenance", "source_pointer", "locator", "pointer")):
                has_link = True

        if has_link:
            traced_works += 1
        else:
            untraced_works.append(wid)

    if untraced_works:
        warnings.append(f"untraced_works_missing_6link_provenance: {untraced_works[:8]}")

    # Exclusive works per source & pairwise overlap
    exclusive_by_source: dict[str, list[str]] = {}
    all_srcs = sorted(source_work_sets.keys())
    for s in all_srcs:
        others = set().union(*(source_work_sets[o] for o in all_srcs if o != s)) if len(all_srcs) > 1 else set()
        exclusive_by_source[s] = sorted(source_work_sets[s] - others)

    pairwise_overlap: dict[str, int] = {}
    for i, s1 in enumerate(all_srcs):
        for s2 in all_srcs[i + 1:]:
            pairwise_overlap[f"{s1}&{s2}"] = len(source_work_sets[s1] & source_work_sets[s2])

    # Systematic field gaps (fields missing in >= 50% or 100% of a source's works)
    systematic_field_gaps: dict[str, list[dict[str, Any]]] = {}
    for s in all_srcs:
        n_w = len(source_work_sets[s])
        if n_w == 0:
            continue
        gaps = []
        for fname in sorted(all_fields_seen):
            present = min(n_w, source_field_counts[s].get(fname, 0))
            missing_rate = round((n_w - present) / n_w, 4)
            if missing_rate >= 0.5:
                gaps.append({"field": fname, "missing_rate": missing_rate, "present_in": present, "source_works": n_w})
        if gaps:
            systematic_field_gaps[s] = gaps

    return {
        "query_equivalence": query_eq,
        "provenance_trace": {
            "total_works": len(works),
            "traced_works": traced_works,
            "trace_completeness_rate": round(traced_works / len(works), 4) if works else None,
            "untraced_work_ids": untraced_works[:10],
            "dedup_events_logged": len(dedup),
        },
        "source_coverage": {
            "works_per_source": {s: len(ws) for s, ws in sorted(source_work_sets.items())},
            "exclusive_works_by_source": exclusive_by_source,
            "pairwise_overlap": pairwise_overlap,
            "systematic_field_gaps": systematic_field_gaps,
        },
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Replay JSON or result.json to audit")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    data = json.loads(args.input.read_text(encoding="utf-8-sig"))
    rep = audit_provenance_and_gaps(data)
    text = json.dumps(rep, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
