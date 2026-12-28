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

    return {
        "candidate_count": len(scored),
        "weights_normalized": {k: round(v, 4) for k, v in norm_w.items()},
        "budget_k": k,
        "cutoff_score": cutoff_score,
        "borderline_manual_review_ids": borderline,
        "budget_sensitivity": sensitivity,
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
