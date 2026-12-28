#!/usr/bin/env python3
"""Direct-input inspector for deck-revisions cases (stdlib-only, reads PPTX/CSV/JSON/MD)."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

NS = {
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}


def _sha256_16(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def _slide_order(zf: zipfile.ZipFile) -> list[str]:
    names = set(zf.namelist())
    if "ppt/presentation.xml" not in names or "ppt/_rels/presentation.xml.rels" not in names:
        return sorted(n for n in names if n.startswith("ppt/slides/slide") and n.endswith(".xml"))
    pres = ET.fromstring(zf.read("ppt/presentation.xml"))
    rels = ET.fromstring(zf.read("ppt/_rels/presentation.xml.rels"))
    rid_to_target = {
        el.attrib["Id"]: el.attrib["Target"].lstrip("/")
        for el in rels
        if "Id" in el.attrib and "Target" in el.attrib
    }
    ordered: list[str] = []
    for sld in pres.findall(".//p:sldIdLst/p:sldId", NS):
        rid = sld.attrib.get(f"{{{NS['r']}}}id")
        if rid and rid in rid_to_target:
            target = rid_to_target[rid]
            if not target.startswith("ppt/"):
                target = "ppt/" + target
            if target in names:
                ordered.append(target)
    return ordered or sorted(n for n in names if n.startswith("ppt/slides/slide") and n.endswith(".xml"))


def inspect_pptx(path: Path) -> dict[str, Any]:
    info: dict[str, Any] = {"kind": "pptx", "bytes": path.stat().st_size, "sha256_16": _sha256_16(path)}
    try:
        with zipfile.ZipFile(path) as zf:
            names = set(zf.namelist())
            ordered = _slide_order(zf)
            slides: list[dict[str, Any]] = []
            hidden_count = 0
            fonts: set[str] = set()
            for idx, sname in enumerate(ordered, 1):
                root = ET.fromstring(zf.read(sname))
                hidden = root.attrib.get("show") == "0"
                if hidden:
                    hidden_count += 1
                texts = [el.text for el in root.iter() if el.tag.endswith("}t") and el.text]
                for el in root.iter():
                    if el.tag.endswith(("}latin", "}ea", "}cs")) and el.attrib.get("typeface"):
                        fonts.add(el.attrib["typeface"])
                pics = sum(1 for el in root.iter() if el.tag.endswith("}pic"))
                charts = sum(1 for el in root.iter() if el.tag.endswith("}chart"))
                slides.append({
                    "order": idx,
                    "part": sname,
                    "hidden": hidden,
                    "chars": sum(len(t) for t in texts),
                    "preview": " ".join(texts)[:120],
                    "pictures": pics,
                    "charts": charts,
                })
            info.update({
                "slide_count": len(ordered),
                "hidden_slide_count": hidden_count,
                "layout_count": sum(1 for n in names if n.startswith("ppt/slideLayouts/slideLayout") and n.endswith(".xml")),
                "master_count": sum(1 for n in names if n.startswith("ppt/slideMasters/slideMaster") and n.endswith(".xml")),
                "notes_count": sum(1 for n in names if n.startswith("ppt/notesSlides/notesSlide") and n.endswith(".xml")),
                "embedded_media_count": sum(1 for n in names if n.startswith("ppt/media/")),
                "fonts_declared": sorted(fonts)[:25],
                "slides": slides,
            })
            # Check slide size in EMU
            if "ppt/presentation.xml" in names:
                pres = ET.fromstring(zf.read("ppt/presentation.xml"))
                sz = pres.find(".//p:sldSz", NS)
                if sz is not None:
                    info["slide_size_emu"] = {"cx": int(sz.attrib.get("cx", 0)), "cy": int(sz.attrib.get("cy", 0))}
    except Exception as exc:
        info["error"] = str(exc)
    return info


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
        if ext == ".pptx":
            detail = inspect_pptx(p)
            if detail.get("hidden_slide_count", 0) > 0:
                warnings.append(f"{rel}: contains {detail['hidden_slide_count']} hidden slide(s) — confirm scope before editing")
            ordered_parts = [s["part"] for s in detail.get("slides", [])]
            if ordered_parts != sorted(ordered_parts):
                warnings.append(f"{rel}: slide presentation order differs from zip filename order — always index by sldIdLst")
        elif ext == ".json":
            raw = p.read_text(encoding="utf-8", errors="replace")
            detail = {"kind": "json", "bytes": p.stat().st_size, "sha256_16": _sha256_16(p)}
            try:
                obj = json.loads(raw)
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
                "kind": "text" if ext in {".md", ".txt", ".csv", ".tsv", ".yaml", ".yml"} else "binary_or_other",
                "bytes": p.stat().st_size,
                "sha256_16": _sha256_16(p),
            }
        detail["path"] = rel
        files_out.append(detail)
    return {
        "input_root": str(root),
        "summary": {
            "total_files": len(files_out),
            "pptx_count": sum(1 for f in files_out if f["kind"] == "pptx"),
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
