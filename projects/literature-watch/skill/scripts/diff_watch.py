#!/usr/bin/env python3
"""Cross-snapshot delta & version-lineage tracker for literature-watch (stdlib-only).

Distinguishes:
- first_observed (old publication date, newly captured in current snapshot)
- newly_published (published within current watch window)
- preprint_to_published (version upgrade sharing canonical DOI/title lineage)
- retraction_or_erratum (status change / notice added)
- source_gap (failed/timed-out sources explicitly tracked)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


def _key(rec: dict[str, Any]) -> str:
    doi = str(rec.get("doi") or "").strip().lower()
    if doi:
        return f"doi:{doi}"
    title = str(rec.get("title") or "").strip().lower()
    return f"title:{title}" if title else f"id:{rec.get('id')}"


def diff_snapshots(baseline: dict[str, Any], current: dict[str, Any], window_start: str | None = None) -> dict[str, Any]:
    prev_recs = baseline.get("records") or []
    curr_recs = current.get("records") or []
    prev_map = {_key(r): r for r in prev_recs}

    buckets: dict[str, list[dict[str, Any]]] = {
        "retraction_or_erratum": [],
        "newly_published": [],
        "first_observed_backfill": [],
        "preprint_to_published": [],
        "metadata_updated": [],
        "unchanged": [],
    }

    for r in curr_recs:
        k = _key(r)
        rid = r.get("id") or k
        status = str(r.get("status") or "").lower()
        pub_date = str(r.get("pub_date") or r.get("date") or "")
        version_type = str(r.get("version_type") or "").lower()

        if k not in prev_map:
            if any(w in status for w in ("retract", "errat", "corrig", "withdraw")):
                buckets["retraction_or_erratum"].append({"id": rid, "key": k, "status": status})
            elif window_start and pub_date and pub_date < window_start:
                buckets["first_observed_backfill"].append({"id": rid, "key": k, "pub_date": pub_date})
            else:
                buckets["newly_published"].append({"id": rid, "key": k, "pub_date": pub_date})
        else:
            old = prev_map[k]
            old_status = str(old.get("status") or "").lower()
            old_vtype = str(old.get("version_type") or "").lower()
            if status != old_status and any(w in status for w in ("retract", "errat", "corrig", "withdraw")):
                buckets["retraction_or_erratum"].append({"id": rid, "key": k, "from": old_status, "to": status})
            elif old_vtype == "preprint" and version_type in {"published", "journal", "peer_reviewed"}:
                buckets["preprint_to_published"].append({"id": rid, "key": k, "from": old.get("id"), "to": rid})
            elif r.get("version") != old.get("version") or pub_date != str(old.get("pub_date") or old.get("date") or ""):
                buckets["metadata_updated"].append({"id": rid, "key": k})
            else:
                buckets["unchanged"].append({"id": rid, "key": k})

    source_gaps = [s for s in (current.get("source_statuses") or []) if str(s.get("status") or "").lower() not in {"ok", "success", "complete"}]

    return {
        "baseline_count": len(prev_recs),
        "current_count": len(curr_recs),
        "window_start": window_start,
        "summary": {k: len(v) for k, v in buckets.items()},
        "source_gaps": source_gaps,
        "buckets": buckets,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec_json", type=Path, help="JSON with {'baseline': {...}, 'current': {...}, 'window_start': 'YYYY-MM-DD'}")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        spec = json.loads(args.spec_json.read_text(encoding="utf-8"))
        report = diff_snapshots(spec.get("baseline") or {}, spec.get("current") or {}, spec.get("window_start"))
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
