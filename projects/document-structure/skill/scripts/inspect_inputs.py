#!/usr/bin/env python3
"""Direct-input inspector for research PDF parsing cases with fast layout/two-column/table/caption/equation/garbled-font cues (stdlib-first, optional PyMuPDF)."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

CAPTION_RE = re.compile(r"\b((?:Table|Fig(?:ure)?\.?)\s*\d+[A-Za-z]?)\b", re.IGNORECASE)
CONTINUED_TABLE_RE = re.compile(r"\bTable\s*\d+[A-Za-z]?\s*(?:\(?\s*cont(?:inued|\.)\s*\)?)", re.IGNORECASE)
EQ_NUM_RE = re.compile(r"(?m)(?:^|\s)\((\d{1,3})\)\s*$")
CID_GARBLE_RE = re.compile(r"\(cid:\d+\)")
PUA_RE = re.compile(r"[\uE000-\uF8FF]")
ABSTRACT_RE = re.compile(r"(?m)^\s*(?:abstract|摘\s*要)\b", re.IGNORECASE)
REFERENCES_RE = re.compile(r"(?m)^\s*(?:references|bibliography|参考文献)\b", re.IGNORECASE)


def _sha256_16(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def _import_pymupdf():
    try:
        import pymupdf  # type: ignore
        return pymupdf
    except ImportError:
        import fitz  # type: ignore
        return fitz


def inspect_pdf(path: Path) -> dict[str, Any]:
    raw = path.read_bytes()
    info: dict[str, Any] = {
        "kind": "pdf",
        "bytes": len(raw),
        "sha256_16": _sha256_16(path),
        "valid_pdf_header": raw.startswith(b"%PDF-"),
    }
    try:
        fitz = _import_pymupdf()

        with fitz.open(path) as doc:
            info["pymupdf_available"] = True
            info["encrypted"] = bool(doc.is_encrypted)
            info["page_count"] = len(doc)
            if not doc.is_encrypted:
                page_stats = []
                low_text_pages = 0
                replacement_chars = 0
                cid_garble_hits = 0
                pua_glyph_hits = 0
                two_col_pages: list[int] = []
                captions_found: set[str] = set()
                continued_tables: list[dict[str, Any]] = []
                eq_nums_found: set[str] = set()
                top_bands: Counter[str] = Counter()
                bot_bands: Counter[str] = Counter()
                abstract_page: int | None = None
                references_start_page: int | None = None

                for idx in range(len(doc)):
                    pg = doc[idx]
                    pw, ph = float(pg.rect.width), float(pg.rect.height)
                    txt = pg.get_text("text") or ""
                    n_chars = len(txt.strip())
                    if n_chars < 40:
                        low_text_pages += 1
                    replacement_chars += txt.count("\ufffd")
                    cid_garble_hits += len(CID_GARBLE_RE.findall(txt))
                    pua_glyph_hits += len(PUA_RE.findall(txt))
                    if abstract_page is None and ABSTRACT_RE.search(txt):
                        abstract_page = idx + 1
                    if references_start_page is None and REFERENCES_RE.search(txt):
                        references_start_page = idx + 1
                    for m in CAPTION_RE.finditer(txt):
                        captions_found.add(re.sub(r"\s+", " ", m.group(1)).strip())
                    for m in CONTINUED_TABLE_RE.finditer(txt):
                        continued_tables.append({"page": idx + 1, "cue": m.group(0)})
                    eq_nums_found.update(EQ_NUM_RE.findall(txt))

                    # Fast two-column & running header/footer detection from text blocks
                    blocks = pg.get_text("blocks") or []
                    left_blocks = 0
                    right_blocks = 0
                    for b in blocks:
                        if len(b) < 5 or not isinstance(b[4], str) or not b[4].strip():
                            continue
                        x0, y0, x1, y1, btxt = float(b[0]), float(b[1]), float(b[2]), float(b[3]), b[4].strip()
                        bw = x1 - x0
                        if pw > 0 and bw < 0.52 * pw and y0 > 0.08 * ph and y1 < 0.92 * ph:
                            if x1 <= 0.53 * pw:
                                left_blocks += 1
                            elif x0 >= 0.47 * pw:
                                right_blocks += 1
                        norm_line = re.sub(r"\d+", "#", btxt.splitlines()[0].strip())[:60]
                        if ph > 0 and y1 <= 0.09 * ph and norm_line:
                            top_bands[norm_line] += 1
                        elif ph > 0 and y0 >= 0.91 * ph and norm_line:
                            bot_bands[norm_line] += 1

                    is_two_col = left_blocks >= 2 and right_blocks >= 2
                    if is_two_col:
                        two_col_pages.append(idx + 1)

                    if idx < 20:
                        page_stats.append({
                            "page": idx + 1,
                            "width": round(pw, 1),
                            "height": round(ph, 1),
                            "chars": n_chars,
                            "images": len(pg.get_images()),
                            "two_column": is_two_col,
                        })

                info["pages_sampled"] = len(doc)
                info["low_text_pages"] = low_text_pages
                info["replacement_char_count"] = replacement_chars
                info["cid_garble_count"] = cid_garble_hits
                info["pua_glyph_count"] = pua_glyph_hits
                info["abstract_page"] = abstract_page
                info["references_start_page"] = references_start_page
                info["two_column_pages"] = two_col_pages
                info["captions_detected"] = sorted(captions_found)[:30]
                info["continued_tables_detected"] = continued_tables[:15]
                info["equation_numbers_detected"] = sorted(eq_nums_found, key=lambda x: int(x))[:30]
                info["repeating_headers"] = [k for k, c in top_bands.items() if c >= 3][:6]
                info["repeating_footers"] = [k for k, c in bot_bands.items() if c >= 3][:6]
                info["pages"] = page_stats[:12]
    except Exception:
        info["pymupdf_available"] = False
    return info


def _run_layout_extract(pdf_path: Path, rel: str, extract_dir: Path, time_budget: float) -> dict[str, Any]:
    skill_dir = Path(__file__).resolve().parents[1]
    if str(skill_dir) not in sys.path:
        sys.path.insert(0, str(skill_dir))
    import layout  # type: ignore

    report = layout.extract(pdf_path, engine="pymupdf", time_budget=time_budget)
    if report.get("status") == "unavailable":
        report = layout.extract(pdf_path, engine="auto", time_budget=time_budget)
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", rel.removesuffix(".pdf")).strip("_") or pdf_path.stem
    extract_dir.mkdir(parents=True, exist_ok=True)
    structured = report.get("structure") or layout.build_structured(report)
    summary = layout.compact_summary(structured, report.get("repeating_chrome"))
    struct_path = extract_dir / f"{stem}.structure.json"
    summary_path = extract_dir / f"{stem}.summary.json"
    reading_path = extract_dir / f"{stem}.reading.txt"
    struct_path.write_text(json.dumps(structured, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if report.get("pages"):
        reading_path.write_text("\n".join(layout.transcript(report)) + "\n", encoding="utf-8")
    return {
        "status": report.get("status"),
        "reader": report.get("reader"),
        "structure_json": str(struct_path),
        "summary_json": str(summary_path),
        "reading_txt": str(reading_path) if report.get("pages") else None,
        "counts": (structured.get("self_check") or {}).get("counts", {}),
        "flagged_pages": (structured.get("self_check") or {}).get("flagged_pages", []),
        "layout_methods": (structured.get("self_check") or {}).get("layout_methods", {}),
        "repeating_chrome": report.get("repeating_chrome", []),
    }


def inspect_dir(root: Path, extract_dir: Path | None = None, time_budget: float = 45.0) -> dict[str, Any]:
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
        if ext == ".pdf":
            detail = inspect_pdf(p)
            if not detail.get("valid_pdf_header"):
                warnings.append(f"{rel}: invalid PDF header")
            if detail.get("encrypted"):
                warnings.append(f"{rel}: encrypted PDF — report unreadable/partial honestly")
            if detail.get("low_text_pages", 0) > 0:
                warnings.append(f"{rel}: {detail['low_text_pages']} low-text page(s) — check for scanned/image-only content")
            garble_total = detail.get("replacement_char_count", 0) + detail.get("cid_garble_count", 0) + detail.get("pua_glyph_count", 0)
            if garble_total > 0:
                warnings.append(f"{rel}: {garble_total} garbled/CID/PUA glyph(s) detected — inspect font encoding visually and flag garbled_encoding")
            if detail.get("two_column_pages"):
                warnings.append(f"{rel}: two-column layout detected on page(s) {detail['two_column_pages'][:8]} — preserve column-major reading order")
            if detail.get("continued_tables_detected"):
                warnings.append(f"{rel}: multi-page continued table(s) detected: {detail['continued_tables_detected'][:4]}")
            if extract_dir is not None and detail.get("valid_pdf_header"):
                try:
                    detail["extracted"] = _run_layout_extract(p, rel, extract_dir, time_budget=time_budget)
                except Exception as exc:
                    detail["extract_error"] = str(exc)
                    warnings.append(f"{rel}: layout extraction failed ({exc})")
        elif ext == ".json":
            detail = {"kind": "json", "bytes": p.stat().st_size, "sha256_16": _sha256_16(p)}
            try:
                obj = json.loads(p.read_text(encoding="utf-8", errors="replace"))
                if isinstance(obj, dict) and p.name == "case.json" and "case_id" in obj:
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
            detail = {"kind": "text" if ext in {".md", ".txt", ".csv", ".tsv", ".yaml", ".yml"} else "other", "bytes": p.stat().st_size}
        detail["path"] = rel
        files_out.append(detail)
    return {
        "input_root": str(root),
        "summary": {"total_files": len(files_out), "pdf_count": sum(1 for f in files_out if f["kind"] == "pdf")},
        "case": case_summary,
        "warnings": warnings,
        "files": files_out,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_dir", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--extract-dir", type=Path, default=None, help="If set, run layout.py (PyMuPDF-first) on all valid PDFs and write .structure.json, .summary.json, and .reading.txt")
    parser.add_argument("--time-budget", type=float, default=45.0, help="Per-PDF table-extraction wall-clock budget in seconds (default: 45)")
    args = parser.parse_args(argv)
    try:
        report = inspect_dir(args.input_dir, extract_dir=args.extract_dir, time_budget=args.time_budget)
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
