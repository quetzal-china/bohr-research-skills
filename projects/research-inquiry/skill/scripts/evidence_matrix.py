#!/usr/bin/env python3
"""Deterministic evidence-matrix builder, confirmation-bias & single-family fragility auditor for research-inquiry (stdlib-only)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


def build_evidence_matrix(data: dict[str, Any]) -> dict[str, Any]:
    # Build evidence lookup (id -> family/source/quality)
    ev_index: dict[str, dict[str, Any]] = {}
    for key in ("evidence", "sources", "documents", "records"):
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

        rows.append({
            "id": cid,
            "sub_question": sq[:120],
            "hypothesis_or_claim": hyp[:160],
            "supporting_count": len(sup),
            "contradicting_count": len(contra),
            "supporting_families": sup_families,
            "source_qualities": sup_qualities,
            "unresolved_gaps": gaps[:6],
            "confirmation_bias_risk": confirmation_bias_risk,
            "single_family_fragile": single_family_fragile,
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
