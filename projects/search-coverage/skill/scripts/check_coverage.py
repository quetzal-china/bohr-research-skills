#!/usr/bin/env python3
"""Optional stdlib-only Boolean/recall/blind-spot auditor for search-coverage.

Advisory exit 0: checks query Boolean syntax, synonym/truncation/MeSH gaps,
date/language/database blind spots, and sensitivity estimators (M/N, [M/N, (M+U)/N]).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

BOOL_OP_RE = re.compile(r"\b(?:AND|OR|NOT)\b")
MESH_RE = re.compile(r"\[(?:MeSH|Mesh|MH|tiab|Title/Abstract)\]|MeSH|MH\s+\"", re.IGNORECASE)
TRUNC_RE = re.compile(r"[A-Za-z]{3,}\*")
LANG_LIMIT_RE = re.compile(r"\b(?:english\s+only|lang(?:uage)?\s*[:=]\s*eng?)\b", re.IGNORECASE)


def _paren_balanced(q: str) -> bool:
    depth = 0
    for ch in q:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


def check_coverage(spec: dict[str, Any]) -> dict[str, Any]:
    warnings: list[str] = []
    queries = spec.get("queries") or ([spec["query"]] if spec.get("query") else [])
    q_reports: list[dict[str, Any]] = []
    for idx, q in enumerate(queries):
        qstr = q.get("text") if isinstance(q, dict) else str(q)
        balanced = _paren_balanced(qstr)
        has_or = " OR " in qstr or bool(re.search(r"\bOR\b", qstr))
        has_and = bool(re.search(r"\bAND\b", qstr))
        has_not = bool(re.search(r"\bNOT\b", qstr))
        has_trunc = bool(TRUNC_RE.search(qstr))
        has_mesh = bool(MESH_RE.search(qstr))
        has_lang_restrict = bool(LANG_LIMIT_RE.search(qstr))
        if not balanced:
            warnings.append(f"query[{idx}]: unbalanced parentheses")
        if has_and and not has_or:
            warnings.append(f"query[{idx}]: AND without OR synonym group — high recall-miss risk")
        if has_not:
            warnings.append(f"query[{idx}]: NOT exclusion operator present — verify no relevant records pruned")
        if not has_trunc:
            warnings.append(f"query[{idx}]: no truncation/wildcard (*) detected — check morphological variants")
        if has_lang_restrict:
            warnings.append(f"query[{idx}]: language restriction detected — document non-English blind spot")
        q_reports.append({
            "index": idx,
            "balanced_parens": balanced,
            "bool_ops": BOOL_OP_RE.findall(qstr),
            "has_or_synonyms": has_or,
            "has_truncation": has_trunc,
            "has_controlled_vocab": has_mesh,
            "has_lang_restriction": has_lang_restrict,
        })

    # Database / date blind spots
    dbs = [str(x).strip() for x in (spec.get("databases") or []) if str(x).strip()]
    if dbs and len(dbs) < 2:
        warnings.append(f"single_database_blind_spot: only {dbs} searched — note cross-database coverage gap")
    if spec.get("date_start") or spec.get("date_end"):
        warnings.append(f"date_window_filter: [{spec.get('date_start')}, {spec.get('date_end')}] — verify missing-year records handled")

    # Sensitivity estimator from M, U, K, N
    sensitivity: dict[str, Any] = {}
    if all(k in spec for k in ("M", "N")) and int(spec["N"]) > 0:
        m = int(spec["M"])
        n = int(spec["N"])
        u = int(spec.get("U", 0))
        k = int(spec.get("K", n - m - u))
        conserved = (m + u + k) == n
        if not conserved:
            warnings.append(f"conservation_mismatch: M({m})+U({u})+K({k})={m+u+k} != N({n})")
        sensitivity = {
            "M": m, "U": u, "K": k, "N": n,
            "conserved": conserved,
            "primary_recall": round(m / n, 4),
            "primary_omission": round((n - m) / n, 4),
            "sensitivity_interval": [round(m / n, 4), round(min(n, m + u) / n, 4)],
            "conditional_resolved_recall": round(m / (n - u), 4) if (n - u) > 0 else None,
        }

    return {"query_count": len(q_reports), "queries": q_reports, "databases": dbs, "sensitivity": sensitivity, "warnings": warnings}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec_json", type=Path, help="JSON with queries, databases, date_start/end, optional M/U/K/N")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        spec = json.loads(args.spec_json.read_text(encoding="utf-8"))
        report = check_coverage(spec)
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
