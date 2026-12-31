#!/usr/bin/env python3
"""Warn-first direct-output contract, semantic template lineage, geometry, typography & PDF auditor (stdlib-first, Lesson #13)."""

from __future__ import annotations

import argparse
import json
import math
import re
import struct
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

TYPE_CHECK = {
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "array": lambda v: isinstance(v, list),
    "object": lambda v: isinstance(v, dict),
    "null": lambda v: v is None,
}
PLACEHOLDER_RE = re.compile(r"\b(?:TODO|TBD|FIXME|XXX|PLACEHOLDER)\b|\{\{[^}]+\}\}|\[(?:插入|待补|TBD|TODO)\]", re.IGNORECASE)
FIG_TABLE_RE = re.compile(r"\b(?:Fig(?:ure)?\.?|Table|Eq\.?)\s*\d+[A-Za-z]?\b", re.IGNORECASE)
KEY_NUM_RE = re.compile(r"(?<![A-Za-z0-9_])\d+(?:\.\d+)?\s*(?:%|ms|s|mm|cm|nm|μm|µm|mV|V|ppm|mg|mL|K|°C)\b")
NS = {
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}
EMU_PER_PT = 12700.0


def load_strict_json(path: Path) -> Any:
    def reject_const(token: str) -> Any:
        raise ValueError(f"Non-standard JSON constant not allowed: {token}")
    return json.loads(path.read_text(encoding="utf-8"), parse_constant=reject_const)


def _check_schema(value: Any, schema: Any, path: str, errors: list[str]) -> None:
    if not isinstance(schema, dict):
        return
    if "enum" in schema and isinstance(schema["enum"], list) and value not in schema["enum"]:
        errors.append(f"{path}: value {value!r} not in allowed enum {schema['enum']}")
    if "type" in schema:
        expected = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(TYPE_CHECK[t](value) for t in expected if t in TYPE_CHECK):
            errors.append(f"{path}: expected type {expected}, got {type(value).__name__}")
            return
    if isinstance(value, dict):
        for k in schema.get("required") or []:
            if k not in value:
                errors.append(f"{path}: missing required key '{k}'")
        for k, sub in (schema.get("properties") or {}).items():
            if k in value:
                _check_schema(value[k], sub, f"{path}.{k}", errors)
    elif isinstance(value, list):
        if isinstance(schema.get("minItems"), int) and len(value) < schema["minItems"]:
            errors.append(f"{path}: array length {len(value)} < minItems {schema['minItems']}")
        if isinstance(schema.get("items"), dict):
            for idx, item in enumerate(value[:50]):
                _check_schema(item, schema["items"], f"{path}[{idx}]", errors)


def check_contract(case: dict[str, Any], output: Any, errors: list[str]) -> None:
    if not isinstance(output, dict):
        errors.append(f"output root must be a JSON object, got {type(output).__name__}")
        return
    if "case_id" in case and output.get("case_id") != case["case_id"]:
        errors.append(f"case_id mismatch: expected {case['case_id']!r}, got {output.get('case_id')!r}")
    oc = case.get("output_contract")
    if isinstance(oc, list):
        for k in oc:
            if k not in output:
                errors.append(f"output_contract: missing required top-level key '{k}'")
    elif isinstance(oc, dict):
        if isinstance(oc.get("properties"), dict):
            req = oc.get("required") if isinstance(oc.get("required"), list) else list(oc["properties"].keys())
            for k in req:
                if k not in output:
                    errors.append(f"output_contract: missing required top-level key '{k}'")
            for k, sub in oc["properties"].items():
                if k in output:
                    _check_schema(output[k], sub, f"output.{k}", errors)
        else:
            for k, spec in oc.items():
                if k in ("type", "additionalProperties", "$schema", "description", "title"):
                    continue
                if k not in output:
                    errors.append(f"output_contract: missing required top-level key '{k}'")
                elif isinstance(spec, dict) and any(x in spec for x in ("type", "enum", "properties", "required", "items")):
                    _check_schema(output[k], spec, f"output.{k}", errors)


def _extract_theme_fonts_and_colors(zf: zipfile.ZipFile) -> tuple[set[str], set[str], set[str]]:
    fonts: set[str] = set()
    colors: set[str] = set()
    theme_names: set[str] = set()
    for name in zf.namelist():
        if name.startswith("ppt/theme/") and name.endswith(".xml"):
            try:
                root = ET.fromstring(zf.read(name))
                tname = (root.attrib.get("name") or "").strip()
                if tname:
                    theme_names.add(tname)
                for el in root.findall(".//a:fontScheme//*", NS):
                    tf = el.attrib.get("typeface")
                    if tf and not tf.startswith("+"):
                        fonts.add(tf.strip())
                for el in root.findall(".//a:clrScheme//a:srgbClr", NS):
                    val = el.attrib.get("val")
                    if val:
                        colors.add(val.upper())
            except Exception:
                continue
    return fonts, colors, theme_names


