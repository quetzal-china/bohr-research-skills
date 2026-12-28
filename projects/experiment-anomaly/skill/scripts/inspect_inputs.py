#!/usr/bin/env python3
"""Direct-input inspector for experiment-anomaly cases (stdlib-only, workbook-aware via zip XML)."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

MISSING_TOKENS = {"", "na", "n/a", "nan", "null", "none", "nd", "-", "--"}


def _sha256_16(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def _inspect_xlsx_sheets(path: Path) -> list[str]:
    try:
        with zipfile.ZipFile(path) as zf:
            if "xl/workbook.xml" not in zf.namelist():
                return []
            root = ET.fromstring(zf.read("xl/workbook.xml"))
            return [el.attrib["name"] for el in root.iter() if el.tag.endswith("}sheet") and el.attrib.get("name")]
    except Exception:
        return []


def inspect_dir(root: Path) -> dict[str, Any]:
    if not root.exists():
        raise FileNotFoundError(f"Input path does not exist: {root}")
    files_out: list[dict[str, Any]] = []
    warnings: list[str] = []
    case_summary: dict[str, Any] | None = None
    ext_counts: dict[str, int] = {}

    items = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
    base = root.parent if root.is_file() else root
    for p in items:
        if any(part in {"__pycache__", ".git"} for part in p.parts) or p.suffix.lower() in {".pyc", ".pyo"}:
            continue
        rel = p.relative_to(base).as_posix()
        ext = p.suffix.lower()
        ext_counts[ext] = ext_counts.get(ext, 0) + 1
        detail: dict[str, Any] = {"path": rel, "bytes": p.stat().st_size, "sha256_16": _sha256_16(p)}
        if ext in {".csv", ".tsv"}:
            delim = "\t" if ext == ".tsv" else ","
            txt = p.read_text(encoding="utf-8-sig", errors="replace")
            rows = list(csv.reader(txt.splitlines(), delimiter=delim))
            detail["kind"] = "table"
            detail["headers"] = [c.strip() for c in rows[0][:20]] if rows else []
            detail["row_count"] = max(0, len(rows) - 1)
            miss = sum(1 for r in rows[1:] for c in r if c.strip().lower() in MISSING_TOKENS)
            if miss:
                detail["missing_cells"] = miss
        elif ext == ".xlsx":
            sheets = _inspect_xlsx_sheets(p)
            detail["kind"] = "workbook"
            detail["sheets"] = sheets
            if len(sheets) > 1:
                warnings.append(f"{rel}: multi-sheet workbook ({len(sheets)} sheets) — inspect all relevant sheets, not only sheet 1")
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
            detail["kind"] = "text" if ext in {".md", ".txt", ".m", ".py"} else "other"
        files_out.append(detail)

    return {
        "input_root": str(root),
        "summary": {"total_files": len(files_out), "extension_counts": ext_counts},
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
