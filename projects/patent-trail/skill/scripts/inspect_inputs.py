#!/usr/bin/env python3
"""Direct-input inspector for patent-trail cases: patent IDs, CPC/IPC subclasses, NPL bridges, claims & prior-art cutoff timeline (stdlib-only)."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

PATENT_NO_RE = re.compile(r"\b(?:US|WO|EP|CN|JP|KR|GB|DE)[-\s]?\d{4,12}(?:[-\s]?[A-Z]\d?)?\b")
IPC_RE = re.compile(r"\b([A-H]\d{2}[A-Z])\s*\d{1,4}/\d{2,4}\b")
DOI_RE = re.compile(r"\b10\.\d{4,9}/[^\s\"'<>),;]+", re.IGNORECASE)
NPL_CUE_RE = re.compile(r"\b(?:arXiv:\s*\d{4}\.\d{4,5}|PMID:\s*\d+|IEEE\s+Trans\.|Nature\s+\d+|Science\s+\d+|Proc\.\s+Natl\.|J\.\s+Am\.\s+Chem\.)\b", re.IGNORECASE)
CLAIM_HEAD_RE = re.compile(r"(?m)^\s*(?:Claim\s+)?(\d{1,3})\.\s+(.+?)(?=\n\s*(?:Claim\s+)?\d{1,3}\.\s+|\Z)", re.S)
DEP_REF_RE = re.compile(r"\b(?:of|according to|as in|as claimed in|as recited in)\s+claims?\s+(\d{1,3}(?:\s*(?:,|or|to|-)\s*\d{1,3})*)", re.IGNORECASE)
DATE_EVENT_RE = re.compile(
    r"(priority|filing|filed|publication|published|grant|granted|prior[\s_-]*art)\s*(?:date)?\s*[:=]?\s*(\d{4}-\d{2}-\d{2}|\d{4}/\d{2}/\d{2})",
    re.IGNORECASE,
)


def _sha256_16(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def _extract_claims_breakdown(txt: str) -> dict[str, Any]:
    independent: list[dict[str, Any]] = []
    dependent: list[dict[str, Any]] = []
    for m in CLAIM_HEAD_RE.finditer(txt):
        cnum = int(m.group(1))
        body = re.sub(r"\s+", " ", m.group(2)).strip()
        if len(body) < 15 or cnum > 100:
            continue
        dep_m = DEP_REF_RE.search(body[:200])
        features = [seg.strip() for seg in re.split(r";|\band\b(?=\s+(?:a|an|the|wherein|comprising))", body) if len(seg.strip()) >= 8][:6]
        if dep_m:
            dependent.append({"claim": cnum, "depends_on": dep_m.group(1), "feature_count": len(features), "preview": body[:100]})
        elif any(tok in body.lower()[:220] for tok in ("comprising", "method", "system", "apparatus", "device", "composition", "process")):
            independent.append({"claim": cnum, "feature_count": len(features), "preview": body[:100]})
    return {"independent_claims": independent[:20], "dependent_claims": dependent[:30]}


def _extract_timeline_events(txt: str, rel: str, pats: list[str]) -> list[dict[str, str]]:
    events: list[dict[str, str]] = []
    primary_pat = pats[0] if pats else rel
    for m in DATE_EVENT_RE.finditer(txt):
        kind = re.sub(r"[\s_-]+", "_", m.group(1).lower())
        dt = m.group(2).replace("/", "-")
        events.append({"date": dt, "event": kind, "patent_or_file": primary_pat, "source": rel})
    return events


def inspect_dir(root: Path) -> dict[str, Any]:
    if not root.exists():
        raise FileNotFoundError(f"Input path does not exist: {root}")
    files_out: list[dict[str, Any]] = []
    warnings: list[str] = []
    all_patents: set[str] = set()
    all_ipc: set[str] = set()
    all_subclasses: set[str] = set()
    all_dois: set[str] = set()
    all_npl: set[str] = set()
    timeline: list[dict[str, str]] = []
    total_indep = 0
    total_dep = 0
    case_summary: dict[str, Any] | None = None

    items = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
    base = root.parent if root.is_file() else root
    for p in items:
        if any(part in {"__pycache__", ".git"} for part in p.parts) or p.suffix.lower() in {".pyc", ".pyo"}:
            continue
        rel = p.relative_to(base).as_posix()
        ext = p.suffix.lower()
        detail: dict[str, Any] = {"path": rel, "bytes": p.stat().st_size, "sha256_16": _sha256_16(p)}
        if ext in {".json", ".md", ".txt", ".csv", ".tsv", ".yaml", ".yml"}:
            txt = p.read_text(encoding="utf-8", errors="replace")
            pats = sorted(set(PATENT_NO_RE.findall(txt)))[:30]
            ipcs = sorted({m.group(0) for m in IPC_RE.finditer(txt)})[:20]
            subclasses = sorted({m.group(1) for m in IPC_RE.finditer(txt)})[:20]
            dois = sorted({d.rstrip(".,;:") for d in DOI_RE.findall(txt)})[:20]
            npl_cues = sorted(set(NPL_CUE_RE.findall(txt)))[:15]
            all_patents.update(pats)
            all_ipc.update(ipcs)
            all_subclasses.update(subclasses)
            all_dois.update(dois)
            all_npl.update(dois)
            all_npl.update(npl_cues)
            detail.update({
                "kind": "json" if ext == ".json" else "text",
                "patent_ids": pats,
                "ipc_codes": ipcs,
                "cpc_ipc_subclasses": subclasses,
                "dois": dois,
                "npl_cues": npl_cues,
            })
            if p.name != "case.json":
                cb = _extract_claims_breakdown(txt)
                if cb["independent_claims"] or cb["dependent_claims"]:
                    detail["claims_breakdown"] = cb
                    total_indep += len(cb["independent_claims"])
                    total_dep += len(cb["dependent_claims"])
                timeline.extend(_extract_timeline_events(txt, rel, pats))
            if ext == ".json":
                try:
                    obj = json.loads(txt)
                    if isinstance(obj, dict) and p.name == "case.json" and "case_id" in obj:
                        oc = obj.get("output_contract")
                        case_summary = {
                            "path": rel,
                            "case_id": obj.get("case_id"),
                            "output_contract_keys": (
                                sorted(oc.keys()) if isinstance(oc, dict) else list(oc) if isinstance(oc, list) else type(oc).__name__
                            ),
                        }
                except Exception as exc:
                    detail["json_error"] = str(exc)
        else:
            detail["kind"] = "pdf" if ext == ".pdf" else "other"
            if ext == ".pdf":
                warnings.append(f"{rel}: PDF facsimile present — check page images/OCR boundaries and exact claim numbering")
        files_out.append(detail)

    timeline.sort(key=lambda e: (e["date"], e["event"]))
    # Prior-art cutoff check: compare earliest priority/filing date against cited/prior_art or other-file publication dates
    cutoff_events = [e for e in timeline if e["event"] in {"priority", "filing", "filed"}]
    earliest_cutoff = cutoff_events[0]["date"] if cutoff_events else None
    cutoff_source = cutoff_events[0]["source"] if cutoff_events else None
    post_filing_candidates: list[dict[str, str]] = []
    if earliest_cutoff:
        for e in timeline:
            if e["date"] > earliest_cutoff and (
                e["event"] == "prior_art"
                or (e["event"] in {"publication", "published"} and e["source"] != cutoff_source)
            ):
                post_filing_candidates.append(e)
        if post_filing_candidates:
            warnings.append(
                f"potential_post_filing_dates: {len(post_filing_candidates)} reference date(s) occur after earliest priority/filing cutoff {earliest_cutoff} — verify prior-art eligibility before citing"
            )

    return {
        "input_root": str(root),
        "summary": {
            "total_files": len(files_out),
            "pdf_count": sum(1 for f in files_out if f["kind"] == "pdf"),
            "patent_ids_seen": sorted(all_patents)[:40],
            "ipc_codes_seen": sorted(all_ipc)[:20],
            "cpc_ipc_subclasses": sorted(all_subclasses)[:20],
            "dois_seen": sorted(all_dois)[:20],
            "npl_bridge_count": len(all_npl),
            "npl_references_seen": sorted(all_npl)[:20],
            "independent_claims_found": total_indep,
            "dependent_claims_found": total_dep,
            "timeline_events_found": len(timeline),
            "earliest_priority_or_filing_date": earliest_cutoff,
            "potential_post_filing_count": len(post_filing_candidates),
        },
        "priority_and_family_timeline": timeline[:40],
        "post_filing_date_candidates": post_filing_candidates[:15],
        "case": case_summary,
        "warnings": warnings,
        "files": files_out,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_dir", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    try:
        report = inspect_dir(args.input_dir)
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
