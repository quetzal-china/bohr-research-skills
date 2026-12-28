#!/usr/bin/env python3
"""Direct-input inspector for research PDF parsing cases (stdlib-first, optional PyMuPDF)."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any


def _sha256_16(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def inspect_pdf(path: Path) -> dict[str, Any]:
    raw = path.read_bytes()
    info: dict[str, Any] = {
        "kind": "pdf",
        "bytes": len(raw),
        "sha256_16": _sha256_16(path),
        "valid_pdf_header": raw.startswith(b"%PDF-"),
    }
    try:
        import fitz  # type: ignore  # PyMuPDF

        with fitz.open(path) as doc:
            info["pymupdf_available"] = True
            info["encrypted"] = bool(doc.is_encrypted)
            info["page_count"] = len(doc)
            if not doc.is_encrypted:
                page_stats = []
                low_text_pages = 0
                replacement_chars = 0
                for idx in range(min(len(doc), 30)):
                    pg = doc[idx]
                    txt = pg.get_text("text") or ""
                    n_chars = len(txt.strip())
                    if n_chars < 40:
                        low_text_pages += 1
                    replacement_chars += txt.count("\ufffd")
                    page_stats.append({
                        "page": idx + 1,
                        "width": round(float(pg.rect.width), 1),
                        "height": round(float(pg.rect.height), 1),
                        "chars": n_chars,
                        "images": len(pg.get_images()),
                    })
                info["pages_sampled"] = len(page_stats)
                info["low_text_pages"] = low_text_pages
                info["replacement_char_count"] = replacement_chars
                info["pages"] = page_stats[:12]
    except Exception:
        info["pymupdf_available"] = False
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
        if ext == ".pdf":
            detail = inspect_pdf(p)
            if not detail.get("valid_pdf_header"):
                warnings.append(f"{rel}: invalid PDF header")
            if detail.get("encrypted"):
                warnings.append(f"{rel}: encrypted PDF — report unreadable/partial honestly")
            if detail.get("low_text_pages", 0) > 0:
                warnings.append(f"{rel}: {detail['low_text_pages']} low-text page(s) — check for scanned/image-only content")
            if detail.get("replacement_char_count", 0) > 0:
                warnings.append(f"{rel}: {detail['replacement_char_count']} Unicode replacement char(s) — inspect font encoding visually")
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
