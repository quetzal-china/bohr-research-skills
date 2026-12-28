#!/usr/bin/env python3
"""Direct-input inspector for slide-adapter cases (stdlib-only, extracts masters/layouts/placeholder bboxes/theme fonts & colors)."""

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
}
EMU_PER_INCH = 914400.0


def _sha256_16(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def _extract_bbox_in(sp: ET.Element) -> dict[str, float] | None:
    xfrm = sp.find(".//a:xfrm", NS)
    if xfrm is None:
        return None
    off, ext = xfrm.find("a:off", NS), xfrm.find("a:ext", NS)
    if off is None or ext is None:
        return None
    try:
        return {
            "left_in": round(int(off.attrib.get("x", 0)) / EMU_PER_INCH, 2),
            "top_in": round(int(off.attrib.get("y", 0)) / EMU_PER_INCH, 2),
            "width_in": round(int(ext.attrib.get("cx", 0)) / EMU_PER_INCH, 2),
            "height_in": round(int(ext.attrib.get("cy", 0)) / EMU_PER_INCH, 2),
        }
    except Exception:
        return None


def inspect_pptx(path: Path) -> dict[str, Any]:
    info: dict[str, Any] = {"kind": "pptx", "bytes": path.stat().st_size, "sha256_16": _sha256_16(path)}
    try:
        with zipfile.ZipFile(path) as zf:
            names = set(zf.namelist())
            masters = sorted(n for n in names if n.startswith("ppt/slideMasters/slideMaster") and n.endswith(".xml"))
            layouts = sorted(n for n in names if n.startswith("ppt/slideLayouts/slideLayout") and n.endswith(".xml"))
            slides = sorted(n for n in names if n.startswith("ppt/slides/slide") and n.endswith(".xml"))
            layout_details: list[dict[str, Any]] = []
            for lname in layouts[:30]:
                root = ET.fromstring(zf.read(lname))
                cSld = root.find("p:cSld", NS)
                name = cSld.attrib.get("name", "") if cSld is not None else ""
                phs = []
                for sp in root.findall(".//p:sp", NS):
                    ph = sp.find(".//p:ph", NS)
                    if ph is None:
                        continue
                    entry: dict[str, Any] = {"type": ph.attrib.get("type", "body"), "idx": ph.attrib.get("idx")}
                    bbox = _extract_bbox_in(sp)
                    if bbox:
                        entry["bbox_in"] = bbox
                    phs.append(entry)
                layout_details.append({"part": lname, "name": name, "placeholders": phs})
            theme_fonts: list[str] = []
            theme_colors: list[str] = []
            for tn in sorted(n for n in names if n.startswith("ppt/theme/") and n.endswith(".xml")):
                troot = ET.fromstring(zf.read(tn))
                for tag in ("latin", "ea"):
                    for el in troot.iter():
                        if el.tag.endswith(f"}}{tag}") and el.attrib.get("typeface"):
                            tf = el.attrib["typeface"]
                            if tf and not tf.startswith("+") and tf not in theme_fonts:
                                theme_fonts.append(tf)
                for el in troot.findall(".//a:clrScheme//a:srgbClr", NS):
                    val = (el.attrib.get("val") or "").upper()
                    if val and val not in theme_colors:
                        theme_colors.append(val)
            sz_info = None
            if "ppt/presentation.xml" in names:
                pres = ET.fromstring(zf.read("ppt/presentation.xml"))
                sz = pres.find(".//p:sldSz", NS)
                if sz is not None:
                    cx, cy = int(sz.attrib.get("cx", 0)), int(sz.attrib.get("cy", 0))
                    sz_info = {
                        "cx": cx,
                        "cy": cy,
                        "width_in": round(cx / EMU_PER_INCH, 2),
                        "height_in": round(cy / EMU_PER_INCH, 2),
                        "ratio": round(cx / cy, 3) if cy else None,
                    }
            info.update({
                "master_count": len(masters),
                "layout_count": len(layouts),
                "slide_count": len(slides),
                "embedded_workbooks": sum(1 for n in names if n.startswith("ppt/embeddings/")),
                "theme_fonts": theme_fonts[:12],
                "theme_colors_hex": theme_colors[:12],
                "slide_size_emu": sz_info,
                "layouts": layout_details,
            })
    except Exception as exc:
        info["error"] = str(exc)
    return info


def inspect_dir(root: Path) -> dict[str, Any]:
    if not root.exists():
        raise FileNotFoundError(f"Input path does not exist: {root}")
    files_out: list[dict[str, Any]] = []
    warnings: list[str] = []
    case_summary: dict[str, Any] | None = None
    ratios: dict[str, float] = {}
    items = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
    base = root.parent if root.is_file() else root
    for p in items:
        if any(part in {"__pycache__", ".git"} for part in p.parts) or p.suffix.lower() in {".pyc", ".pyo"}:
            continue
        rel = p.relative_to(base).as_posix()
        ext = p.suffix.lower()
        if ext == ".pptx":
            detail = inspect_pptx(p)
            r = (detail.get("slide_size_emu") or {}).get("ratio")
            if r is not None:
                ratios[rel] = r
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
    if len(set(ratios.values())) > 1:
        warnings.append(f"aspect_ratio_change_detected: {ratios} — reflow layouts and keep chart/image aspect ratios locked")
    return {
        "input_root": str(root),
        "summary": {"total_files": len(files_out), "pptx_count": len(ratios), "aspect_ratios": ratios},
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
