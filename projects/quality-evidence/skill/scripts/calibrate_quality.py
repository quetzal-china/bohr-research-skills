#!/usr/bin/env python3
"""Deterministic quality-appraisal calibration, critical-flaw downgrade & visibility verifier (stdlib-only)."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

CRITICAL_DIMS = {"design", "sampling", "sample_size", "measurement", "statistics", "bias", "blinding", "allocation", "leakage"}
HIGH_RATINGS = {"high", "strong", "supported", "a", "pass_high"}
DEFECT_RATINGS = {"observed", "high_risk", "fatal", "critical_flaw", "fail", "flawed"}
CEILING_FLAW_KEYWORDS = ("no_control", "leakage", "endpoint_switch", "post_hoc_endpoint", "p_hack", "unblinded_subjective")


def _extract_studies(obj: Any) -> list[dict[str, Any]]:
    if isinstance(obj, list):
        return [x for x in obj if isinstance(x, dict)]
    if isinstance(obj, dict):
        for k in ("studies", "appraisals", "evaluations", "papers", "records", "items"):
            v = obj.get(k)
            if isinstance(v, list) and v and isinstance(v[0], dict):
                return [x for x in v if isinstance(x, dict)]
    return []


def calibrate(data: Any) -> dict[str, Any]:
    studies = _extract_studies(data)
    warnings: list[str] = []
    visibility_counts: Counter[str] = Counter()
    overall_counts: Counter[str] = Counter()
    dim_counts: dict[str, Counter[str]] = {}
    downgrade_violations: list[dict[str, Any]] = []
    abstract_only_penalties: list[str] = []
    coi_bias_flags: list[dict[str, Any]] = []
    uncertainty_bands: dict[str, str] = {}

    for idx, st in enumerate(studies):
        sid = str(st.get("id") or st.get("study_id") or st.get("paper_id") or st.get("title") or f"study_{idx + 1}")
        vis = str(st.get("access") or st.get("visibility") or st.get("text_scope") or "unspecified").strip().lower()
        if "abstract" in vis or st.get("abstract_only") is True:
            vis_norm = "abstract_only_pending"
        elif any(t in vis for t in ("full", "pdf", "complete")):
            vis_norm = "full_text_verified"
        elif any(t in vis for t in ("unreadable", "scan", "missing")):
            vis_norm = "unreadable_or_missing"
        else:
            vis_norm = vis
        visibility_counts[vis_norm] += 1

        overall = str(st.get("overall_rating") or st.get("rating") or st.get("grade") or st.get("verdict") or "unspecified").strip().lower()
        overall_counts[overall] += 1

        # Inspect rubric dimensions (either dict `dimensions` or list `checks`/`criteria`)
        dims_list: list[tuple[str, str, bool]] = []
        dims_obj = st.get("dimensions") or st.get("rubric") or st.get("scores")
        if isinstance(dims_obj, dict):
            for dk, dv in dims_obj.items():
                if isinstance(dv, dict):
                    val = str(dv.get("rating") or dv.get("status") or dv.get("verdict") or "").strip().lower()
                    crit = bool(dv.get("critical", dk.lower() in CRITICAL_DIMS))
                else:
                    val = str(dv).strip().lower()
                    crit = dk.lower() in CRITICAL_DIMS
                dims_list.append((dk.lower(), val, crit))
        checks_obj = st.get("checks") or st.get("criteria") or []
        if isinstance(checks_obj, list):
            for ch in checks_obj:
                if isinstance(ch, dict):
                    dk = str(ch.get("dimension") or ch.get("name") or "criterion").lower()
                    val = str(ch.get("rating") or ch.get("status") or ch.get("verdict") or "").strip().lower()
                    crit = bool(ch.get("critical", dk in CRITICAL_DIMS))
                    dims_list.append((dk, val, crit))

        crit_defects = [dk for dk, val, crit in dims_list if crit and val in DEFECT_RATINGS]
        crit_unknowns = [dk for dk, val, crit in dims_list if crit and val in {"unknown", "unclear", "unreported", "missing"}]
        # Also detect explicit fatal/ceiling flaws (no control arm, data leakage, post-hoc endpoint switching)
        raw_flaws = st.get("critical_flaws") or st.get("fatal_flaws") or []
        if isinstance(raw_flaws, list):
            for fl in raw_flaws:
                fls = str(fl).strip().lower()
                if fls and fls not in crit_defects:
                    crit_defects.append(fls)
        for dk, val, _ in dims_list:
            dim_counts.setdefault(dk, Counter())[val] += 1

        # 1. Critical-flaw ceiling downgrade gating check
        if crit_defects and overall in HIGH_RATINGS:
            downgrade_violations.append({"study": sid, "overall": overall, "critical_defects": crit_defects, "reason": "critical_flaw_must_downgrade"})
            warnings.append(f"{sid}: overall rating '{overall}' violates critical-flaw downgrade gate (critical defects: {crit_defects})")
        elif crit_unknowns and overall in HIGH_RATINGS:
            downgrade_violations.append({"study": sid, "overall": overall, "critical_unknowns": crit_unknowns, "reason": "critical_unknown_blocks_high_rating"})
            warnings.append(f"{sid}: overall rating '{overall}' issued despite critical unknown dimension(s): {crit_unknowns}")

        # 2. Abstract-only visibility fairness check
        if vis_norm == "abstract_only_pending" and crit_defects:
            abstract_only_penalties.append(sid)
            warnings.append(f"{sid}: abstract-only study given hard defect(s) {crit_defects} — verify defect is explicit in abstract, not missing full-text")

        # 3. Conflict-of-interest / funding bias tracking
        coi = str(st.get("coi") or st.get("funding_bias") or st.get("conflict_of_interest") or "").strip().lower()
        if coi in {"undisclosed", "missing", "industry_unmitigated", "sponsor_controlled", "high"}:
            coi_bias_flags.append({"study": sid, "coi": coi})
            warnings.append(f"{sid}: conflict-of-interest/funding bias flag '{coi}' — disclose in bias domain")

        # 4. Calibrated uncertainty band
        if vis_norm in {"abstract_only_pending", "unreadable_or_missing"} or len(crit_unknowns) >= 2:
            uncertainty_bands[sid] = "wide"
        elif crit_defects or crit_unknowns or coi_bias_flags and coi_bias_flags[-1]["study"] == sid:
            uncertainty_bands[sid] = "moderate"
        else:
            uncertainty_bands[sid] = "narrow"

    return {
        "status": "ok" if not warnings else "warn",
        "summary": {
            "total_studies": len(studies),
            "visibility_breakdown": dict(visibility_counts),
            "overall_rating_breakdown": dict(overall_counts),
            "downgrade_violations": len(downgrade_violations),
            "abstract_only_hard_defect_warnings": len(abstract_only_penalties),
            "coi_bias_flags": len(coi_bias_flags),
        },
        "dimension_summary": {k: dict(v) for k, v in dim_counts.items()},
        "downgrade_violations": downgrade_violations,
        "coi_bias_flags": coi_bias_flags,
        "uncertainty_bands": uncertainty_bands,
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="JSON file of study appraisals or result.json")
    parser.add_argument("--out", type=Path, default=None, help="Optional JSON output report path")
    args = parser.parse_args(argv)
    data = json.loads(args.input.read_text(encoding="utf-8"))
    report = calibrate(data)
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
