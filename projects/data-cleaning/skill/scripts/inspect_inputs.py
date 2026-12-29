#!/usr/bin/env python3
"""Direct-input inspector for research data-cleaning cases (stdlib-only)."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

MISSING_TOKENS = {"", "na", "n/a", "nan", "null", "none", "nd", "n.d.", "-", "--"}
CENSOR_RE = re.compile(r"^\s*[<>≤≥]=?\s*\d")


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
    items = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
    base = root.parent if root.is_file() else root
    for p in items:
        if any(part in {"__pycache__", ".git"} for part in p.parts) or p.suffix.lower() in {".pyc", ".pyo"}:
            continue
        rel = p.relative_to(base).as_posix()
        ext = p.suffix.lower()
        detail: dict[str, Any] = {"path": rel, "bytes": p.stat().st_size, "sha256_16": _sha256_16(p)}
        if ext in {".csv", ".tsv"}:
            delim = "\t" if ext == ".tsv" else ","
            rows = list(csv.reader(p.read_text(encoding="utf-8-sig", errors="replace").splitlines(), delimiter=delim))
            headers = [c.strip() for c in rows[0]] if rows else []
            data = rows[1:]
            censored = sum(1 for r in data for c in r if CENSOR_RE.match(c))
            missing = sum(1 for r in data for c in r if c.strip().lower() in MISSING_TOKENS)
            exact_dups = len(data) - len({tuple(r) for r in data})
            detail.update({"kind": "table", "row_count": len(data), "headers": headers[:30], "missing_cells": missing, "censored_cells": censored, "exact_duplicate_rows": exact_dups})
            if censored:
                warnings.append(f"{rel}: {censored} censored/LOD value(s) detected — preserve operator and limit, never coerce to 0")
            if exact_dups:
                warnings.append(f"{rel}: {exact_dups} exact duplicate row(s) detected")
        elif ext == ".xlsx":
            sheets = []
            try:
                with zipfile.ZipFile(p) as zf:
                    if "xl/workbook.xml" in zf.namelist():
                        xr = ET.fromstring(zf.read("xl/workbook.xml"))
                        sheets = [el.attrib["name"] for el in xr.iter() if el.tag.endswith("}sheet") and el.attrib.get("name")]
            except Exception:
                pass
            detail.update({"kind": "workbook", "sheets": sheets})
        elif ext == ".json":
            detail["kind"] = "json"
            try:
                obj = json.loads(p.read_text(encoding="utf-8", errors="replace"))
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
            detail["kind"] = "sqlite" if ext in {".db", ".sqlite", ".sqlite3"} else ("text" if ext in {".md", ".txt", ".yaml", ".yml"} else "other")
            if detail["kind"] == "sqlite":
                warnings.append(f"{rel}: SQLite database present — open read-only and log schema/query")
        files_out.append(detail)
    return {
        "input_root": str(root),
        "summary": {"total_files": len(files_out), "table_count": sum(1 for f in files_out if f["kind"] == "table")},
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
