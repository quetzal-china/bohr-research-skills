#!/usr/bin/env python3
"""Optional stdlib-only taxonomy & metadata-consistency helper for library-classifier.

Advisory exit 0: audits single- vs multi-label assignments, metadata conflicts across
same-SHA/same-DOI records, and tag-coverage imbalance without imposing a custom schema.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


def audit_classification(records: list[dict[str, Any]], taxonomy: list[str] | None = None, multi_label: bool = False) -> dict[str, Any]:
    warnings: list[str] = []
    allowed = set(taxonomy) if taxonomy else None
    tag_counts: Counter[str] = Counter()
    unclassified: list[str] = []
    unknown_tags: list[dict[str, Any]] = []
    multi_label_violations: list[str] = []
    by_hash: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_doi: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for idx, rec in enumerate(records):
        rid = str(rec.get("id") or rec.get("path") or f"rec_{idx + 1}")
        raw_tags = rec.get("labels") if rec.get("labels") is not None else rec.get("tags")
        if raw_tags is None:
            single = rec.get("label") or rec.get("category") or rec.get("kind")
            tags = [str(single)] if single not in (None, "") else []
        elif isinstance(raw_tags, list):
            tags = [str(t).strip() for t in raw_tags if str(t).strip()]
        else:
            tags = [str(raw_tags).strip()] if str(raw_tags).strip() else []

        if not tags:
            unclassified.append(rid)
        if not multi_label and len(tags) > 1:
            multi_label_violations.append(rid)
        for t in tags:
            tag_counts[t] += 1
            if allowed is not None and t not in allowed:
                unknown_tags.append({"id": rid, "tag": t})

        sha = str(rec.get("sha256") or "").strip().lower()
        if sha:
            by_hash[sha].append({"id": rid, "tags": sorted(tags), "year": rec.get("year"), "doi": rec.get("doi")})
        doi = str(rec.get("doi") or "").strip().lower()
        if doi:
            by_doi[doi].append({"id": rid, "tags": sorted(tags), "sha256": sha, "year": rec.get("year")})

    # Duplicate/metadata conflicts across identical SHA-256 or identical DOI
    sha_conflicts = []
    for sha, grp in by_hash.items():
        if len(grp) > 1:
            tag_sets = {tuple(x["tags"]) for x in grp}
            years = {str(x["year"]) for x in grp if x.get("year") not in (None, "")}
            if len(tag_sets) > 1 or len(years) > 1:
                sha_conflicts.append({"sha256": sha[:16], "ids": [x["id"] for x in grp], "tag_sets": [list(ts) for ts in sorted(tag_sets)], "years": sorted(years)})

    doi_version_groups = []
    for doi, grp in by_doi.items():
        if len(grp) > 1:
            shas = {x["sha256"] for x in grp if x.get("sha256")}
            if len(shas) > 1:
                doi_version_groups.append({"doi": doi, "ids": [x["id"] for x in grp], "distinct_sha_count": len(shas)})

    # Tag coverage imbalance stats
    imbalance = {}
    if tag_counts:
        vals = list(tag_counts.values())
        imbalance = {
            "unique_tags": len(tag_counts),
            "min_count": min(vals),
            "max_count": max(vals),
            "max_to_min_ratio": round(max(vals) / max(1, min(vals)), 2),
            "singleton_tags": sorted(t for t, c in tag_counts.items() if c == 1),
        }
        if imbalance["max_to_min_ratio"] >= 5.0 and len(records) >= 10:
            warnings.append(f"tag_imbalance_high: max/min ratio {imbalance['max_to_min_ratio']} — check over-broad catch-all label")

    if unclassified:
        warnings.append(f"unclassified_records: {len(unclassified)} record(s) lack category/label")
    if unknown_tags:
        warnings.append(f"out_of_taxonomy_tags: {len(unknown_tags)} tag assignment(s) not in declared taxonomy")
    if multi_label_violations:
        warnings.append(f"single_label_violations: {len(multi_label_violations)} record(s) have multiple tags under single-label mode")
    if sha_conflicts:
        warnings.append(f"same_sha_metadata_conflicts: {len(sha_conflicts)} identical-byte group(s) carry conflicting tags/years")
    if doi_version_groups:
        warnings.append(f"same_doi_diff_bytes: {len(doi_version_groups)} DOI(s) span distinct bytes (keep versions separate, do not delete)")

    return {
        "record_count": len(records),
        "mode": "multi_label" if multi_label else "single_label",
        "tag_distribution": dict(tag_counts.most_common()),
        "imbalance": imbalance,
        "unclassified_ids": unclassified[:30],
        "unknown_tags": unknown_tags[:30],
        "multi_label_violations": multi_label_violations[:30],
        "sha_conflicts": sha_conflicts[:20],
        "doi_version_groups": doi_version_groups[:20],
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec_json", type=Path, help="JSON list of records or {'records': [...], 'taxonomy': [...], 'multi_label': bool}")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        raw = json.loads(args.spec_json.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            report = audit_classification(raw.get("records") or [], raw.get("taxonomy"), bool(raw.get("multi_label", False)))
        elif isinstance(raw, list):
            report = audit_classification(raw)
        else:
            raise ValueError("Expected JSON list or object with 'records'")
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
