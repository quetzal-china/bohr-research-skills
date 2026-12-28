#!/usr/bin/env python3
"""Optional stdlib-only claim-premise-evidence & causal-overreach checker for argument-review.

Advisory exit 0: audits causal-vs-correlational phrasing, hedges, sample-size/control/
confounder cues, and claim-to-evidence linkage without altering case schemas.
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
CONFOUND_RE = re.compile(r"\b(?:confound\w*|control\s+group|randomiz\w*|placebo|ablation|sensitivity|limitation|bias|n\s*=\s*\d+)\b|混杂|对照|随机|局限|偏倚", re.IGNORECASE)


def check_arguments(text_or_claims: str | list[dict[str, Any]]) -> dict[str, Any]:
    warnings: list[str] = []
    if isinstance(text_or_claims, list):
        unlinked = []
        causal_unhedged = []
        missing_cite = []
        for idx, item in enumerate(text_or_claims):
            if not isinstance(item, dict):
                continue
            cid = str(item.get("id") or f"claim_{idx + 1}")
            claim_txt = str(item.get("claim") or item.get("text") or "")
            ev = item.get("evidence") or item.get("locator") or item.get("quote")
            if not ev:
                unlinked.append(cid)
            if CAUSAL_RE.search(claim_txt) and not HEDGE_RE.search(claim_txt):
                causal_unhedged.append({"id": cid, "snippet": claim_txt[:100]})
            if item.get("requires_citation") and not item.get("citations"):
                missing_cite.append(cid)
        if unlinked:
            warnings.append(f"unlinked_claims: {len(unlinked)} claim(s) lack explicit evidence/locator")
        if causal_unhedged:
            warnings.append(f"strong_causal_phrasing: {len(causal_unhedged)} claim(s) use causal language — verify identification design")
        if missing_cite:
            warnings.append(f"missing_citations: {len(missing_cite)} claim(s) flagged as requiring citation")
        return {
            "claim_count": len(text_or_claims),
            "unlinked_claims": unlinked[:30],
            "causal_unhedged": causal_unhedged[:20],
            "missing_citations": missing_cite[:20],
            "warnings": warnings,
        }

    # Plain-text manuscript scan
    causal_hits = [m.group(0) for m in CAUSAL_RE.finditer(text_or_claims)]
    hedge_hits = [m.group(0) for m in HEDGE_RE.finditer(text_or_claims)]
    confound_hits = [m.group(0) for m in CONFOUND_RE.finditer(text_or_claims)]
    if causal_hits and len(causal_hits) > len(hedge_hits):
        warnings.append(f"causal_exceeds_hedges: {len(causal_hits)} strong causal cue(s) vs {len(hedge_hits)} hedged cue(s) — check overclaim risk")
    if not confound_hits:
        warnings.append("no_control_or_confounder_discussion_detected: check methods/limitations for n, controls, or confounders")
    return {
        "causal_cue_count": len(causal_hits),
        "hedge_cue_count": len(hedge_hits),
        "control_confounder_cue_count": len(confound_hits),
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
