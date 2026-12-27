#!/usr/bin/env python3
"""Direct-input inspector for figure-evidence cases (stdlib-first, optional PIL)."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import struct
import sys
from pathlib import Path
from typing import Any

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff", ".webp"}
TABLE_EXTS = {".csv", ".tsv"}
TEXT_EXTS = {".md", ".txt", ".json", ".xml", ".yaml", ".yml", ".html"}
SKIP_EXTS = {".pyc", ".pyo"}
MISSING_TOKENS = {"", "na", "n/a", "nan", "null", "none", "nd", "n.d.", "-", "--", "—", "…"}
CAPTION_RE = re.compile(r"\b(?:fig(?:ure)?|panel|table|tab)\.?\s*([0-9]+[a-z]?|[A-Z])\b", re.IGNORECASE)
UNIT_RE = re.compile(
    r"\b(?:mV|V|kV|mA|A|uA|µA|nm|µm|um|mm|cm|m|ppm|ppb|ppt|mg/L|µg/mL|ug/mL|g/L|"
    r"mol/L|mM|µM|uM|nM|Hz|kHz|MHz|GHz|cm-1|cm\^-1|eV|keV|MeV|K|°C|degC|s|ms|min|h|hr|%|wt%|vol%)\b"
)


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
        _png_size(raw)
        if ext == ".png"
        else _jpeg_size(raw)
        if ext in {".jpg", ".jpeg"}
        else _gif_size(raw)
        if ext == ".gif"
        else _bmp_size(raw)
        if ext == ".bmp"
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
    except Exception:
        info["pil_available"] = False
    else:
        info["pil_available"] = True
    return info


def _to_float(val: str) -> float | None:
    s = val.strip().replace(",", "")
    if s.lower() in MISSING_TOKENS:
        return None
    s = s.replace("\u2212", "-")
    try:
        return float(s)
    except ValueError:
        return None


def inspect_table(path: Path) -> dict[str, Any]:
    delimiter = "\t" if path.suffix.lower() == ".tsv" else ","
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    rows = list(csv.reader(text.splitlines(), delimiter=delimiter))
    if not rows:
        return {"kind": "table", "rows": 0, "columns": []}
    headers = [h.strip() for h in rows[0]]
    data_rows = rows[1:]
    col_stats: list[dict[str, Any]] = []
    for idx, col in enumerate(headers):
        vals = [r[idx].strip() if idx < len(r) else "" for r in data_rows]
        missing = sum(1 for v in vals if v.lower() in MISSING_TOKENS)
        nums = [x for v in vals if (x := _to_float(v)) is not None]
        entry: dict[str, Any] = {
            "name": col,
            "missing": missing,
            "numeric_count": len(nums),
            "sample": [v for v in vals[:3] if v != ""],
        }
        if nums:
            entry["min"] = min(nums)
            entry["max"] = max(nums)
        col_stats.append(entry)
    return {
        "kind": "table",
        "bytes": path.stat().st_size,
        "sha256_16": _sha256_prefix(path),
        "row_count": len(data_rows),
        "header_count": len(headers),
        "headers": headers,
        "columns": col_stats,
        "detected_units": sorted(set(UNIT_RE.findall(text)))[:20],
    }


def inspect_text(path: Path) -> dict[str, Any]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    info: dict[str, Any] = {
        "kind": "json" if path.suffix.lower() == ".json" else "text",
        "bytes": path.stat().st_size,
        "lines": raw.count("\n") + (1 if raw else 0),
        "chars": len(raw),
        "sha256_16": _sha256_prefix(path),
        "figure_mentions": sorted({m.group(0) for m in CAPTION_RE.finditer(raw)})[:30],
        "detected_units": sorted(set(UNIT_RE.findall(raw)))[:20],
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
    return info


def inspect_dir(root: Path) -> dict[str, Any]:
    if not root.exists():
        raise FileNotFoundError(f"Input path does not exist: {root}")
    files_out: list[dict[str, Any]] = []
    images: list[str] = []
    tables: list[str] = []
    all_fig_mentions: set[str] = set()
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
        elif ext in TABLE_EXTS:
            detail = inspect_table(path)
            tables.append(rel)
        elif ext in TEXT_EXTS:
            detail = inspect_text(path)
            all_fig_mentions.update(detail.get("figure_mentions", []))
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

    warnings: list[str] = []
    if not images:
        warnings.append("no_image_files_found: report missing-pixel gap instead of fabricating plot values")
    fig_refs = sorted(m for m in all_fig_mentions if m.lower().startswith("fig"))
    if len(fig_refs) > len(images) and images:
        warnings.append(
            f"caption_exceeds_images: {len(fig_refs)} figure mentions ({fig_refs[:8]}) vs {len(images)} image file(s); mark unprovided figures as missing pixels"
        )
    if not tables:
        warnings.append("no_csv_or_tsv_tables_found: check JSON/text/markdown for embedded tables")

    return {
        "input_root": str(root),
        "summary": {
            "total_files": len(files_out),
            "image_count": len(images),
            "table_count": len(tables),
            "images": images,
            "tables": tables,
            "figure_mentions": fig_refs[:30],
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
