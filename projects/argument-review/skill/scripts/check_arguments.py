#!/usr/bin/env python3
"""Optional stdlib-only claim-premise-evidence, hidden-assumption, causal/subgroup-p-hacking, missing-control & severity-calibration checker for argument-review.

Advisory exit 0: audits causal-vs-correlational phrasing, unstated assumptions, subgroup p-hacking,
missing baseline/negative controls, quote-grounded severity calibration, and claim-to-evidence linkage.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

CAUSAL_RE = re.compile(r"\b(?:proves?|demonstrates?\s+that|causes?|drives?|induces?|establishes?\s+caus|leads?\s+to|guarantees?|confirms?\s+that)\b|证明了|导致|证实了", re.IGNORECASE)
HEDGE_RE = re.compile(r"\b(?:may|might|suggests?|consistent\s+with|associated\s+with|correlated|appears?\s+to|likely|potential(?:ly)?)\b|可能|提示|相关", re.IGNORECASE)
CONFOUND_RE = re.compile(r"\b(?:confound\w*|control\s+group|negative\s+control|baseline|randomiz\w*|placebo|ablation|sensitivity|limitation|bias|n\s*=\s*\d+)\b|混杂|对照|基线|随机|局限|偏倚", re.IGNORECASE)
OBSERVATIONAL_RE = re.compile(r"\b(?:observational|cross[- ]sectional|retrospective|correlational|cohort|association)\b|观察性|横断面|回顾性|相关", re.IGNORECASE)
SUBGROUP_RE = re.compile(r"\b(?:subgroup|post[- ]hoc|exploratory|marginally\s+significant|p\s*=\s*0\.0[45]\d*|subset)\b|亚组|事后|边缘显著", re.IGNORECASE)
MULTITEST_RE = re.compile(r"\b(?:bonferroni|fdr|benjamini|holm|multiple[- ]testing|adjusted\s+p|corrected\s+p|pre[- ]?registered)\b|多重比较|校正|预注册", re.IGNORECASE)
ASSUMPTION_LEAP_RE = re.compile(r"\b(?:therefore\s+generalizes|universally|always|never|all\s+patients|must\s+be|clearly\s+shows|obviously|necessarily)\b|必然推广|所有患者|显然|必然", re.IGNORECASE)
IMPROVEMENT_RE = re.compile(r"\b(?:improves?|outperforms?|reduces?|increases?|superior|faster|higher|lower)\b|提升|优于|降低|提高", re.IGNORECASE)


def check_arguments(text_or_claims: str | list[dict[str, Any]]) -> dict[str, Any]:
    warnings: list[str] = []
    if isinstance(text_or_claims, list):
        unlinked = []
        causal_unhedged = []
        missing_cite = []
        hidden_assumptions = []
        subgroup_phacking = []
        missing_controls = []
        uncalibrated_severity = []

        for idx, item in enumerate(text_or_claims):
            if not isinstance(item, dict):
                continue
            cid = str(item.get("id") or f"claim_{idx + 1}")
            claim_txt = str(item.get("claim") or item.get("text") or "")
            ev = item.get("evidence") or item.get("locator") or item.get("quote")
            ev_txt = str(ev or "")
            design_txt = str(item.get("design") or item.get("method") or "")
            combined = f"{claim_txt} {ev_txt} {design_txt}"

            if not ev:
                unlinked.append(cid)
            if CAUSAL_RE.search(claim_txt) and (not HEDGE_RE.search(claim_txt) or OBSERVATIONAL_RE.search(combined)):
                causal_unhedged.append({"id": cid, "snippet": claim_txt[:100]})
            if item.get("requires_citation") and not item.get("citations"):
                missing_cite.append(cid)
            if ASSUMPTION_LEAP_RE.search(claim_txt) and not (item.get("assumptions") or item.get("premises")):
                hidden_assumptions.append({"id": cid, "snippet": claim_txt[:100]})
            if SUBGROUP_RE.search(combined) and not MULTITEST_RE.search(combined):
                subgroup_phacking.append({"id": cid, "snippet": claim_txt[:100]})
            if IMPROVEMENT_RE.search(claim_txt) and not CONFOUND_RE.search(combined) and not item.get("control") and not item.get("baseline"):
                missing_controls.append(cid)

            sev = str(item.get("severity") or "").strip().lower()
            if sev in {"high", "critical", "major", "高"}:
                has_quote = bool(item.get("quote") or item.get("verbatim") or item.get("locator"))
                has_rationale = bool(item.get("severity_rationale") or item.get("impact") or item.get("reason"))
                if not has_quote or not has_rationale:
                    uncalibrated_severity.append(cid)

        if unlinked:
            warnings.append(f"unlinked_claims: {len(unlinked)} claim(s) lack explicit evidence/locator")
        if causal_unhedged:
            warnings.append(f"strong_causal_phrasing: {len(causal_unhedged)} claim(s) use causal language — verify identification design")
        if missing_cite:
            warnings.append(f"missing_citations: {len(missing_cite)} claim(s) flagged as requiring citation")
        if hidden_assumptions:
            warnings.append(f"hidden_unstated_assumptions: {len(hidden_assumptions)} claim(s) make universal/generalization leaps without stated premises")
        if subgroup_phacking:
            warnings.append(f"subgroup_phacking_risk: {len(subgroup_phacking)} subgroup/post-hoc claim(s) lack multiple-testing correction or pre-registration")
        if missing_controls:
            warnings.append(f"missing_baseline_or_control: {len(missing_controls)} comparative/effect claim(s) lack negative-control or baseline reference")
        if uncalibrated_severity:
            warnings.append(f"uncalibrated_high_severity: {len(uncalibrated_severity)} high-severity finding(s) lack verbatim quote/locator or severity rationale")

        return {
            "claim_count": len(text_or_claims),
            "unlinked_claims": unlinked[:30],
            "causal_unhedged": causal_unhedged[:20],
            "missing_citations": missing_cite[:20],
            "hidden_assumptions": hidden_assumptions[:20],
            "subgroup_phacking_risks": subgroup_phacking[:20],
            "missing_controls": missing_controls[:20],
            "uncalibrated_severity": uncalibrated_severity[:20],
            "warnings": warnings,
        }

    # Plain-text manuscript scan
    causal_hits = [m.group(0) for m in CAUSAL_RE.finditer(text_or_claims)]
    hedge_hits = [m.group(0) for m in HEDGE_RE.finditer(text_or_claims)]
    confound_hits = [m.group(0) for m in CONFOUND_RE.finditer(text_or_claims)]
    obs_hits = [m.group(0) for m in OBSERVATIONAL_RE.finditer(text_or_claims)]
    subgroup_hits = [m.group(0) for m in SUBGROUP_RE.finditer(text_or_claims)]
    multitest_hits = [m.group(0) for m in MULTITEST_RE.finditer(text_or_claims)]
    if causal_hits and (len(causal_hits) > len(hedge_hits) or obs_hits):
        warnings.append(f"causal_exceeds_hedges: {len(causal_hits)} strong causal cue(s) vs {len(hedge_hits)} hedged cue(s) — check overclaim risk")
    if subgroup_hits and not multitest_hits:
        warnings.append(f"subgroup_phacking_risk: {len(subgroup_hits)} subgroup/post-hoc cue(s) with zero multiple-testing correction mention")
    if not confound_hits:
        warnings.append("no_control_or_confounder_discussion_detected: check methods/limitations for n, controls, or confounders")
    return {
        "causal_cue_count": len(causal_hits),
        "hedge_cue_count": len(hedge_hits),
        "control_confounder_cue_count": len(confound_hits),
        "subgroup_cue_count": len(subgroup_hits),
        "multitest_cue_count": len(multitest_hits),
        "sample_causal_cues": sorted(set(causal_hits))[:10],
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_path", type=Path, help="JSON claims list/object or plain text/markdown file")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        raw_txt = args.input_path.read_text(encoding="utf-8", errors="replace")
        if args.input_path.suffix.lower() == ".json":
            obj = json.loads(raw_txt)
            payload = obj.get("claims") if isinstance(obj, dict) and isinstance(obj.get("claims"), list) else obj
            report = check_arguments(payload if isinstance(payload, list) else raw_txt)
        else:
            report = check_arguments(raw_txt)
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
