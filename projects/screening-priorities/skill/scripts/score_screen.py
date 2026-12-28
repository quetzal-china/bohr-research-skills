#!/usr/bin/env python3
"""Transparent multi-criteria PICO/method/evidence-tier scorer for screening-priorities (stdlib-only)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

DEFAULT_WEIGHTS = {
    "directness": 0.35,
    "object_match": 0.25,
    "evidence_completeness": 0.20,
    "method_fit": 0.20,
}


def score_candidates(records: list[dict[str, Any]], weights: dict[str, float] | None = None, budget_k: int | None = None, border_band: float = 0.08) -> dict[str, Any]:
    w = weights or DEFAULT_WEIGHTS
    w_sum = sum(float(v) for v in w.values()) or 1.0
    norm_w = {k: float(v) / w_sum for k, v in w.items()}

    scored: list[dict[str, Any]] = []
    for idx, r in enumerate(records):
        rid = str(r.get("id") or f"rec_{idx + 1}")
        dims = r.get("scores") or {}
        missing_dims = [k for k in norm_w if dims.get(k) is None]
        total = sum(float(dims.get(k, 0.0)) * wt for k, wt in norm_w.items())
        scored.append({
            "id": rid,
            "weighted_score": round(total, 4),
            "missing_criteria": missing_dims,
            "component_contributions": {k: round(float(dims.get(k, 0.0)) * wt, 4) for k, wt in norm_w.items()},
        })

    scored.sort(key=lambda x: (-x["weighted_score"], x["id"]))
    for rank, item in enumerate(scored, 1):
        item["rank"] = rank

    # Identify cutoff & borderline manual-review items around budget_k
    k = budget_k if (budget_k is not None and 0 < budget_k <= len(scored)) else None
    borderline: list[str] = []
    cutoff_score = None
    if k is not None:
        cutoff_score = scored[k - 1]["weighted_score"]
        for item in scored:
            if abs(item["weighted_score"] - cutoff_score) <= border_band or item["missing_criteria"]:
                borderline.append(item["id"])
        for item in scored:
            item["tier"] = "top_k_priority" if item["rank"] <= k else ("borderline_review" if item["id"] in borderline else "defer_or_low")
    else:
        for item in scored:
            item["tier"] = "manual_review_missing_data" if item["missing_criteria"] else "ranked"

    # Top-k sensitivity across k-1, k, k+1
    sensitivity: dict[str, Any] = {}
    if k is not None:
        for kk in sorted({max(1, k - 1), k, min(len(scored), k + 1)}):
            sensitivity[f"k={kk}"] = [x["id"] for x in scored[:kk]]

    # Pre-ranking duplicate DOI/title detection & rationale completeness
    seen_doi: dict[str, list[str]] = {}
    seen_title: dict[str, list[str]] = {}
    missing_rationale: list[str] = []
    for idx, r in enumerate(records):
        rid = str(r.get("id") or f"rec_{idx + 1}")
        doi = str(r.get("doi") or "").strip().lower()
        title = str(r.get("title") or "").strip().lower()
        if doi:
            seen_doi.setdefault(doi, []).append(rid)
        if title:
            seen_title.setdefault(title, []).append(rid)
        if not str(r.get("rationale") or r.get("reason") or "").strip():
            missing_rationale.append(rid)

    dup_groups = {**{f"doi:{d}": ids for d, ids in seen_doi.items() if len(ids) > 1}, **{f"title:{t}": ids for t, ids in seen_title.items() if len(ids) > 1}}
    by_score: dict[float, list[str]] = {}
    for item in scored:
        by_score.setdefault(item["weighted_score"], []).append(item["id"])
    tie_groups = {str(sc): ids for sc, ids in by_score.items() if len(ids) > 1}
    tie_at_cutoff = bool(cutoff_score is not None and len(by_score.get(cutoff_score, [])) > 1)

    warnings: list[str] = []
    if dup_groups:
        warnings.append(f"duplicate_before_ranking: {len(dup_groups)} group(s) share DOI/title — deduplicate before consuming top-k slots")
    if tie_at_cutoff:
        warnings.append(f"tie_at_cutoff: multiple records tied at score {cutoff_score} — disclose deterministic tie-break rule")
    if missing_rationale:
        warnings.append(f"missing_rationale_ids: {len(missing_rationale)} record(s) lack explicit ranking rationale")

    return {
        "candidate_count": len(scored),
        "weights_normalized": {k: round(v, 4) for k, v in norm_w.items()},
        "budget_k": k,
        "cutoff_score": cutoff_score,
        "borderline_manual_review_ids": borderline,
        "tie_groups": tie_groups,
        "tie_at_cutoff": tie_at_cutoff,
        "duplicate_groups": dup_groups,
        "missing_rationale_ids": missing_rationale[:30],
        "budget_sensitivity": sensitivity,
        "warnings": warnings,
        "ranked": scored,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec_json", type=Path, help="JSON with {'records': [...], 'weights': {...}, 'budget_k': int}")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        spec = json.loads(args.spec_json.read_text(encoding="utf-8"))
        report = score_candidates(
            spec.get("records") or [],
            spec.get("weights"),
            spec.get("budget_k"),
            float(spec.get("border_band", 0.08)),
        )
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
