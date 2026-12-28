#!/usr/bin/env python3
"""Warn-first direct-output contract, paper-to-deck coverage, overflow, pacing & PDF auditor (stdlib-first, Lesson #13)."""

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
PLACEHOLDER_RE = re.compile(
    r"\b(?:TODO|TBD|FIXME|XXX|PLACEHOLDER)\b|"
    r"\[\[(?:missing|todo|tbd|placeholder|insert|待补)[^\]]*\]\]|"
    r"\{\{[^}]+\}\}|\[(?:插入|待补|TBD|TODO)\]",
    re.IGNORECASE,
)
FIG_TABLE_RE = re.compile(r"\b(?:Fig(?:ure)?\.?|Table)\s*(\d+[A-Za-z]?)\b", re.IGNORECASE)
SIG_NUM_RE = re.compile(r"(?<![A-Za-z0-9_])\d+(?:\.\d+%?|\s*%)(?![A-Za-z0-9_])")
ANY_NUM_RE = re.compile(r"(?<![A-Za-z0-9_])\d+(?:\.\d+)?%?(?![A-Za-z0-9_])")
NS = {
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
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


def _collect_paper_coverage_targets(materials: Path) -> tuple[set[str], set[str]]:
    fig_refs: set[str] = set()
    nums: set[str] = set()
    for p in sorted(materials.rglob("*")):
        if not p.is_file():
            continue
        ext = p.suffix.lower()
        txt = ""
        if ext in {".md", ".txt", ".tex", ".json", ".csv"}:
            try:
                txt = p.read_text(encoding="utf-8-sig", errors="ignore")
            except Exception:
                continue
        elif ext == ".pdf":
            try:
                import pymupdf  # type: ignore
                with pymupdf.open(str(p)) as doc:
                    txt = "\n".join(pg.get_text("text") for pg in doc)
            except Exception:
                continue
        if txt:
            for m in FIG_TABLE_RE.finditer(txt):
                kind = "Table" if m.group(0).lower().startswith("table") else "Fig"
                fig_refs.add(f"{kind} {m.group(1)}")
            nums.update(re.sub(r"\s+", "", n) for n in ANY_NUM_RE.findall(txt) if len(n.strip("%")) >= 2)
    return fig_refs, nums


SECTION_PILLARS = {
    "problem": re.compile(r"\b(?:problem|motivation|background|challenge|question|objective)\b|问题|背景|动机", re.I),
    "method": re.compile(r"\b(?:method|approach|architecture|algorithm|model|design|pipeline)\b|方法|架构|模型|设计", re.I),
    "results": re.compile(r"\b(?:result|experiment|evaluation|benchmark|finding|table|figure|performance)\b|结果|实验|评估|表现", re.I),
    "limitations": re.compile(r"\b(?:limitation|threat|boundary|caveat|future\s+work|failure)\b|局限|边界|不足|展望", re.I),
    "takeaways": re.compile(r"\b(?:takeaway|conclusion|summary|contribution|key\s+message)\b|结论|总结|要点|贡献", re.I),
}


def audit(
    case_path: Path,
    output_path: Path,
    pptx_path: Path | None = None,
    pdf_path: Path | None = None,
    budget_seconds: int | None = None,
    materials: Path | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    metrics: dict[str, Any] = {
        "slides": 0,
        "notes_slides": 0,
        "off_canvas_shapes": 0,
        "text_overflow_boxes": 0,
        "dense_slides": 0,
        "high_bullet_slides": 0,
        "duplicate_notes_slides": 0,
        "overlapping_shape_pairs": 0,
        "tiny_font_runs": 0,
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
        errors.append("unresolved placeholder or [[missing]] marker detected in result.json")

    pages_meta = output.get("pages") or output.get("slides")
    if budget_seconds is not None and isinstance(pages_meta, list):
        secs = [p.get("seconds") for p in pages_meta if isinstance(p, dict) and isinstance(p.get("seconds"), (int, float))]
        if secs and abs(sum(secs) - budget_seconds) > 1e-6:
            warnings.append(f"time_budget_mismatch: slide seconds sum to {sum(secs)}, expected {budget_seconds} (verify main vs backup slide allocation)")
        for idx, p in enumerate(pages_meta):
            if isinstance(p, dict) and isinstance(p.get("seconds"), (int, float)) and p["seconds"] > 0:
                notes_str = str(p.get("notes") or p.get("speaker_notes") or "")
                words = len(notes_str.split())
                if words > 0:
                    wps = words / float(p["seconds"])
                    if wps > 3.2:
                        warnings.append(f"slide[{idx + 1}]: speaking pace too fast ({words} words in {p['seconds']}s = {wps:.1f} w/s)")

    all_deck_texts: list[str] = []
    if pptx_path is not None:
        if not pptx_path.exists():
            errors.append(f"pptx file missing: {pptx_path}")
        else:
            try:
                with zipfile.ZipFile(pptx_path) as zf:
                    names = set(zf.namelist())
                    pres = ET.fromstring(zf.read("ppt/presentation.xml"))
                    sz = pres.find(".//p:sldSz", NS)
                    cx_max = int(sz.attrib.get("cx", 0)) if sz is not None else 0
                    cy_max = int(sz.attrib.get("cy", 0)) if sz is not None else 0
                    slides = sorted(n for n in names if n.startswith("ppt/slides/slide") and n.endswith(".xml"))
                    notes = sorted(n for n in names if n.startswith("ppt/notesSlides/notesSlide") and n.endswith(".xml"))
                    metrics["slides"] = len(slides)
                    metrics["notes_slides"] = len(notes)
                    if not slides:
                        errors.append("pptx contains zero slides")
                    if slides and len(notes) < len(slides):
                        warnings.append(f"missing_speaker_notes: {len(notes)} notes slide(s) for {len(slides)} content slide(s)")

                    slide_text_map: dict[str, str] = {}
                    for sname in slides:
                        root = ET.fromstring(zf.read(sname))
                        joined = " ".join(el.text for el in root.iter() if el.tag.endswith("}t") and el.text)
                        slide_text_map[sname] = joined
                        all_deck_texts.append(joined)
                        if PLACEHOLDER_RE.search(joined):
                            errors.append(f"{sname}: unresolved placeholder text found")
                        if len(joined) > 1100:
                            metrics["dense_slides"] += 1
                            warnings.append(f"{sname}: high text density ({len(joined)} chars) — avoid pasting paper paragraphs")
                        non_empty_paras = [
                            p for p in root.findall(".//a:p", NS)
                            if "".join(el.text or "" for el in p.findall(".//a:t", NS)).strip()
                        ]
                        if len(non_empty_paras) > 9:
                            metrics["high_bullet_slides"] += 1
                            warnings.append(f"{sname}: {len(non_empty_paras)} text lines/bullets — consider splitting to keep one claim per slide")
                        if cx_max > 0 and cy_max > 0:
                            boxes: list[tuple[int, int, int, int]] = []
                            slide_area = float(cx_max * cy_max)
                            slide_tiny_runs = 0
                            for sp in root.findall(".//p:sp", NS):
                                for rpr in sp.findall(".//a:rPr", NS):
                                    if rpr.attrib.get("sz", "").isdigit() and int(rpr.attrib["sz"]) / 100.0 < 12.0:
                                        slide_tiny_runs += 1
                                xfrm = sp.find(".//a:xfrm", NS)
                                if xfrm is None:
                                    continue
                                off, ext = xfrm.find("a:off", NS), xfrm.find("a:ext", NS)
                                if off is None or ext is None:
                                    continue
                                x, y = int(off.attrib.get("x", 0)), int(off.attrib.get("y", 0))
                                w, h = int(ext.attrib.get("cx", 0)), int(ext.attrib.get("cy", 0))
                                if w > 0 and h > 0 and (w * h) < slide_area * 0.80:
                                    boxes.append((x, y, x + w, y + h))
                                if x < -cx_max * 0.01 or y < -cy_max * 0.01 or x + w > cx_max * 1.02 or y + h > cy_max * 1.02:
                                    metrics["off_canvas_shapes"] += 1
                                    warnings.append(f"{sname}: shape extends outside slide canvas")
                                over, ratio = _estimate_overflow(sp, w, h)
                                if over:
                                    metrics["text_overflow_boxes"] += 1
                                    warnings.append(f"{sname}: estimated text-box vertical overflow (est/box={ratio:.2f}x)")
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
                                            warnings.append(f"{sname}: overlapping non-background shapes detected")
                            if slide_tiny_runs > 0:
                                metrics["tiny_font_runs"] += slide_tiny_runs
                                warnings.append(f"{sname}: {slide_tiny_runs} tiny font run(s) (<12pt) detected — check legibility")

                    for nname in notes:
                        try:
                            nroot = ET.fromstring(zf.read(nname))
                            ntxt = " ".join(el.text for el in nroot.iter() if el.tag.endswith("}t") and el.text).strip()
                            all_deck_texts.append(ntxt)
                            m_idx = re.search(r"notesSlide(\d+)\.xml$", nname)
                            if m_idx:
                                stxt = slide_text_map.get(f"ppt/slides/slide{m_idx.group(1)}.xml", "").strip()
                                if len(stxt) >= 40 and stxt.lower() in ntxt.lower():
                                    metrics["duplicate_notes_slides"] += 1
                                    warnings.append(f"{nname}: speaker notes duplicate slide text verbatim")
                        except Exception:
                            continue
            except Exception as exc:
                errors.append(f"corrupt pptx archive {pptx_path}: {exc}")

    # Required talk-section coverage check (soft-WARN)
    full_blob = "\n".join(all_deck_texts) + "\n" + json.dumps(output, ensure_ascii=False)
    sec_cov = {name: bool(rx.search(full_blob)) for name, rx in SECTION_PILLARS.items()}
    metrics["section_coverage"] = sec_cov
    missing_secs = [name for name, ok in sec_cov.items() if not ok]
    if missing_secs:
        warnings.append(f"missing_recommended_talk_sections: {missing_secs} — verify problem/method/results/limitations/takeaways coverage")

    # Paper-to-deck coverage audit (soft WARN)
    if materials and materials.is_dir():
        deck_blob = "\n".join(all_deck_texts) + "\n" + json.dumps(output, ensure_ascii=False)
        src_figs, src_nums = _collect_paper_coverage_targets(materials)
        deck_figs = {
            f"{'Table' if m.group(0).lower().startswith('table') else 'Fig'} {m.group(1)}"
            for m in FIG_TABLE_RE.finditer(deck_blob)
        }
        missing_figs = sorted(src_figs - deck_figs)
        metrics["source_fig_table_refs"] = len(src_figs)
        metrics["covered_fig_table_refs"] = len(src_figs & deck_figs)
        if missing_figs:
            warnings.append(f"paper_figures_or_tables_not_referenced_in_deck: {missing_figs[:8]}")
        deck_nums = {re.sub(r"\s+", "", n) for n in SIG_NUM_RE.findall("\n".join(all_deck_texts))}
        if src_nums and deck_nums:
            grounded = sum(1 for n in deck_nums if n in src_nums or n.rstrip("%") in src_nums)
            metrics["deck_number_grounding_ratio"] = round(grounded / len(deck_nums), 3)
            ungrounded = sorted(n for n in deck_nums if n not in src_nums and n.rstrip("%") not in src_nums)
            if ungrounded:
                warnings.append(f"ungrounded_slide_numbers: {ungrounded[:8]} not found verbatim in paper materials (verify derived deltas or source cells)")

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
    parser.add_argument("--budget-seconds", type=int, default=None)
    parser.add_argument("--materials", type=Path, default=None)
    args = parser.parse_args(argv)
    report = audit(args.case, args.output, args.pptx, args.pdf, args.budget_seconds, args.materials)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
