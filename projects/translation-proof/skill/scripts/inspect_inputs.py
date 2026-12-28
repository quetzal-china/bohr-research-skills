#!/usr/bin/env python3
"""Direct-input inspector for translation-proof cases (stdlib-only, XML-safe)."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

NUM_UNIT_RE = re.compile(
    r"[-−+]?\d+(?:\.\d+)?(?:e[-+]?\d+)?\s*(?:%|μm|µm|um|mm|cm|nm|mV|V|ppm|ppb|kg|mg|m/s|km/s|s|ms|min|h|K|°C)?",
    re.IGNORECASE,
)
NEG_SCOPE_RE = re.compile(r"\b(?:not all|none|neither|did not|do not|cannot|without|except|unlikely|only|less than|greater than|at least|at most)\b", re.IGNORECASE)
SUP_SUB_RE = re.compile(r"10\^\{?-?\d+\}?|\b[A-Za-zδμσ]_\{\w+\}|\^\{?\d+\}?")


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
    total_segments = 0
    total_glossary = 0
    items = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
    base = root.parent if root.is_file() else root
    for p in items:
        if any(part in {"__pycache__", ".git"} for part in p.parts) or p.suffix.lower() in {".pyc", ".pyo"}:
            continue
        rel = p.relative_to(base).as_posix()
        ext = p.suffix.lower()
        detail: dict[str, Any] = {"path": rel, "bytes": p.stat().st_size, "sha256_16": _sha256_16(p)}
        if ext == ".xml":
            raw = p.read_text(encoding="utf-8", errors="replace")
            detail["kind"] = "xml"
            if "<!ENTITY" in raw:
                detail["xml_blocked"] = "Contains XML ENTITY declaration; blocked for safety"
                warnings.append(f"{rel}: XML entity blocked — inspect safely")
            else:
                try:
                    el = ET.fromstring(raw)
                    tags: dict[str, int] = {}
                    for node in el.iter():
                        loc = node.tag.split("}")[-1]
                        tags[loc] = tags.get(loc, 0) + 1
                    detail["math_sup_sub"] = {k: tags[k] for k in ("sup", "sub", "inline-formula", "disp-formula", "math") if k in tags}
                    if detail["math_sup_sub"]:
                        warnings.append(f"{rel}: XML contains sub/sup/formulas {detail['math_sup_sub']} — preserve exponents and subscripts")
                except Exception as exc:
                    detail["xml_error"] = str(exc)
        elif ext in {".json", ".md", ".txt", ".csv", ".tsv"}:
            txt = p.read_text(encoding="utf-8", errors="replace")
            detail["kind"] = "json" if ext == ".json" else "text"
            detail["chars"] = len(txt)
            detail["neg_scope_markers"] = sorted({m.group(0).lower() for m in NEG_SCOPE_RE.finditer(txt)})[:15]
            detail["script_markers"] = len(SUP_SUB_RE.findall(txt))
            if ext == ".json":
                try:
                    obj = json.loads(txt)
                    if isinstance(obj, dict):
                        detail["top_keys"] = sorted(obj.keys())[:30]
                        if p.name == "case.json" and "case_id" in obj:
                            oc = obj.get("output_contract")
                            case_summary = {
                                "path": rel,
                                "case_id": obj.get("case_id"),
                                "output_contract_keys": (
                                    sorted(oc.keys()) if isinstance(oc, dict) else list(oc) if isinstance(oc, list) else type(oc).__name__
                                ),
                            }
                        if isinstance(obj.get("segments"), list):
                            total_segments += len(obj["segments"])
                            detail["segment_count"] = len(obj["segments"])
                            ids = [s.get("id") for s in obj["segments"] if isinstance(s, dict) and s.get("id")]
                            if len(ids) != len(set(ids)):
                                warnings.append(f"{rel}: duplicate segment IDs found in source")
                        if isinstance(obj.get("terms"), list):
                            total_glossary += len(obj["terms"])
                            detail["term_count"] = len(obj["terms"])
                except Exception as exc:
                    detail["json_error"] = str(exc)
        else:
            detail["kind"] = "pdf" if ext == ".pdf" else "binary_or_other"
            if ext == ".pdf":
                warnings.append(f"{rel}: inspect PDF visually/layout-aware for raised digits, two-column order, and missing text layers")
        files_out.append(detail)
    return {
        "input_root": str(root),
        "summary": {
            "total_files": len(files_out),
            "segment_count": total_segments,
            "glossary_term_count": total_glossary,
        },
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
