#!/usr/bin/env python3
"""Direct-input inspector for paper-slides cases (stdlib-only)."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

NS = {
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
}
FIG_TAB_RE = re.compile(r"\b(?:fig(?:ure)?|table|tab|eq)\.?\s*[0-9]+[a-z]?\b", re.IGNORECASE)


def _sha256_16(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def inspect_pptx(path: Path) -> dict[str, Any]:
    info: dict[str, Any] = {"kind": "pptx", "bytes": path.stat().st_size, "sha256_16": _sha256_16(path)}
    try:
        with zipfile.ZipFile(path) as zf:
            names = set(zf.namelist())
            layouts = sorted(n for n in names if n.startswith("ppt/slideLayouts/slideLayout") and n.endswith(".xml"))
            layout_names = []
            for ln in layouts[:25]:
                root = ET.fromstring(zf.read(ln))
                cs = root.find("p:cSld", NS)
                layout_names.append(cs.attrib.get("name", ln) if cs is not None else ln)
            info.update({
                "master_count": sum(1 for n in names if n.startswith("ppt/slideMasters/slideMaster") and n.endswith(".xml")),
                "layout_count": len(layouts),
                "layout_names": layout_names,
                "slide_count": sum(1 for n in names if n.startswith("ppt/slides/slide") and n.endswith(".xml")),
            })
    except Exception as exc:
        info["error"] = str(exc)
    return info


def inspect_dir(root: Path) -> dict[str, Any]:
    if not root.exists():
        raise FileNotFoundError(f"Input path does not exist: {root}")
    files_out: list[dict[str, Any]] = []
    warnings: list[str] = []
    fig_refs: set[str] = set()
    case_summary: dict[str, Any] | None = None
    items = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
    base = root.parent if root.is_file() else root
    for p in items:
        if any(part in {"__pycache__", ".git"} for part in p.parts) or p.suffix.lower() in {".pyc", ".pyo"}:
            continue
        rel = p.relative_to(base).as_posix()
        ext = p.suffix.lower()
        if ext == ".pptx":
            detail = inspect_pptx(p)
        elif ext in {".md", ".txt", ".json", ".csv", ".tsv", ".tex"}:
            txt = p.read_text(encoding="utf-8", errors="replace")
            refs = sorted({m.group(0) for m in FIG_TAB_RE.finditer(txt)})[:30]
            fig_refs.update(refs)
            detail = {"kind": "json" if ext == ".json" else "text", "bytes": p.stat().st_size, "chars": len(txt), "refs": refs}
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
                except Exception as exc:
                    detail["json_error"] = str(exc)
        else:
            detail = {
                "kind": "image" if ext in {".png", ".jpg", ".jpeg", ".svg"} else ("pdf" if ext == ".pdf" else "binary_or_other"),
                "bytes": p.stat().st_size,
                "sha256_16": _sha256_16(p),
            }
        detail["path"] = rel
        files_out.append(detail)
    img_count = sum(1 for f in files_out if f["kind"] == "image")
    if fig_refs and img_count == 0:
        warnings.append(f"refs_without_standalone_images: {sorted(fig_refs)[:8]} — extract from PDF if available or cite verbally without inventing figures")
    return {
        "input_root": str(root),
        "summary": {
            "total_files": len(files_out),
            "pptx_count": sum(1 for f in files_out if f["kind"] == "pptx"),
            "pdf_count": sum(1 for f in files_out if f["kind"] == "pdf"),
            "image_count": img_count,
            "fig_table_mentions": sorted(fig_refs)[:30],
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
