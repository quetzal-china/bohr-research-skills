#!/usr/bin/env python3
"""Direct-input inspector for manuscript-evidence cases (stdlib-first)."""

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

DOI_RE = re.compile(r"\b10\.\d{4,9}/[^\s\"'<>),;]+", re.IGNORECASE)
NUM_UNIT_RE = re.compile(
    r"(?<![\w.])[-−+]?\d+(?:,\d{3})*(?:\.\d+)?\s*(?:%|ppb|ppm|ppt|km/s|m/s|mg/L|µg/mL|ug/mL|mV|V|mM|µM|nM|nm|µm|mm|cm|m|kg|g|mg|s|ms|min|h|K|°C)\b"
)
HEADING_RE = re.compile(r"^(#{1,4})\s+(.+)$", re.MULTILINE)
PLACEHOLDER_RE = re.compile(r"\b(?:TODO|TBD|FIXME|XXX)\b|\{\{[^}]+\}\}|\[(?:插入|待补|TBD|TODO)\]", re.IGNORECASE)
STAT_RE = re.compile(r"\b(?:n\s*=\s*\d+|df\s*=\s*\d+|p\s*[<=>]\s*0?\.\d+|95%\s*CI|SD|SEM|SE|IQR)\b", re.IGNORECASE)


def _sha256_16(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def inspect_docx(path: Path) -> dict[str, Any]:
    info: dict[str, Any] = {"kind": "docx", "bytes": path.stat().st_size, "sha256_16": _sha256_16(path)}
    try:
        with zipfile.ZipFile(path) as zf:
            names = set(zf.namelist())
            info["has_comments"] = "word/comments.xml" in names
            info["has_footnotes"] = "word/footnotes.xml" in names
            if "word/document.xml" in names:
                xml_bytes = zf.read("word/document.xml")
                root = ET.fromstring(xml_bytes)
                texts = [el.text for el in root.iter() if el.tag.endswith("}t") and el.text]
                full = " ".join(texts)
                info["chars"] = len(full)
                info["table_count"] = sum(1 for el in root.iter() if el.tag.endswith("}tbl"))
                info["revision_ins_count"] = sum(1 for el in root.iter() if el.tag.endswith("}ins"))
                info["revision_del_count"] = sum(1 for el in root.iter() if el.tag.endswith("}del"))
                info["dois"] = sorted(set(DOI_RE.findall(full)))[:30]
                info["stat_mentions"] = sorted(set(STAT_RE.findall(full)))[:20]
            if info["has_comments"]:
                croot = ET.fromstring(zf.read("word/comments.xml"))
                info["comment_count"] = sum(1 for el in croot.iter() if el.tag.endswith("}comment"))
    except Exception as exc:
        info["error"] = str(exc)
    return info


def inspect_csv(path: Path) -> dict[str, Any]:
    delim = "\t" if path.suffix.lower() == ".tsv" else ","
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    rows = list(csv.reader(text.splitlines(), delimiter=delim))
    return {
        "kind": "table",
        "bytes": path.stat().st_size,
        "sha256_16": _sha256_16(path),
        "headers": [c.strip() for c in rows[0]] if rows else [],
        "row_count": max(0, len(rows) - 1),
        "dois": sorted(set(DOI_RE.findall(text)))[:20],
        "numeric_units": sorted(set(NUM_UNIT_RE.findall(text)))[:20],
    }


def inspect_text(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8", errors="replace")
    info: dict[str, Any] = {
        "kind": "json" if path.suffix.lower() == ".json" else "text",
        "bytes": path.stat().st_size,
        "sha256_16": _sha256_16(path),
        "lines": text.count("\n") + (1 if text else 0),
        "chars": len(text),
        "headings": [f"{m.group(1)} {m.group(2).strip()}" for m in HEADING_RE.finditer(text)][:25],
        "dois": sorted({d.rstrip(".,;:") for d in DOI_RE.findall(text)})[:30],
        "stat_mentions": sorted(set(STAT_RE.findall(text)))[:20],
        "numeric_units": sorted(set(NUM_UNIT_RE.findall(text)))[:25],
        "placeholders_found": len(PLACEHOLDER_RE.findall(text)),
    }
    if path.suffix.lower() == ".json":
        try:
            obj = json.loads(text)
            if isinstance(obj, dict):
                info["top_keys"] = sorted(obj.keys())[:30]
                if "case_id" in obj:
                    info["case_id"] = obj["case_id"]
                if "output_contract" in obj:
                    oc = obj["output_contract"]
                    info["output_contract_keys"] = (
                        sorted(oc.keys()) if isinstance(oc, dict) else list(oc) if isinstance(oc, list) else type(oc).__name__
                    )
        except Exception as exc:
            info["json_error"] = str(exc)
    return info


def inspect_dir(root: Path) -> dict[str, Any]:
    if not root.exists():
        raise FileNotFoundError(f"Input path does not exist: {root}")
    files_out: list[dict[str, Any]] = []
    all_dois: set[str] = set()
    warnings: list[str] = []
    case_summary: dict[str, Any] | None = None

    items = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
    base = root.parent if root.is_file() else root
    for p in items:
        if any(part in {"__pycache__", ".git"} for part in p.parts) or p.suffix.lower() in {".pyc", ".pyo"}:
            continue
        rel = p.relative_to(base).as_posix()
        ext = p.suffix.lower()
        if ext == ".docx":
            detail = inspect_docx(p)
            if detail.get("has_comments") or detail.get("revision_ins_count") or detail.get("revision_del_count"):
                warnings.append(f"docx_review_markup: {rel} contains comments or tracked changes — read before rewriting")
        elif ext in {".csv", ".tsv"}:
            detail = inspect_csv(p)
        elif ext in {".md", ".txt", ".json", ".yaml", ".yml", ".xml", ".bib", ".tex"}:
            detail = inspect_text(p)
            if p.name == "case.json" and "case_id" in detail:
                case_summary = {
                    "path": rel,
                    "case_id": detail.get("case_id"),
                    "output_contract_keys": detail.get("output_contract_keys"),
                }
        else:
            detail = {"kind": "binary_or_other", "bytes": p.stat().st_size, "sha256_16": _sha256_16(p)}
        detail["path"] = rel
        all_dois.update(detail.get("dois", []))
        files_out.append(detail)

    return {
        "input_root": str(root),
        "summary": {
            "total_files": len(files_out),
            "unique_dois": sorted(all_dois),
            "docx_count": sum(1 for f in files_out if f["kind"] == "docx"),
            "table_count": sum(1 for f in files_out if f["kind"] == "table"),
        },
        "case": case_summary,
        "warnings": warnings,
        "files": files_out,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_dir", type=Path, help="Input directory (e.g. /input) or single file")
    parser.add_argument("--out", type=Path, help="Optional JSON output path")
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