def _extract_semantic_lineage(pptx_path: Path) -> dict[str, Any]:
    """Semantic template signature (immune to harmless python-pptx XML re-serialization)."""
    with zipfile.ZipFile(pptx_path) as zf:
        names = set(zf.namelist())
        masters = sorted(n for n in names if n.startswith("ppt/slideMasters/") and n.endswith(".xml"))
        layouts = sorted(n for n in names if n.startswith("ppt/slideLayouts/") and n.endswith(".xml"))
        layout_names: set[str] = set()
        for ln in layouts:
            try:
                root = ET.fromstring(zf.read(ln))
                cs = root.find("p:cSld", NS)
                if cs is not None and cs.attrib.get("name"):
                    layout_names.add(cs.attrib["name"].strip())
            except Exception:
                continue
        fonts, colors, theme_names = _extract_theme_fonts_and_colors(zf)
        return {
            "master_count": len(masters),
            "layout_names": layout_names,
            "theme_names": theme_names,
            "theme_fonts": fonts,
            "theme_colors": colors,
        }


def _png_jpeg_size(raw: bytes) -> tuple[int, int] | None:
    if raw[:8] == b"\x89PNG\r\n\x1a\n" and len(raw) >= 24:
        w, h = struct.unpack(">II", raw[16:24])
        return (w, h) if w > 0 and h > 0 else None
    if raw[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(raw):
            if raw[i] != 0xFF:
                break
            marker = raw[i + 1]
            if marker in (0xC0, 0xC1, 0xC2):
                h, w = struct.unpack(">HH", raw[i + 5 : i + 9])
                return (w, h) if w > 0 and h > 0 else None
            seg_len = struct.unpack(">H", raw[i + 2 : i + 4])[0]
            if seg_len < 2:
                break
            i += 2 + seg_len
    return None


def _estimate_overflow(sp: ET.Element, box_w_emu: int, box_h_emu: int) -> tuple[bool, float]:
    if box_w_emu <= 0 or box_h_emu <= 0:
        return False, 0.0
    box_w_pt = max(box_w_emu / EMU_PER_PT, 12.0)
    box_h_pt = max(box_h_emu / EMU_PER_PT, 8.0)
    total_h_pt = 0.0
    for p in sp.findall(".//a:p", NS):
        runs = p.findall("a:r", NS)
        p_text = "".join((r.findtext("a:t", default="", namespaces=NS) or "") for r in runs)
        if not p_text.strip():
            continue
        sizes = [int(r.find("a:rPr", NS).attrib["sz"]) / 100.0 for r in runs if r.find("a:rPr", NS) is not None and r.find("a:rPr", NS).attrib.get("sz", "").isdigit()]
        fs_pt = max(sizes) if sizes else 18.0
        eff_w = sum((fs_pt * 1.02 if ord(ch) > 127 else fs_pt * 0.54) for ch in p_text)
        lines = max(1, math.ceil(eff_w / max(box_w_pt - 8.0, fs_pt)))
        total_h_pt += lines * fs_pt * 1.28 + 3.0
    ratio = total_h_pt / box_h_pt
    return ratio > 1.25, round(ratio, 2)


def _fig_variants(ref: str) -> list[str]:
    low = re.sub(r"\s+", " ", ref).strip().lower()
    m = re.match(r"^(fig\.?|figure|tab\.?|table|eq\.?|equation)\s*(\d+[a-z]?)$", low)
    if not m:
        return [low]
    kind, num = m.group(1), m.group(2)
    if kind.startswith("fig"):
        return [f"fig. {num}", f"fig {num}", f"figure {num}"]
    if kind.startswith("tab"):
        return [f"tab. {num}", f"tab {num}", f"table {num}"]
    return [f"eq. {num}", f"eq {num}", f"equation {num}", f"({num})"]


def _collect_source_anchors(materials: Path, exclude_paths: set[Path] | None = None) -> tuple[set[str], set[str]]:
    fig_refs: set[str] = set()
    key_nums: set[str] = set()
    excluded = {p.resolve() for p in (exclude_paths or set()) if p is not None}
    for p in sorted(materials.rglob("*")):
        if not p.is_file() or p.resolve() in excluded:
            continue
        ext = p.suffix.lower()
        txt = ""
        if ext in {".txt", ".md", ".json", ".csv", ".tex"}:
            try:
                txt = p.read_text(encoding="utf-8-sig", errors="ignore")
            except Exception:
                continue
        elif ext == ".pdf":
            try:
                try:
                    import pymupdf as fitz  # type: ignore
                except ImportError:
                    import fitz  # type: ignore
                with fitz.open(str(p)) as doc:
                    if not doc.is_encrypted:
                        txt = "\n".join((doc[i].get_text("text") or "") for i in range(min(len(doc), 25)))
            except Exception:
                continue
        elif ext == ".pptx":
            try:
                with zipfile.ZipFile(p) as zf:
                    parts = []
                    for n in zf.namelist():
                        if n.startswith("ppt/slides/slide") and n.endswith(".xml"):
                            r = ET.fromstring(zf.read(n))
                            parts.append(" ".join(el.text for el in r.iter() if el.tag.endswith("}t") and el.text))
                    txt = "\n".join(parts)
            except Exception:
                continue
        else:
            continue
        if txt:
            fig_refs.update(re.sub(r"\s+", " ", m.group(0)).strip() for m in FIG_TABLE_RE.finditer(txt))
            key_nums.update(re.sub(r"\s+", "", m.group(0)) for m in KEY_NUM_RE.finditer(txt))
    return fig_refs, key_nums


def audit(
    case_path: Path,
    output_path: Path,
    pptx_path: Path | None = None,
    pdf_path: Path | None = None,
    template_path: Path | None = None,
    materials: Path | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    metrics: dict[str, Any] = {
        "slides": 0,
        "placeholder_bound_slides": 0,
        "slides_with_notes": 0,
        "empty_slides": 0,
        "small_font_runs": 0,
        "off_canvas_shapes": 0,
        "text_overflow_boxes": 0,
        "distorted_images": 0,
        "off_theme_fonts": [],
        "template_lineage_drift": [],
        "pdf_verified": False,
        "pdf_pages": 0,
    }
    try:
        case = load_strict_json(case_path)
    except Exception as exc:
        return {"status": "fail", "errors": [f"invalid case.json: {exc}"], "warnings": [], "metrics": metrics}
    if not output_path.exists():
        return {"status": "fail", "errors": [f"output file missing: {output_path}"], "warnings": [], "metrics": metrics}
    try:
        output = load_strict_json(output_path)
    except Exception as exc:
        return {"status": "fail", "errors": [f"invalid strict JSON in {output_path}: {exc}"], "warnings": [], "metrics": metrics}

    check_contract(case, output, errors)
    if PLACEHOLDER_RE.search(json.dumps(output, ensure_ascii=False)):
        errors.append("unresolved placeholder detected in result.json")

    all_deck_text_parts: list[str] = []

    if pptx_path is not None:
        if not pptx_path.exists():
            errors.append(f"pptx file missing: {pptx_path}")
        else:
            try:
                with zipfile.ZipFile(pptx_path) as zf:
                    names = set(zf.namelist())
                    theme_fonts, _, _ = _extract_theme_fonts_and_colors(zf)
                    pres = ET.fromstring(zf.read("ppt/presentation.xml"))
                    sz = pres.find(".//p:sldSz", NS)
                    cx_max = int(sz.attrib.get("cx", 0)) if sz is not None else 0
                    cy_max = int(sz.attrib.get("cy", 0)) if sz is not None else 0
                    slides = sorted(n for n in names if n.startswith("ppt/slides/slide") and n.endswith(".xml"))
                    metrics["slides"] = len(slides)
                    if not slides:
                        errors.append("pptx contains zero slides")

                    off_theme_fonts: set[str] = set()
                    for sname in slides:
                        root = ET.fromstring(zf.read(sname))
                        joined = " ".join(el.text for el in root.iter() if el.tag.endswith("}t") and el.text)
                        all_deck_text_parts.append(joined)
                        if PLACEHOLDER_RE.search(joined):
                            errors.append(f"{sname}: unresolved placeholder text found")
                        if not joined.strip() and not root.findall(".//p:pic", NS) and not root.findall(".//a:tbl", NS) and not root.findall(".//p:graphicFrame", NS):
                            metrics["empty_slides"] += 1
                            warnings.append(f"{sname}: blank slide with no text, image, chart, or table")
                        if len(joined) > 1200:
                            warnings.append(f"{sname}: dense slide ({len(joined)} chars) — check readability/overflow")
                        if root.findall(".//p:ph", NS):
                            metrics["placeholder_bound_slides"] += 1

                        # Crushed tiny-font legibility check (<10pt explicit font size, soft-WARN)
                        for rpr in root.findall(".//a:rPr", NS):
                            sz_val = rpr.attrib.get("sz", "")
                            if sz_val.isdigit() and int(sz_val) < 1000:
                                metrics["small_font_runs"] += 1

                        # Theme font inheritance check (soft-WARN)
                        if theme_fonts:
                            for f_el in root.findall(".//a:rPr/a:latin", NS) + root.findall(".//a:rPr/a:ea", NS):
                                tf = (f_el.attrib.get("typeface") or "").strip()
                                if tf and not tf.startswith("+") and tf not in theme_fonts:
                                    off_theme_fonts.add(tf)

                        # Shape bounds & EMU text-box overflow check (soft-WARN)
                        if cx_max > 0 and cy_max > 0:
                            for sp in root.findall(".//p:sp", NS):
                                xfrm = sp.find(".//a:xfrm", NS)
                                if xfrm is None:
                                    continue
                                off, ext = xfrm.find("a:off", NS), xfrm.find("a:ext", NS)
                                if off is None or ext is None:
                                    continue
                                x, y = int(off.attrib.get("x", 0)), int(off.attrib.get("y", 0))
                                w, h = int(ext.attrib.get("cx", 0)), int(ext.attrib.get("cy", 0))
                                if x < -cx_max * 0.01 or y < -cy_max * 0.01 or x + w > cx_max * 1.02 or y + h > cy_max * 1.02:
                                    metrics["off_canvas_shapes"] += 1
                                    warnings.append(f"{sname}: shape extends outside canvas")
                                over, ratio = _estimate_overflow(sp, w, h)
                                if over:
                                    metrics["text_overflow_boxes"] += 1
                                    warnings.append(f"{sname}: estimated text-box overflow (est/box={ratio:.2f}x)")

                        # Picture aspect-ratio distortion check (soft-WARN)
                        rels_path = f"ppt/slides/_rels/{Path(sname).name}.rels"
                        if rels_path in names:
                            rels_root = ET.fromstring(zf.read(rels_path))
                            rid_map = {el.attrib.get("Id", ""): el.attrib.get("Target", "") for el in rels_root}
                            for pic in root.findall(".//p:pic", NS):
                                blip = pic.find(".//a:blip", NS)
                                ext = pic.find(".//a:xfrm/a:ext", NS)
                                if blip is None or ext is None:
                                    continue
                                rid = blip.attrib.get(f"{{{NS['r']}}}embed", "")
                                target = rid_map.get(rid, "")
                                media_member = f"ppt/{target.lstrip('./').replace('../', '')}"
                                if media_member in names:
                                    dims = _png_jpeg_size(zf.read(media_member))
                                    cw, ch = int(ext.attrib.get("cx", 0)), int(ext.attrib.get("cy", 0))
                                    if dims and cw > 0 and ch > 0:
                                        nat_ar = dims[0] / dims[1]
                                        box_ar = cw / ch
                                        if abs(box_ar / nat_ar - 1.0) > 0.12:
                                            metrics["distorted_images"] += 1
                                            warnings.append(f"{sname}: image {Path(media_member).name} aspect ratio stretched (nat={nat_ar:.2f} vs box={box_ar:.2f})")

                    if off_theme_fonts:
                        metrics["off_theme_fonts"] = sorted(off_theme_fonts)[:10]
                        warnings.append(f"off_theme_font_overrides: {sorted(off_theme_fonts)[:6]} differ from template theme fonts {sorted(theme_fonts)[:4]}")
                    if metrics["small_font_runs"] > 0:
                        warnings.append(f"small_font_legibility_risk: {metrics['small_font_runs']} text run(s) below 10pt — tighten text or split slide instead of shrinking")

                    # Also gather notes text for source-anchor preservation & speaker-notes coverage check
                    for nname in sorted(n for n in names if n.startswith("ppt/notesSlides/notesSlide") and n.endswith(".xml")):
                        try:
                            nroot = ET.fromstring(zf.read(nname))
                            ntext = " ".join(el.text.strip() for el in nroot.iter() if el.tag.endswith("}t") and el.text and el.text.strip())
                            if len(ntext) >= 8:
                                metrics["slides_with_notes"] += 1
                                all_deck_text_parts.append(ntext)
                        except Exception:
                            continue
                    if metrics["slides"] > 0 and metrics["slides_with_notes"] < metrics["slides"]:
                        warnings.append(f"incomplete_speaker_notes: {metrics['slides_with_notes']}/{metrics['slides']} slide(s) have presenter notes")

                # Semantic template lineage check (Lesson #13 warn-first; immune to python-pptx XML re-serialization)
                if template_path is not None and template_path.exists():
                    orig = _extract_semantic_lineage(template_path)
                    curr = _extract_semantic_lineage(pptx_path)
                    drift: list[str] = []
                    if orig["master_count"] and curr["master_count"] < orig["master_count"]:
                        drift.append(f"masters({curr['master_count']}<{orig['master_count']})")
                    missing_layouts = sorted(orig["layout_names"] - curr["layout_names"])
                    if missing_layouts:
                        drift.append(f"missing_layouts:{missing_layouts[:4]}")
                    if orig["theme_names"] and orig["theme_names"] != curr["theme_names"]:
                        drift.append(f"theme_name:{sorted(orig['theme_names'])}->{sorted(curr['theme_names'])}")
                    if orig["theme_fonts"] and not (orig["theme_fonts"] <= curr["theme_fonts"]):
                        drift.append(f"missing_theme_fonts:{sorted(orig['theme_fonts'] - curr['theme_fonts'])[:4]}")
                    if orig["theme_colors"] and not (orig["theme_colors"] <= curr["theme_colors"]):
                        drift.append(f"missing_theme_colors:{sorted(orig['theme_colors'] - curr['theme_colors'])[:4]}")
                    metrics["template_lineage_drift"] = drift
                    if drift:
                        warnings.append(f"template_lineage_drift: {', '.join(drift)} — verify deck inherited template master/theme")
            except Exception as exc:
                errors.append(f"corrupt pptx archive {pptx_path}: {exc}")

    # Source-paper numerical & figure-ID preservation check (soft WARN)
    if materials and materials.is_dir() and all_deck_text_parts:
        deck_blob = "\n".join(all_deck_text_parts)
        src_figs, src_nums = _collect_source_anchors(materials, exclude_paths={p for p in (template_path, pptx_path) if p})
        deck_low = deck_blob.lower()
        deck_compact = re.sub(r"\s+", "", deck_blob)
        missing_figs = sorted(f for f in src_figs if not any(v in deck_low for v in _fig_variants(f)))
        missing_nums = sorted(n for n in src_nums if n not in deck_compact)
        metrics["source_fig_refs_total"] = len(src_figs)
        metrics["missing_source_fig_refs"] = len(missing_figs)
        metrics["source_unit_nums_total"] = len(src_nums)
        metrics["missing_source_unit_nums"] = len(missing_nums)
        if missing_figs:
            warnings.append(f"source_figure_ids_not_in_deck: {missing_figs[:8]}")
        if missing_nums and len(src_nums) > 0 and len(missing_nums) / len(src_nums) > 0.5:
            warnings.append(f"many_source_numbers_missing_from_deck: {missing_nums[:8]}")

    if pdf_path is not None:
        if not pdf_path.exists():
            errors.append(f"preview PDF missing: {pdf_path}")
        else:
            raw = pdf_path.read_bytes()
            if not raw.startswith(b"%PDF-") or len(raw) < 200:
                errors.append(f"invalid or truncated preview PDF: {pdf_path}")
            else:
                metrics["pdf_verified"] = True
                try:
                    import pymupdf  # type: ignore
                    doc = pymupdf.open(str(pdf_path))
                    try:
                        metrics["pdf_pages"] = len(doc)
                        if metrics["slides"] and len(doc) != metrics["slides"]:
                            warnings.append(f"pdf_page_count_mismatch: PDF has {len(doc)} page(s) vs PPTX {metrics['slides']} slide(s)")
                        blank = [i + 1 for i, pg in enumerate(doc) if len(pg.get_text("text").strip()) < 3 and not pg.get_images()]
                        if blank:
                            warnings.append(f"pdf_blank_pages_detected: page(s) {blank[:6]}")
                    finally:
                        doc.close()
                except Exception:
                    pass

    return {
        "status": "pass" if not errors else "fail",
        "case_id": case.get("case_id"),
        "output": str(output_path),
        "errors": errors,
        "warnings": warnings,
        "metrics": metrics,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--pptx", type=Path, default=None)
    parser.add_argument("--pdf", type=Path, default=None)
    parser.add_argument("--template", type=Path, default=None)
    parser.add_argument("--materials", type=Path, default=None)
    args = parser.parse_args(argv)
    report = audit(args.case, args.output, args.pptx, args.pdf, args.template, args.materials)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
