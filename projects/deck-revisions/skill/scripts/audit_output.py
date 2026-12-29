#!/usr/bin/env python3
"""Direct-output contract, PPTX EMU overflow, chart/table fidelity, notes & PDF auditor (stdlib-only)."""

from __future__ import annotations

import argparse
import json
import math
import re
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
NUM_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_])[-+]?\d+(?:\.\d+)?%?(?![A-Za-z0-9_])")
NS = {
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "c": "http://schemas.openxmlformats.org/drawingml/2006/chart",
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


def _estimate_shape_text_overflow(sp: ET.Element, box_w_emu: int, box_h_emu: int) -> tuple[bool, float]:
    """Estimate whether paragraphs in <p:sp> overflow box height (EMU geometry heuristic)."""
    if box_w_emu <= 0 or box_h_emu <= 0:
        return False, 0.0
    box_w_pt = max(box_w_emu / EMU_PER_PT, 12.0)
    box_h_pt = max(box_h_emu / EMU_PER_PT, 8.0)
    paras = sp.findall(".//a:p", NS)
    if not paras:
        return False, 0.0
    total_h_pt = 0.0
    for p in paras:
        runs = p.findall("a:r", NS)
        p_text = "".join((r.findtext("a:t", default="", namespaces=NS) or "") for r in runs)
        if not p_text.strip():
            continue
        sizes = []
        for r in runs:
            rpr = r.find("a:rPr", NS)
            if rpr is not None and rpr.attrib.get("sz", "").isdigit():
                sizes.append(int(rpr.attrib["sz"]) / 100.0)
        fs_pt = max(sizes) if sizes else 18.0
        # Account for CJK full-width vs Latin half-width glyphs
        eff_width_pt = sum((fs_pt * 1.02 if ord(ch) > 127 else fs_pt * 0.54) for ch in p_text)
        lines = max(1, math.ceil(eff_width_pt / max(box_w_pt - 8.0, fs_pt)))
        total_h_pt += lines * fs_pt * 1.28 + 3.0
    ratio = total_h_pt / box_h_pt
    return ratio > 1.25, round(ratio, 2)


def _collect_material_numbers(materials: Path) -> set[str]:
    nums: set[str] = set()
    for p in sorted(materials.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in {".csv", ".tsv", ".json", ".jsonl", ".md", ".txt", ".tex"}:
            continue
        try:
            txt = p.read_text(encoding="utf-8-sig", errors="ignore")
            nums.update(NUM_TOKEN_RE.findall(txt))
        except Exception:
            continue
    return nums


def audit_pptx(pptx_path: Path, materials: Path | None, errors: list[str], warnings: list[str]) -> dict[str, Any]:
    metrics: dict[str, Any] = {
        "slides": 0,
        "notes_slides": 0,
        "charts": 0,
        "tables": 0,
        "off_canvas_shapes": 0,
        "text_overflow_boxes": 0,
        "dense_slides": 0,
        "placeholder_slides": 0,
        "duplicate_notes_slides": 0,
        "unmatched_table_chart_numbers": 0,
        "overlapping_shape_pairs": 0,
        "tiny_font_runs": 0,
        "hierarchy_inversion_slides": 0,
        "unresolved_pptx_comments": 0,
    }
    if not pptx_path.exists():
        errors.append(f"pptx file missing: {pptx_path}")
        return metrics
    try:
        zf = zipfile.ZipFile(pptx_path)
    except Exception as exc:
        errors.append(f"corrupt pptx archive {pptx_path}: {exc}")
        return metrics

    source_nums = _collect_material_numbers(materials) if (materials and materials.is_dir()) else set()
    deck_table_chart_nums: set[str] = set()

    with zf:
        names = set(zf.namelist())
        if "ppt/presentation.xml" not in names:
            errors.append(f"{pptx_path}: missing ppt/presentation.xml")
            return metrics
        pres = ET.fromstring(zf.read("ppt/presentation.xml"))
        sz = pres.find(".//p:sldSz", NS)
        cx_max = int(sz.attrib.get("cx", 0)) if sz is not None else 0
        cy_max = int(sz.attrib.get("cy", 0)) if sz is not None else 0
        slides = sorted(n for n in names if n.startswith("ppt/slides/slide") and n.endswith(".xml"))
        notes = sorted(n for n in names if n.startswith("ppt/notesSlides/notesSlide") and n.endswith(".xml"))
        charts = sorted(n for n in names if n.startswith("ppt/charts/chart") and n.endswith(".xml"))
        metrics["slides"] = len(slides)
        metrics["notes_slides"] = len(notes)
        metrics["charts"] = len(charts)
        if not slides:
            errors.append(f"{pptx_path}: contains zero slides")

        slide_texts: dict[str, str] = {}
        for sname in slides:
            root = ET.fromstring(zf.read(sname))
            texts = [el.text for el in root.iter() if el.tag.endswith("}t") and el.text]
            joined = " ".join(texts)
            slide_texts[sname] = joined
            if PLACEHOLDER_RE.search(joined):
                metrics["placeholder_slides"] += 1
                errors.append(f"{sname}: unresolved placeholder text found")
            if len(joined) > 1200:
                metrics["dense_slides"] += 1
                warnings.append(f"{sname}: high text density ({len(joined)} chars) — check visual overflow/clutter")

            # Extract embedded table numeric cells
            tbls = root.findall(".//a:tbl", NS)
            metrics["tables"] += len(tbls)
            for tbl in tbls:
                t_txt = " ".join(el.text for el in tbl.iter() if el.tag.endswith("}t") and el.text)
                deck_table_chart_nums.update(n for n in NUM_TOKEN_RE.findall(t_txt) if len(n.strip("-%")) >= 2)

            if cx_max > 0 and cy_max > 0:
                boxes: list[tuple[int, int, int, int]] = []
                title_sizes: list[float] = []
                body_sizes: list[float] = []
                slide_area = float(cx_max * cy_max)
                for sp in root.findall(".//p:sp", NS):
                    # Collect font sizes for tiny-font & title-vs-body hierarchy check
                    ph = sp.find(".//p:nvPr/p:ph", NS)
                    ph_type = (ph.attrib.get("type", "") if ph is not None else "").lower()
                    sp_sizes = [
                        int(rpr.attrib["sz"]) / 100.0
                        for rpr in sp.findall(".//a:rPr", NS)
                        if rpr.attrib.get("sz", "").isdigit()
                    ]
                    for fs in sp_sizes:
                        if fs < 12.0:
                            metrics["tiny_font_runs"] += 1
                    if sp_sizes:
                        if ph_type in {"title", "ctrtitle"}:
                            title_sizes.extend(sp_sizes)
                        else:
                            body_sizes.extend(sp_sizes)

                    xfrm = sp.find(".//a:xfrm", NS)
                    if xfrm is None:
                        continue
                    off = xfrm.find("a:off", NS)
                    ext = xfrm.find("a:ext", NS)
                    if off is None or ext is None:
                        continue
                    try:
                        x, y = int(off.attrib.get("x", 0)), int(off.attrib.get("y", 0))
                        w, h = int(ext.attrib.get("cx", 0)), int(ext.attrib.get("cy", 0))
                    except ValueError:
                        continue
                    if w > 0 and h > 0 and (w * h) < slide_area * 0.80:
                        boxes.append((x, y, x + w, y + h))
                    if x < -cx_max * 0.01 or y < -cy_max * 0.01 or x + w > cx_max * 1.02 or y + h > cy_max * 1.02:
                        metrics["off_canvas_shapes"] += 1
                        warnings.append(f"{sname}: shape extends outside slide canvas ({x}+{w}>{cx_max} or {y}+{h}>{cy_max})")
                    over, ratio = _estimate_shape_text_overflow(sp, w, h)
                    if over:
                        metrics["text_overflow_boxes"] += 1
                        warnings.append(f"{sname}: estimated text-box vertical overflow (est/box={ratio:.2f}x) — shorten bullets or expand box")

                # Pairwise 2D AABB overlap check on non-background shapes
                for i in range(len(boxes)):
                    ax1, ay1, ax2, ay2 = boxes[i]
                    a_area = max(1, (ax2 - ax1) * (ay2 - ay1))
                    for j in range(i + 1, len(boxes)):
                        bx1, by1, bx2, by2 = boxes[j]
                        ix, iy = min(ax2, bx2) - max(ax1, bx1), min(ay2, by2) - max(ay1, by1)
                        if ix > 0 and iy > 0:
                            b_area = max(1, (bx2 - bx1) * (by2 - by1))
                            if (ix * iy) / float(min(a_area, b_area)) > 0.25:
                                metrics["overlapping_shape_pairs"] += 1
                                warnings.append(f"{sname}: overlapping non-background shapes detected (pair {i + 1}&{j + 1})")
                if title_sizes and body_sizes and max(title_sizes) <= max(body_sizes):
                    metrics["hierarchy_inversion_slides"] += 1
                    warnings.append(f"{sname}: visual hierarchy warning — title font ({max(title_sizes):.1f}pt) <= body font ({max(body_sizes):.1f}pt)")
                if metrics["tiny_font_runs"] > 0 and any(fs < 12.0 for fs in body_sizes):
                    warnings.append(f"{sname}: tiny font (<12pt) detected — check projection legibility")

        # Parse native PPTX review comments if present
        comment_files = sorted(n for n in names if n.startswith("ppt/comments/comment") and n.endswith(".xml"))
        for cf in comment_files:
            try:
                croot = ET.fromstring(zf.read(cf))
                cmts = croot.findall(".//p:cm", NS)
                metrics["unresolved_pptx_comments"] += len(cmts)
            except Exception:
                continue
        if metrics["unresolved_pptx_comments"] > 0:
            warnings.append(f"pptx_native_comments_present: {metrics['unresolved_pptx_comments']} comment(s) in archive — confirm each reviewer comment is resolved")

        # Extract embedded chart numeric values
        for cname in charts:
            try:
                croot = ET.fromstring(zf.read(cname))
                for val_el in croot.findall(".//c:v", NS):
                    if val_el.text and NUM_TOKEN_RE.fullmatch(val_el.text.strip()):
                        tok = val_el.text.strip()
                        if len(tok.strip("-%")) >= 2:
                            deck_table_chart_nums.add(tok)
            except Exception:
                continue

        # Audit speaker notes completeness & slide-copy duplication
        if slides and len(notes) < len(slides):
            warnings.append(f"notes_coverage_partial: {len(notes)} notes slide(s) for {len(slides)} slide(s)")
        for nname in notes:
            try:
                nroot = ET.fromstring(zf.read(nname))
                ntxt = " ".join(el.text for el in nroot.iter() if el.tag.endswith("}t") and el.text).strip()
                m_idx = re.search(r"notesSlide(\d+)\.xml$", nname)
                if m_idx:
                    s_key = f"ppt/slides/slide{m_idx.group(1)}.xml"
                    stxt = slide_texts.get(s_key, "").strip()
                    if len(stxt) >= 40 and stxt.lower() in ntxt.lower():
                        metrics["duplicate_notes_slides"] += 1
                        warnings.append(f"{nname}: speaker notes duplicate slide text verbatim instead of complementing it")
            except Exception:
                continue

    if source_nums and deck_table_chart_nums:
        unmatched = sorted(n for n in deck_table_chart_nums if n not in source_nums and n.rstrip("%") not in source_nums)
        metrics["unmatched_table_chart_numbers"] = len(unmatched)
        if unmatched:
            warnings.append(f"unmatched_table_or_chart_numbers: {unmatched[:8]} not found verbatim in source materials (verify rounding/unit conversion)")

    return metrics


def audit_pdf(pdf_path: Path | None, expected_slides: int, errors: list[str], warnings: list[str]) -> bool:
    if pdf_path is None:
        return False
    if not pdf_path.exists():
        errors.append(f"declared preview pdf missing: {pdf_path}")
        return False
    raw = pdf_path.read_bytes()
    if not raw.startswith(b"%PDF-") or len(raw) < 200:
        errors.append(f"invalid or truncated PDF preview: {pdf_path}")
        return False
    try:
        import pymupdf  # type: ignore
        doc = pymupdf.open(str(pdf_path))
        try:
            if expected_slides > 0 and len(doc) != expected_slides:
                warnings.append(f"pdf_page_count_mismatch: PDF has {len(doc)} page(s) vs PPTX {expected_slides} slide(s)")
            blank = [i + 1 for i, pg in enumerate(doc) if len(pg.get_text("text").strip()) < 3 and not pg.get_images()]
            if blank:
                warnings.append(f"pdf_blank_pages_detected: page(s) {blank[:6]}")
        finally:
            doc.close()
    except Exception:
        pass
    return True


def audit(
    case_path: Path,
    output_path: Path,
    pptx_path: Path | None = None,
    pdf_path: Path | None = None,
    materials: Path | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    try:
        case = load_strict_json(case_path)
    except Exception as exc:
        return {"status": "fail", "errors": [f"invalid case.json: {exc}"], "warnings": [], "metrics": {}}
    if not output_path.exists():
        return {"status": "fail", "errors": [f"output file missing: {output_path}"], "warnings": [], "metrics": {}}
    try:
        output = load_strict_json(output_path)
    except Exception as exc:
        return {"status": "fail", "errors": [f"invalid strict JSON in {output_path}: {exc}"], "warnings": [], "metrics": {}}

    check_contract(case, output, errors)
    blob = json.dumps(output, ensure_ascii=False)
    if PLACEHOLDER_RE.search(blob):
        errors.append("unresolved placeholder detected in result.json")

    if not any(tok in blob.lower() for tok in ("change", "edit", "diff", "revision", "sha256", "locator", "变更", "修改")):
        warnings.append("no_change_log_or_provenance_signal: include slide revision diff, target slot, and source locator")

    # Slide-to-reviewer-item closure matrix check (soft-WARN)
    rev_items = output.get("revisions") or output.get("reviewer_items") or output.get("changes")
    unmapped_revs = 0
    if isinstance(rev_items, list):
        for it in rev_items:
            if isinstance(it, dict):
                has_slide = any(it.get(k) is not None for k in ("slide", "slide_id", "slide_index", "target_slide", "page"))
                has_status = any(it.get(k) for k in ("status", "action", "resolution", "disposition"))
                if not (has_slide and has_status):
                    unmapped_revs += 1
        if unmapped_revs:
            warnings.append(f"unmapped_reviewer_items: {unmapped_revs} revision entry(ies) missing explicit target slide or resolution status")

    pptx_metrics = audit_pptx(pptx_path, materials, errors, warnings) if pptx_path else {}
    pdf_ok = audit_pdf(pdf_path, int(pptx_metrics.get("slides", 0)), errors, warnings)
    if pptx_path and pdf_path is None and str(output.get("status", "")).lower() in {"ok", "success", "complete", "completed"}:
        warnings.append("no_pdf_preview_audited: render PDF/PNG previews or note renderer unavailability as partial")

    return {
        "status": "pass" if not errors else "fail",
        "case_id": case.get("case_id"),
        "output": str(output_path),
        "errors": errors,
        "warnings": warnings,
        "metrics": {**pptx_metrics, "pdf_verified": pdf_ok},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--pptx", type=Path, default=None)
    parser.add_argument("--pdf", type=Path, default=None)
    parser.add_argument("--materials", type=Path, default=None)
    args = parser.parse_args(argv)
    report = audit(args.case, args.output, args.pptx, args.pdf, args.materials)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
