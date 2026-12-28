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
import datetime as dt
import json
import re
import sys
from pathlib import Path
from typing import Any


def _norm_title(title: Any) -> str:
    return " ".join(re.findall(r"[^\W_]+", str(title or "").casefold()))


def _parse_utc_date(raw: str) -> tuple[str, bool]:
    """Normalize ISO timestamp with optional TZ offset to UTC YYYY-MM-DD; return (utc_date, tz_shifted)."""
    s = str(raw or "").strip()
    if not s:
        return "", False
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return s, False
    try:
        iso = s[:-1] + "+00:00" if s.endswith("Z") else s
        parsed = dt.datetime.fromisoformat(iso)
        if parsed.tzinfo is not None:
            utc_d = parsed.astimezone(dt.timezone.utc).date().isoformat()
            local_d = parsed.date().isoformat()
            return utc_d, utc_d != local_d
        return parsed.date().isoformat(), False
    except ValueError:
        return s[:10], False


def _key(rec: dict[str, Any]) -> str:
    doi = str(rec.get("doi") or "").strip().lower()
    if doi:
        return f"doi:{doi}"
    title = _norm_title(rec.get("title"))
    return f"title:{title}" if title else f"id:{rec.get('id')}"


def diff_snapshots(
    baseline: dict[str, Any],
    current: dict[str, Any],
    window_start: str | None = None,
    window_end: str | None = None,
) -> dict[str, Any]:
    prev_recs = baseline.get("records") or []
    curr_recs = current.get("records") or []
    prev_map = {_key(r): r for r in prev_recs}
    prev_by_title = {_norm_title(r.get("title")): r for r in prev_recs if _norm_title(r.get("title"))}
    prev_by_doi = {str(r.get("doi") or "").strip().lower(): r for r in prev_recs if str(r.get("doi") or "").strip()}
    prev_by_arxiv = {
        re.sub(r"v\d+$", "", str(r.get("arxiv_id") or "").strip().lower()): r
        for r in prev_recs if str(r.get("arxiv_id") or "").strip()
    }

    win_start_utc, _ = _parse_utc_date(window_start or "")
    win_end_utc, _ = _parse_utc_date(window_end or "")

    buckets: dict[str, list[dict[str, Any]]] = {
        "retraction_or_erratum": [],
        "newly_published": [],
        "first_observed_backfill": [],
        "preprint_to_published": [],
        "metadata_updated": [],
        "unchanged": [],
    }
    boundary_cutoff_alerts: list[dict[str, Any]] = []

    for r in curr_recs:
        k = _key(r)
        rid = r.get("id") or k
        status = str(r.get("status") or "").lower()
        raw_date = str(r.get("pub_date") or r.get("date") or "")
        pub_date, tz_shifted = _parse_utc_date(raw_date)
        version_type = str(r.get("version_type") or "").lower()

        if tz_shifted or (win_start_utc and pub_date == win_start_utc) or (win_end_utc and pub_date == win_end_utc):
            boundary_cutoff_alerts.append({
                "id": rid, "raw_date": raw_date, "utc_date": pub_date,
                "tz_day_shifted": tz_shifted, "window_start": win_start_utc or None, "window_end": win_end_utc or None,
            })

        # Match baseline by exact key OR preprint-to-journal lineage (preprint_doi / arxiv_id / normalized title)
        old = prev_map.get(k)
        lineage_basis = None
        if old is None:
            p_doi = str(r.get("preprint_doi") or r.get("related_doi") or "").strip().lower()
            ax_base = re.sub(r"v\d+$", "", str(r.get("arxiv_id") or "").strip().lower())
            nt = _norm_title(r.get("title"))
            if p_doi and p_doi in prev_by_doi:
                old, lineage_basis = prev_by_doi[p_doi], "preprint_doi"
            elif ax_base and ax_base in prev_by_arxiv:
                old, lineage_basis = prev_by_arxiv[ax_base], "arxiv_base"
            elif nt and nt in prev_by_title and str(prev_by_title[nt].get("version_type") or "").lower() == "preprint":
                old, lineage_basis = prev_by_title[nt], "normalized_title"

        if old is None:
            if any(w in status for w in ("retract", "errat", "corrig", "withdraw")):
                buckets["retraction_or_erratum"].append({"id": rid, "key": k, "status": status})
            elif win_start_utc and pub_date and pub_date < win_start_utc:
                buckets["first_observed_backfill"].append({"id": rid, "key": k, "pub_date": pub_date})
            else:
                buckets["newly_published"].append({"id": rid, "key": k, "pub_date": pub_date})
        else:
            old_status = str(old.get("status") or "").lower()
            old_vtype = str(old.get("version_type") or "").lower()
            if status != old_status and any(w in status for w in ("retract", "errat", "corrig", "withdraw")):
                buckets["retraction_or_erratum"].append({"id": rid, "key": k, "from": old_status, "to": status})
            elif old_vtype == "preprint" and version_type in {"published", "journal", "peer_reviewed"}:
                entry = {"id": rid, "key": k, "from": old.get("id"), "to": rid}
                if lineage_basis:
                    entry["lineage_basis"] = lineage_basis
                buckets["preprint_to_published"].append(entry)
            elif r.get("version") != old.get("version") or pub_date != _parse_utc_date(str(old.get("pub_date") or old.get("date") or ""))[0]:
                buckets["metadata_updated"].append({"id": rid, "key": k})
            else:
                buckets["unchanged"].append({"id": rid, "key": k})

    source_gaps = []
    for s in (current.get("source_statuses") or []):
        if not isinstance(s, dict):
            continue
        st = str(s.get("status") or "").lower()
        rep_tot = s.get("reported_total")
        obs_rows = s.get("observed_rows")
        is_trunc = isinstance(rep_tot, int) and isinstance(obs_rows, int) and rep_tot > obs_rows
        if st not in {"ok", "success", "complete"} or is_trunc:
            gap = dict(s)
            if is_trunc:
                gap["truncated_feed"] = True
            source_gaps.append(gap)

    return {
        "baseline_count": len(prev_recs),
        "current_count": len(curr_recs),
        "window_start": window_start,
        "window_end": window_end,
        "summary": {k: len(v) for k, v in buckets.items()},
        "boundary_cutoff_alerts": boundary_cutoff_alerts,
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
