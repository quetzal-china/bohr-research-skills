#!/usr/bin/env python3
"""Direct-input inspector for feasibility-check cases (stdlib-first, optional PyMuPDF)."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

CONSTRAINT_RE = re.compile(r"\b(?:budget|cost|price|slot|booking|deadline|window|timeout|approval|license|tolerance|limit|max|min|stock|lead\s*time|¥|\$|EUR|USD|RMB)\b", re.IGNORECASE)
VERSION_RE = re.compile(r"\b(?:v\d+(?:\.\d+)?|plan[-_ ]?[A-C1-3]|version\s+\d+|candidate[-_ ]?[A-C1-3])\b", re.IGNORECASE)
MISSING_QUOTE_RE = re.compile(r"\b(?:quote\s+pending|price\s+tbd|cost\s+unknown|no\s+quote|unpriced|tbd\s*price|to\s+be\s+quoted)\b|(?:待报价|缺报价|未报价|询价中)", re.IGNORECASE)
PENDING_APPROVAL_RE = re.compile(r"\b(?:approval\s+pending|pending\s+approval|not\s+yet\s+approved|irb\s+pending|ethics\s+pending|permit\s+required|awaiting\s+sign[- ]?off)\b|(?:待审批|未获批|审批中|需伦理审查)", re.IGNORECASE)
EXCLUSIVE_RES_RE = re.compile(r"\b(?:exclusive|shared\s+instrument|booking\s+window|time\s+slot|single\s+node|one\s+at\s+a\s+time|slot\s*\d+|collision)\b|(?:互斥|独占|预约窗口|机时)", re.IGNORECASE)
NUM_CONSTRAINT_RE = re.compile(r"(?:\$|¥|USD|RMB|EUR)\s*\d|\b\d+(?:\.\d+)?\s*(?:h|hr|hrs|hours?|days?|weeks?|min|mins|GB|TB|GPU|mL|mg|kg|%|USD|RMB|EUR)\b", re.IGNORECASE)


def _sha256_16(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def _read_pdf_text(path: Path, max_pages: int = 20) -> str:
    try:
        import fitz  # type: ignore

        with fitz.open(str(path)) as doc:
            if doc.is_encrypted:
                return ""
            return "\n".join((doc[i].get_text("text") or "") for i in range(min(len(doc), max_pages)))
    except Exception:
        return ""


def _extract_cues(txt: str, rel: str) -> dict[str, Any]:
    lines = [ln.strip() for ln in txt.splitlines() if ln.strip()]
    mq = [ln[:140] for ln in lines if MISSING_QUOTE_RE.search(ln)][:5]
    pa = [ln[:140] for ln in lines if PENDING_APPROVAL_RE.search(ln)][:5]
    er = [ln[:140] for ln in lines if EXCLUSIVE_RES_RE.search(ln)][:5]
    nc = [ln[:140] for ln in lines if CONSTRAINT_RE.search(ln) and NUM_CONSTRAINT_RE.search(ln)][:8]
    return {
        "source": rel,
        "missing_quote_cues": mq,
        "pending_approval_cues": pa,
        "exclusive_resource_cues": er,
        "numeric_constraint_lines": nc,
    }


def inspect_dir(root: Path) -> dict[str, Any]:
    if not root.exists():
        raise FileNotFoundError(f"Input path does not exist: {root}")
    files_out: list[dict[str, Any]] = []
    warnings: list[str] = []
    case_summary: dict[str, Any] | None = None
    versions_seen: set[str] = set()
    missing_quote_hits: list[dict[str, str]] = []
    pending_approval_hits: list[dict[str, str]] = []
    exclusive_resource_hits: list[dict[str, str]] = []
    numeric_constraints: list[dict[str, str]] = []

    items = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
    base = root.parent if root.is_file() else root
    for p in items:
        if any(part in {"__pycache__", ".git"} for part in p.parts) or p.suffix.lower() in {".pyc", ".pyo"}:
            continue
        rel = p.relative_to(base).as_posix()
        ext = p.suffix.lower()
        detail: dict[str, Any] = {"path": rel, "bytes": p.stat().st_size, "sha256_16": _sha256_16(p)}
        txt = ""
        if ext in {".json", ".md", ".txt", ".csv", ".tsv", ".yaml", ".yml"}:
            txt = p.read_text(encoding="utf-8", errors="replace")
            detail["kind"] = "json" if ext == ".json" else "text"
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
        elif ext == ".pdf":
            detail["kind"] = "pdf"
            txt = _read_pdf_text(p)
        else:
            detail["kind"] = "other"

        if txt:
            vs = sorted({m.group(0) for m in VERSION_RE.finditer(txt)})[:15]
            versions_seen.update(vs)
            cues = _extract_cues(txt, rel)
            detail.update({
                "chars": len(txt),
                "versions_mentioned": vs,
                "constraint_hits": len(CONSTRAINT_RE.findall(txt)),
                "missing_quote_cues": cues["missing_quote_cues"],
                "pending_approval_cues": cues["pending_approval_cues"],
            })
            for ln in cues["missing_quote_cues"]:
                missing_quote_hits.append({"source": rel, "line": ln})
            for ln in cues["pending_approval_cues"]:
                pending_approval_hits.append({"source": rel, "line": ln})
            for ln in cues["exclusive_resource_cues"]:
                exclusive_resource_hits.append({"source": rel, "line": ln})
            for ln in cues["numeric_constraint_lines"]:
                numeric_constraints.append({"source": rel, "line": ln})
        files_out.append(detail)

    if missing_quote_hits:
        warnings.append(f"missing_quote_cues_detected: {len(missing_quote_hits)} line(s) — never treat missing price quotes as 0")
    if pending_approval_hits:
        warnings.append(f"pending_approval_cues_detected: {len(pending_approval_hits)} line(s) — keep unconfirmed approvals as pending")
    if exclusive_resource_hits:
        warnings.append(f"exclusive_resource_cues_detected: {len(exclusive_resource_hits)} line(s) — verify actual booking interval packing, not just duration sum")

    return {
        "input_root": str(root),
        "summary": {
            "total_files": len(files_out),
            "versions_mentioned": sorted(versions_seen)[:20],
            "missing_quote_count": len(missing_quote_hits),
            "pending_approval_count": len(pending_approval_hits),
            "exclusive_resource_cues_count": len(exclusive_resource_hits),
        },
        "missing_quote_cues": missing_quote_hits[:15],
        "pending_approval_cues": pending_approval_hits[:15],
        "exclusive_resource_cues": exclusive_resource_hits[:15],
        "numeric_constraint_lines": numeric_constraints[:25],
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
