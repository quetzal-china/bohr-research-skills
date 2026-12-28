#!/usr/bin/env python3
"""Deterministic evidence-matrix builder: confirmation-bias, circular/secondary double-counting, quality-weighted conflict reconciliation, gap/next-step separation & single-family fragility auditor (stdlib-only)."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

QUALITY_WEIGHT = {
    "high": 3, "strong": 3, "rct": 3, "tier1": 3, "a": 3,
    "medium": 2, "moderate": 2, "observational": 2, "tier2": 2, "b": 2,
    "low": 1, "weak": 1, "preprint": 1, "secondary": 1, "commentary": 1, "tier3": 1, "c": 1,
}
SECONDARY_TYPES = {"secondary", "review", "survey", "commentary", "editorial", "news", "blog", "reanalysis"}


def _quality_score(q: str) -> int:
    low = q.strip().lower()
    for k, w in QUALITY_WEIGHT.items():
        if k in low:
            return w
    return 2


def build_evidence_matrix(data: dict[str, Any]) -> dict[str, Any]:
    # Build evidence lookup (id -> family/source/quality/primary_origin/source_type)
    ev_index: dict[str, dict[str, Any]] = {}
    for key in ("evidence", "evidence_matrix", "sources", "documents", "records"):
        items = data.get(key)
        if not isinstance(items, list):
            continue
        for it in items:
            if isinstance(it, dict):
                eid = str(it.get("id") or it.get("evidence_id") or it.get("source_id") or "")
                if eid:
                    ev_index[eid] = {
                        "family": str(it.get("family") or it.get("family_id") or it.get("doi") or eid),
                        "quality": str(it.get("quality") or it.get("grade") or it.get("tier") or "unspecified"),
                        "source_type": str(it.get("source_type") or it.get("type") or it.get("kind") or "primary").lower(),
                        "primary_origin": str(it.get("cites_primary") or it.get("derived_from") or it.get("parent_id") or it.get("dataset") or "").strip(),
                    }

    claims = (
        data.get("claims")
        or data.get("hypotheses")
        or data.get("findings")
        or data.get("sub_questions")
        or data.get("conclusions")
        or []
    )
    rows: list[dict[str, Any]] = []
    warnings: list[str] = []
    one_sided_claims: list[str] = []
    single_family_claims: list[str] = []
    circular_double_count_claims: list[str] = []
    unreconciled_conflict_claims: list[str] = []
    gaps_without_next_step_claims: list[str] = []
    dangling_ids: list[str] = []

    for idx, cl in enumerate(claims):
        if not isinstance(cl, dict):
            continue
        cid = str(cl.get("id") or cl.get("claim_id") or cl.get("sub_question_id") or f"C{idx + 1}")
        sq = str(cl.get("sub_question") or cl.get("question") or cl.get("topic") or "")
        hyp = str(cl.get("hypothesis") or cl.get("claim") or cl.get("statement") or cl.get("finding") or "")
        sup = [str(x) for x in (cl.get("supporting_evidence") or cl.get("support_ids") or cl.get("evidence_ids") or [])]
        contra = [str(x) for x in (cl.get("contradicting_evidence") or cl.get("counter_ids") or cl.get("counterevidence") or [])]
        gaps = cl.get("unresolved_gaps") or cl.get("gaps") or cl.get("limitations") or []
        if isinstance(gaps, str):
            gaps = [gaps] if gaps.strip() else []
        next_step = cl.get("falsifiable_next_step") or cl.get("next_step") or cl.get("verification_step") or cl.get("decision_trigger")
        reconciliation = cl.get("reconciliation") or cl.get("conflict_resolution") or cl.get("synthesis") or cl.get("weighing_rationale")

        # Dangling ID check if evidence index was provided
        if ev_index:
            for eid in sup + contra:
                if eid not in ev_index:
                    dangling_ids.append(f"{cid}:{eid}")

        sup_families = sorted({ev_index[eid]["family"] if eid in ev_index else eid for eid in sup})
        sup_qualities = sorted({ev_index[eid]["quality"] for eid in sup if eid in ev_index})

        # 1. One-sided confirmation-bias check
        confirmation_bias_risk = len(sup) >= 2 and len(contra) == 0 and len(gaps) == 0
        if confirmation_bias_risk:
            one_sided_claims.append(cid)
            warnings.append(f"{cid}: one-sided support ({len(sup)} supporting, 0 counterevidence, 0 gaps) — verify counterevidence search was executed")

        # 2. Single-family fragility (leave-one-family-out collapses all support)
        single_family_fragile = len(sup) >= 1 and len(sup_families) == 1
        if single_family_fragile:
            single_family_claims.append(cid)
            warnings.append(f"{cid}: single-family fragility — all supporting evidence traces to family '{sup_families[0]}'")

        # 3. Circular / secondary-citation double-counting detector
        circular_double_count = False
        if len(sup) >= 2 and ev_index:
            origins = Counter()
            secondary_only = True
            for eid in sup:
                meta = ev_index.get(eid)
                if not meta:
                    secondary_only = False
                    continue
                if meta["source_type"] not in SECONDARY_TYPES:
                    secondary_only = False
                root_id = meta["primary_origin"] or eid
                origins[root_id] += 1
                if meta["primary_origin"] and meta["primary_origin"] in sup:
                    circular_double_count = True
            if any(cnt >= 2 for cnt in origins.values()) or secondary_only:
                circular_double_count = True
            if circular_double_count:
                circular_double_count_claims.append(cid)
                warnings.append(f"{cid}: circular_or_secondary_double_count — supporting sources share a primary origin or are all secondary citations")

        # 4. Quality-weighted conflicting-study reconciliation check
        sup_q_weight = sum(_quality_score(ev_index[e]["quality"]) for e in sup if e in ev_index)
        con_q_weight = sum(_quality_score(ev_index[e]["quality"]) for e in contra if e in ev_index)
        unreconciled_conflict = bool(sup and contra and not reconciliation)
        if unreconciled_conflict:
            unreconciled_conflict_claims.append(cid)
            warnings.append(
                f"{cid}: unreconciled_conflict — both support (weight={sup_q_weight}) and counterevidence (weight={con_q_weight}) present without quality-weighted reconciliation"
            )

        # 5. Evidence-gap vs falsifiable-next-step separation check
        gap_missing_next_step = bool(gaps and not next_step)
        if gap_missing_next_step:
            gaps_without_next_step_claims.append(cid)
            warnings.append(f"{cid}: gap_without_falsifiable_next_step — unresolved gap lacks explicit falsifiable next step or decision trigger")

        rows.append({
            "id": cid,
            "sub_question": sq[:120],
            "hypothesis_or_claim": hyp[:160],
            "supporting_count": len(sup),
            "contradicting_count": len(contra),
            "supporting_quality_weight": sup_q_weight,
            "contradicting_quality_weight": con_q_weight,
            "supporting_families": sup_families,
            "source_qualities": sup_qualities,
            "unresolved_gaps": gaps[:6],
            "has_falsifiable_next_step": bool(next_step),
            "confirmation_bias_risk": confirmation_bias_risk,
            "single_family_fragile": single_family_fragile,
            "circular_or_secondary_double_count": circular_double_count,
            "unreconciled_conflict": unreconciled_conflict,
        })

    if dangling_ids:
        warnings.append(f"dangling_evidence_ids: {dangling_ids[:10]}")

    return {
        "status": "ok" if not warnings else "warn",
        "summary": {
            "total_claims": len(rows),
            "evidence_indexed": len(ev_index),
            "one_sided_confirmation_bias_count": len(one_sided_claims),
            "single_family_fragile_count": len(single_family_claims),
            "circular_double_count_claims": len(circular_double_count_claims),
            "unreconciled_conflict_claims": len(unreconciled_conflict_claims),
            "gaps_without_next_step_claims": len(gaps_without_next_step_claims),
            "dangling_evidence_id_count": len(dangling_ids),
        },
        "matrix": rows,
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="Inquiry ledger or result.json path")
    parser.add_argument("--out", type=Path, default=None, help="Optional JSON output matrix report path")
    args = parser.parse_args(argv)
    data = json.loads(args.input.read_text(encoding="utf-8"))
    report = build_evidence_matrix(data if isinstance(data, dict) else {"claims": data})
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
