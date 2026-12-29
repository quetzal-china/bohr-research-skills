#!/usr/bin/env python3
"""Claim-to-authorized-document grounding checker for library-answers (stdlib-only).

Classifies each claim into:
- supported (source authorized & quote/numbers match)
- cross_doc_conflict (matched numbers/claims differ across >=2 authorized docs)
- acl_restricted (evidence lives only in restricted/denied docs)
- missing_evidence (no matching authorized source span found)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

NUM_RE = re.compile(r"[-−+]?\d+(?:\.\d+)?(?:e[-+]?\d+)?", re.IGNORECASE)
WS_RE = re.compile(r"\s+")


def _norm(s: str) -> str:
    return WS_RE.sub(" ", s.replace("\u2212", "-").replace("\u2019", "'")).strip().lower()


def verify_grounding(claims: list[dict[str, Any]], documents: list[dict[str, Any]]) -> dict[str, Any]:
    doc_by_id = {str(d.get("id") or d.get("doc_id") or f"doc_{i}"): d for i, d in enumerate(documents)}
    results: list[dict[str, Any]] = []
    counts = {"supported": 0, "cross_doc_conflict": 0, "acl_restricted": 0, "missing_evidence": 0}

    for idx, c in enumerate(claims):
        cid = str(c.get("id") or f"claim_{idx + 1}")
        quote = _norm(str(c.get("quote") or ""))
        nums = {n.replace("\u2212", "-") for n in NUM_RE.findall(str(c.get("text") or "") + " " + str(c.get("value") or ""))}
        cited_ids = [str(x) for x in (c.get("source_ids") or ([c["source_id"]] if c.get("source_id") else []))]

        auth_hits: list[str] = []
        restricted_hits: list[str] = []
        matched_vals_by_doc: dict[str, set[str]] = {}

        search_docs = [doc_by_id[i] for i in cited_ids if i in doc_by_id] if cited_ids else list(doc_by_id.values())
        for d in search_docs:
            did = str(d.get("id") or d.get("doc_id") or "")
            access = str(d.get("access") or "authorized").lower()
            text = _norm(str(d.get("text") or d.get("content") or ""))
            is_restricted = access in {"restricted", "denied", "private", "unauthorized", "blocked"}
            quote_ok = bool(quote and quote in text)
            doc_nums = set(NUM_RE.findall(text))
            num_overlap = nums & doc_nums if nums else set()
            if quote_ok or (nums and num_overlap):
                if is_restricted:
                    restricted_hits.append(did)
                else:
                    auth_hits.append(did)
                    matched_vals_by_doc[did] = num_overlap

        if len(auth_hits) >= 2 and c.get("conflict_flag"):
            status = "cross_doc_conflict"
        elif auth_hits and c.get("value") is not None:
            # Check if two distinct authorized docs cite conflicting values for the same claim key
            status = "cross_doc_conflict" if len({tuple(sorted(v)) for v in matched_vals_by_doc.values() if v}) >= 2 else "supported"
        elif auth_hits:
            status = "supported"
        elif restricted_hits:
            status = "acl_restricted"
        else:
            status = "missing_evidence"

        counts[status] += 1
        advisories: list[str] = []
        if status == "acl_restricted" and c.get("answer_contains_value", True):
            advisories.append("possible_acl_leak: withhold restricted snippet/value from public answer")
        if status == "missing_evidence" and not c.get("abstained"):
            advisories.append("should_abstain: no authorized evidence matched — mark insufficient_evidence")
        results.append({
            "id": cid,
            "status": status,
            "authorized_hits": sorted(set(auth_hits)),
            "restricted_hits": sorted(set(restricted_hits)),
            "quote_checked": bool(quote),
            "numeric_tokens_checked": sorted(nums)[:10],
            "advisories": advisories,
        })

    acl_leaks = sum(1 for r in results if any("acl_leak" in a for a in r["advisories"]))
    return {"claim_count": len(claims), "summary": counts, "potential_acl_leaks": acl_leaks, "results": results}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec_json", type=Path, help="JSON with {'claims': [...], 'documents': [...]}")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        spec = json.loads(args.spec_json.read_text(encoding="utf-8"))
        report = verify_grounding(spec.get("claims") or [], spec.get("documents") or [])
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
