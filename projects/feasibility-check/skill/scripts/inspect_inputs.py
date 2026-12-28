#!/usr/bin/env python3
"""Direct-input inspector for feasibility-check cases (stdlib-only)."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

CONSTRAINT_RE = re.compile(r"\b(?:budget|cost|price|slot|booking|deadline|window|timeout|approval|license|tolerance|limit|max|min|¥|\$|EUR|USD|RMB)\b", re.IGNORECASE)
VERSION_RE = re.compile(r"\b(?:v\d+(?:\.\d+)?|plan[-_ ]?[A-C1-3]|version\s+\d+)\b", re.IGNORECASE)


def _sha256_16(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def inspect_dir(root: Path) -> dict[str, Any]:
    if not root.exists():
        raise FileNotFoundError(f"Input path does not exist: {root}")
    files_out: list[dict[str, Any]] = []
    warnings: list[str] = []
    case_summary: dict[str, Any] | None = None
    versions_seen: set[str] = set()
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
            vs = sorted({m.group(0) for m in VERSION_RE.finditer(txt)})[:15]
            versions_seen.update(vs)
            detail.update({
                "kind": "json" if ext == ".json" else "text",
                "chars": len(txt),
                "versions_mentioned": vs,
                "constraint_hits": len(CONSTRAINT_RE.findall(txt)),
            })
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
            detail["kind"] = "other"
        files_out.append(detail)
    return {
        "input_root": str(root),
        "summary": {"total_files": len(files_out), "versions_mentioned": sorted(versions_seen)[:20]},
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
