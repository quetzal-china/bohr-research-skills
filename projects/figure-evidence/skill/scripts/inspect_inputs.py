#!/usr/bin/env python3
"""Direct-input quantitative inspector for figure-evidence cases.

Stdlib-first with graceful optional Pillow (PNG plot-box/color-legend summary)
and PyMuPDF (PDF vector/image/text extraction). Zero custom intermediate schema.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import struct
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from typing import Any

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff", ".webp"}
TABLE_EXTS = {".csv", ".tsv"}
TEXT_EXTS = {".md", ".txt", ".json", ".xml", ".yaml", ".yml", ".html"}
SKIP_EXTS = {".pyc", ".pyo"}
MISSING_TOKENS = {"", "na", "n/a", "nan", "null", "none", "nd", "n.d.", "-", "--", "—", "…"}
CAPTION_RE = re.compile(r"\b(?:fig(?:ure)?|panel|table|tab)\.?\s*([0-9]+[a-z]?|[A-Z])\b", re.IGNORECASE)
NUM_RE = re.compile(r"(?<![\w.])[-−+]?\d+(?:\.\d+)?(?:e[-+]?\d+)?\b", re.IGNORECASE)
UNIT_RE = re.compile(
    r"\b(?:mV|V|kV|mA|A|uA|µA|nm|µm|um|mm|cm|m|ppm|ppb|ppt|mg/L|µg/mL|ug/mL|g/L|"
    r"mol/L|mM|µM|uM|nM|Hz|kHz|MHz|GHz|cm-1|cm\^-1|eV|keV|MeV|K|°C|degC|s|ms|min|h|hr|%|wt%|vol%)\b"
)
LOG_AXIS_RE = re.compile(r"(?:\blog(?:10|2)?\b|10\^[-+]?\d+|10[-−+]\d+|\b1e[-+]?\d+\b|对数坐标)", re.I)
DUAL_Y_RE = re.compile(r"(?:\b(?:secondary|right|left)\s+(?:y[- ]?)?axis\b|\bdual[- ]?y\b|\btwinx\b|双纵轴|右纵轴|次坐标轴)", re.I)
ERRBAR_LABEL_RE = re.compile(r"\b(?:SD|SEM|S\.E\.M\.|S\.D\.|SE|95%\s*CI|CI\s*95%?|IQR|interquartile|standard\s+(?:deviation|error))\b|标准差|标准误|置信区间", re.I)
PLUSMINUS_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:±|\+/-)\s*\d+(?:\.\d+)?")
PANEL_RE = re.compile(r"\b(?:panel\s*[A-Za-z]|\([a-z]\)|Fig(?:ure)?\.?\s*\d+[a-z])\b", re.I)
OCR_SWAP_RE = re.compile(r"\b\d+[OlI]\d*\b|\b[OlI]\d+\.\d+\b")


def _sha256_prefix(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def _png_size(raw: bytes) -> tuple[int, int] | None:
    if len(raw) >= 24 and raw[:8] == b"\x89PNG\r\n\x1a\n" and raw[12:16] == b"IHDR":
        return struct.unpack(">II", raw[16:24])
    return None


def _gif_size(raw: bytes) -> tuple[int, int] | None:
    if len(raw) >= 10 and raw[:6] in (b"GIF87a", b"GIF89a"):
        return struct.unpack("<HH", raw[6:10])
    return None


def _bmp_size(raw: bytes) -> tuple[int, int] | None:
    if len(raw) >= 26 and raw[:2] == b"BM":
        w, h = struct.unpack("<ii", raw[18:26])
        return abs(w), abs(h)
    return None


def _jpeg_size(raw: bytes) -> tuple[int, int] | None:
    if len(raw) < 4 or raw[:2] != b"\xff\xd8":
        return None
    i = 2
    while i + 9 < len(raw):
        if raw[i] != 0xFF:
            i += 1
            continue
        marker = raw[i + 1]
        if marker in (0xC0, 0xC1, 0xC2, 0xC3):
            h, w = struct.unpack(">HH", raw[i + 5 : i + 9])
            return w, h
        if marker in (0xD8, 0xD9) or (0xD0 <= marker <= 0xD7):
            i += 2
            continue
        seg_len = struct.unpack(">H", raw[i + 2 : i + 4])[0]
        if seg_len < 2:
            return None
        i += 2 + seg_len
    return None


def _analyze_pil_image(img: Any) -> dict[str, Any]:
    """Extract coarse plot-frame bbox and dominant chromatic colors (curve/legend hints)."""
    out: dict[str, Any] = {}
    rgb = img.convert("RGB")
    w, h = rgb.size
    step = max(1, max(w, h) // 240)
    sw, sh = max(1, w // step), max(1, h // step)
    small = rgb.resize((sw, sh))
    px = small.load()
    row_dark = [0] * sh
    col_dark = [0] * sw
    color_bins: Counter[tuple[int, int, int]] = Counter()
    for y in range(sh):
        for x in range(sw):
            r, g, b = px[x, y]
            if r < 110 and g < 110 and b < 110:
                row_dark[y] += 1
                col_dark[x] += 1
            sat = max(r, g, b) - min(r, g, b)
            if sat >= 45:
                color_bins[(r // 32 * 32 + 16, g // 32 * 32 + 16, b // 32 * 32 + 16)] += 1
    h_lines = [y * step for y, c in enumerate(row_dark) if c >= sw * 0.35]
    v_lines = [x * step for x, c in enumerate(col_dark) if c >= sh * 0.35]
    if len(h_lines) >= 2 and len(v_lines) >= 2:
        out["plot_frame_bbox_hint"] = [min(v_lines), min(h_lines), max(v_lines), max(h_lines)]
    elif h_lines or v_lines:
        out["axis_line_candidates"] = {"horizontal_y": h_lines[:6], "vertical_x": v_lines[:6]}
    if color_bins:
        out["dominant_chromatic_rgb"] = [
            {"rgb": list(rgb_t), "hex": f"#{rgb_t[0]:02x}{rgb_t[1]:02x}{rgb_t[2]:02x}", "sample_px": cnt}
            for rgb_t, cnt in color_bins.most_common(6)
        ]
    return out


def inspect_image(path: Path) -> dict[str, Any]:
    raw = path.read_bytes()
    info: dict[str, Any] = {
        "kind": "image",
        "bytes": len(raw),
        "sha256_16": _sha256_prefix(path),
        "width": None,
        "height": None,
        "mode": None,
    }
    ext = path.suffix.lower()
    size = (
        _png_size(raw) if ext == ".png"
        else _jpeg_size(raw) if ext in {".jpg", ".jpeg"}
        else _gif_size(raw) if ext == ".gif"
        else _bmp_size(raw) if ext == ".bmp"
        else None
    )
    if size:
        info["width"], info["height"] = size
    try:
        from PIL import Image  # type: ignore

        with Image.open(path) as img:
            info["width"], info["height"] = img.size
            info["mode"] = img.mode
            info["format"] = img.format
            if img.info.get("dpi"):
                info["dpi"] = [round(float(x), 2) for x in img.info["dpi"]]
            info.update(_analyze_pil_image(img))
    except Exception:
        info["pil_available"] = False
    else:
        info["pil_available"] = True
    return info


def inspect_svg(path: Path) -> dict[str, Any]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    info: dict[str, Any] = {"kind": "svg", "bytes": path.stat().st_size, "sha256_16": _sha256_prefix(path)}
    if "<!ENTITY" in raw:
        info["xml_blocked"] = True
        return info
    try:
        root = ET.fromstring(raw)
    except Exception as exc:
        info["xml_error"] = str(exc)
        return info
    info["viewBox"] = root.attrib.get("viewBox")
    tags: Counter[str] = Counter()
    texts: list[str] = []
    numeric_ticks: list[str] = []
    for el in root.iter():
        loc = el.tag.split("}")[-1]
        tags[loc] += 1
        if loc == "text":
            t = "".join(el.itertext()).strip()
            if t:
                texts.append(t)
                if re.fullmatch(r"[-−+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?|10[-−+]?\d+", t):
                    numeric_ticks.append(t)
    info["primitive_counts"] = {k: tags[k] for k in ("path", "line", "circle", "rect", "polyline", "polygon", "text") if tags[k]}
    info["text_labels_sample"] = texts[:35]
    info["numeric_tick_candidates"] = numeric_ticks[:30]
    joined_txt = " ".join(texts)
    info["detected_units"] = sorted(set(UNIT_RE.findall(joined_txt)))[:20]
    # Detect log-scale ticks (geometric progression of powers of 10 or explicit log labels)
    pow10 = []
    for t in numeric_ticks:
        try:
            v = float(t.replace("\u2212", "-"))
            if v > 0 and abs(round(math.log10(v)) - math.log10(v)) < 1e-6:
                pow10.append(round(math.log10(v)))
        except ValueError:
            pass
    info["log_axis_cues"] = bool(LOG_AXIS_RE.search(joined_txt) or len(set(pow10)) >= 3)
    # Detect dual-y cues from text or right-side vertical axis ticks
    info["dual_y_cues"] = bool(DUAL_Y_RE.search(joined_txt))
    return info


def inspect_pdf(path: Path) -> dict[str, Any]:
    raw = path.read_bytes()
    info: dict[str, Any] = {"kind": "pdf", "bytes": len(raw), "sha256_16": _sha256_prefix(path), "valid_pdf_header": raw.startswith(b"%PDF-")}
    try:
        import fitz  # type: ignore

        with fitz.open(path) as doc:
            info["pymupdf_available"] = True
            info["page_count"] = len(doc)
            pages = []
            for idx in range(min(len(doc), 15)):
                pg = doc[idx]
                txt = pg.get_text("text") or ""
                pages.append({
                    "page": idx + 1,
                    "images": len(pg.get_images()),
                    "drawings": len(pg.get_drawings()),
                    "chars": len(txt),
                    "fig_mentions": sorted({m.group(0) for m in CAPTION_RE.finditer(txt)})[:10],
                })
            info["pages"] = pages
    except Exception:
        info["pymupdf_available"] = False
    return info


def _to_float(val: str) -> float | None:
    s = val.strip().replace(",", "").replace("\u2212", "-")
    if s.lower() in MISSING_TOKENS:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def inspect_table(path: Path) -> tuple[dict[str, Any], set[str]]:
    delimiter = "\t" if path.suffix.lower() == ".tsv" else ","
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    rows = list(csv.reader(text.splitlines(), delimiter=delimiter))
    if not rows:
        return {"kind": "table", "rows": 0, "columns": []}, set()
    headers = [h.strip() for h in rows[0]]
    data_rows = rows[1:]
    col_stats: list[dict[str, Any]] = []
    table_nums: set[str] = set()
    for idx, col in enumerate(headers):
        vals = [r[idx].strip() if idx < len(r) else "" for r in data_rows]
        missing = sum(1 for v in vals if v.lower() in MISSING_TOKENS)
        nums = []
        for v in vals:
            x = _to_float(v)
            if x is not None:
                nums.append(x)
                table_nums.add(v.replace("\u2212", "-"))
        entry: dict[str, Any] = {"name": col, "missing": missing, "numeric_count": len(nums), "sample": [v for v in vals[:3] if v != ""]}
        if nums:
            entry["min"] = min(nums)
            entry["max"] = max(nums)
        col_stats.append(entry)
    return (
        {
            "kind": "table",
            "bytes": path.stat().st_size,
            "sha256_16": _sha256_prefix(path),
            "row_count": len(data_rows),
            "header_count": len(headers),
            "headers": headers,
            "columns": col_stats,
            "detected_units": sorted(set(UNIT_RE.findall(text)))[:20],
        },
        table_nums,
    )


def inspect_text(path: Path) -> tuple[dict[str, Any], list[str]]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    nums = [m.group(0).replace("\u2212", "-") for m in NUM_RE.finditer(raw) if len(m.group(0)) <= 12]
    info: dict[str, Any] = {
        "kind": "json" if path.suffix.lower() == ".json" else "text",
        "bytes": path.stat().st_size,
        "lines": raw.count("\n") + (1 if raw else 0),
        "chars": len(raw),
        "sha256_16": _sha256_prefix(path),
        "figure_mentions": sorted({m.group(0) for m in CAPTION_RE.finditer(raw)})[:30],
        "panel_mentions": sorted({m.group(0) for m in PANEL_RE.finditer(raw)})[:20],
        "detected_units": sorted(set(UNIT_RE.findall(raw)))[:20],
        "log_axis_cues": bool(LOG_AXIS_RE.search(raw)),
        "dual_y_cues": bool(DUAL_Y_RE.search(raw)),
        "error_bar_types": sorted({m.group(0).strip() for m in ERRBAR_LABEL_RE.finditer(raw)})[:10],
        "unlabeled_plusminus_cues": bool(PLUSMINUS_RE.search(raw) and not ERRBAR_LABEL_RE.search(raw)),
        "ocr_digit_swap_suspects": sorted(set(OCR_SWAP_RE.findall(raw)))[:10],
    }
    if path.suffix.lower() == ".json":
        try:
            obj = json.loads(raw)
            if isinstance(obj, dict):
                info["top_keys"] = sorted(obj.keys())[:30]
                if "case_id" in obj:
                    info["case_id"] = obj["case_id"]
                if "output_contract" in obj:
                    oc = obj["output_contract"]
                    info["output_contract_keys"] = (
                        sorted(oc.keys()) if isinstance(oc, dict) else list(oc) if isinstance(oc, list) else type(oc).__name__
                    )
            elif isinstance(obj, list):
                info["list_len"] = len(obj)
        except Exception as exc:
            info["json_error"] = str(exc)
    return info, nums


def inspect_dir(root: Path) -> dict[str, Any]:
    if not root.exists():
        raise FileNotFoundError(f"Input path does not exist: {root}")
    files_out: list[dict[str, Any]] = []
    images: list[str] = []
    svgs: list[str] = []
    tables: list[str] = []
    all_fig_mentions: set[str] = set()
    table_nums: set[str] = set()
    text_decimals: set[str] = set()
    case_summary: dict[str, Any] | None = None

    candidates = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
    base = root.parent if root.is_file() else root
    for path in candidates:
        if any(part in {"__pycache__", ".git"} for part in path.parts) or path.suffix.lower() in SKIP_EXTS:
            continue
        rel = path.relative_to(base).as_posix()
        ext = path.suffix.lower()
        if ext in IMAGE_EXTS:
            detail = inspect_image(path)
            images.append(rel)
        elif ext == ".svg":
            detail = inspect_svg(path)
            svgs.append(rel)
        elif ext == ".pdf":
            detail = inspect_pdf(path)
        elif ext in TABLE_EXTS:
            detail, tnums = inspect_table(path)
            table_nums.update(tnums)
            tables.append(rel)
        elif ext in TEXT_EXTS:
            detail, nums = inspect_text(path)
            all_fig_mentions.update(detail.get("figure_mentions", []))
            if path.name not in {"case.json"}:
                text_decimals.update(n for n in nums if "." in n)
            if path.name == "case.json" and "case_id" in detail:
                case_summary = {
                    "path": rel,
                    "case_id": detail.get("case_id"),
                    "output_contract_keys": detail.get("output_contract_keys"),
                }
        else:
            detail = {"kind": "binary_or_other", "bytes": path.stat().st_size, "sha256_16": _sha256_prefix(path)}
        detail["path"] = rel
        files_out.append(detail)

    # Quantitative figure-table-text cross-check: decimal values in text absent from CSV/TSV tables
    unmatched_text_decimals = sorted(text_decimals - table_nums)[:25] if (table_nums and text_decimals) else []
    warnings: list[str] = []
    if not images and not svgs:
        warnings.append("no_image_files_found: report missing-pixel gap instead of fabricating plot values")
    fig_refs = sorted(m for m in all_fig_mentions if m.lower().startswith("fig"))
    if len(fig_refs) > len(images) + len(svgs) and (images or svgs):
        warnings.append(
            f"caption_exceeds_images: {len(fig_refs)} figure mentions ({fig_refs[:8]}) vs {len(images) + len(svgs)} figure file(s); mark unprovided figures as missing pixels"
        )
    if not tables:
        warnings.append("no_csv_or_tsv_tables_found: check JSON/text/markdown for embedded tables")
    if unmatched_text_decimals:
        warnings.append(f"text_decimals_absent_from_tables: {unmatched_text_decimals[:10]} — verify directly against plot/captions")
    if any(f.get("dual_y_cues") for f in files_out):
        warnings.append("dual_y_axis_detected: verify each curve/series is read against its assigned left vs right y-axis")
    if any(f.get("log_axis_cues") for f in files_out):
        warnings.append("log_axis_detected: read values on log scale (never interpolate linearly between log decades)")
    if any(f.get("unlabeled_plusminus_cues") for f in files_out):
        warnings.append("unlabeled_error_bar_type: +/- values found without explicit SD vs SEM vs 95% CI definition")
    ocr_swaps = sorted({tok for f in files_out for tok in f.get("ocr_digit_swap_suspects", [])})
    if ocr_swaps:
        warnings.append(f"ocr_digit_swap_suspects: {ocr_swaps[:8]} — inspect original figure/table image")

    return {
        "input_root": str(root),
        "summary": {
            "total_files": len(files_out),
            "image_count": len(images),
            "svg_count": len(svgs),
            "table_count": len(tables),
            "images": images,
            "svgs": svgs,
            "tables": tables,
            "figure_mentions": fig_refs[:30],
        },
        "cross_check": {
            "table_numeric_count": len(table_nums),
            "text_decimal_count": len(text_decimals),
            "text_decimals_not_in_tables": unmatched_text_decimals,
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
