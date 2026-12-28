#!/usr/bin/env python3
"""Optional stdlib-only PRISMA-2020 flow-count conservation & RoB/GRADE checker.

Advisory exit 0: verifies identified - duplicates = screened, screened - excluded = assessed,
assessed - fulltext_excluded = included, exclusion-reason tallies, and RoB/GRADE consistency.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


def verify_prisma(spec: dict[str, Any]) -> dict[str, Any]:
    warnings: list[str] = []
    checks: list[dict[str, Any]] = []

    def eq(name: str, lhs: int, rhs: int, expr: str) -> None:
        ok = lhs == rhs
        checks.append({"check": name, "expr": expr, "lhs": lhs, "rhs": rhs, "ok": ok})
        if not ok:
            warnings.append(f"prisma_mismatch_{name}: {expr} ({lhs} != {rhs})")

    ident = spec.get("identified")
    dups = spec.get("duplicates_removed", 0)
    other_rm = spec.get("removed_before_screening", 0)
    screened = spec.get("screened")
    ti_excl = spec.get("title_abstract_excluded", 0)
    assessed = spec.get("assessed_fulltext")
    not_ret = spec.get("not_retrieved", 0)
    ft_excl = spec.get("fulltext_excluded", 0)
    pending = spec.get("pending", 0)
    included = spec.get("included_reports", spec.get("included"))
    studies = spec.get("included_studies")

    if ident is not None and screened is not None:
        eq("identified_to_screened", int(ident) - int(dups) - int(other_rm), int(screened), "identified - duplicates - other_removed == screened")
    if screened is not None and assessed is not None:
        eq("screened_to_assessed", int(screened) - int(ti_excl) - int(not_ret), int(assessed), "screened - ti_ab_excluded - not_retrieved == assessed")
    if assessed is not None and included is not None:
        eq("assessed_to_included", int(assessed) - int(ft_excl) - int(pending), int(included), "assessed - fulltext_excluded - pending == included")
    if studies is not None and included is not None and int(studies) > int(included):
        warnings.append(f"studies_exceed_reports: included_studies({studies}) > included_reports({included})")
    if int(pending) > 0 and str(spec.get("status", "")).lower() in {"complete", "completed", "ok", "success"}:
        warnings.append(f"pending_but_complete: pending={pending} > 0 requires status='partial'")

    # Exclusion reason tally
    reasons = spec.get("fulltext_exclusion_reasons")
    reason_sum = None
    if isinstance(reasons, dict):
        reason_sum = sum(int(v) for v in reasons.values())
        eq("exclusion_reason_tally", reason_sum, int(ft_excl), "sum(fulltext_exclusion_reasons) == fulltext_excluded")

    # RoB / GRADE advisory consistency
    rob_rows = spec.get("rob_assessments")
    if isinstance(rob_rows, list) and rob_rows:
        high_rob = sum(1 for r in rob_rows if isinstance(r, dict) and str(r.get("overall", "")).lower() in {"high", "critical", "serious"})
        grade = str(spec.get("grade_certainty") or "").lower()
        if high_rob >= len(rob_rows) / 2 and grade == "high":
            warnings.append(f"grade_vs_rob_tension: {high_rob}/{len(rob_rows)} studies rated high/serious RoB yet GRADE certainty='high'")

    return {
        "checks": checks,
        "all_conserved": all(c["ok"] for c in checks) if checks else None,
        "exclusion_reason_sum": reason_sum,
        "pending_count": int(pending),
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec_json", type=Path, help="JSON with PRISMA flow counts and optional rob_assessments / grade_certainty")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        spec = json.loads(args.spec_json.read_text(encoding="utf-8"))
        report = verify_prisma(spec)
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
