#!/usr/bin/env python3
"""Direct-input inspector for paper-matrix cases (stdlib-first, optional PyMuPDF)."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

DOI_RE = re.compile(r"\b10\.\d{4,9}/[^\s\"'<>),;]+", re.IGNORECASE)
UNIT_RE = re.compile(r"(?<![A-Za-z])(?:mg/L|mmol/L|µM|uM|mA/cm2|mW/cm2|W/m2|eV|nm|µm|um|°C|K|pH|min|hr|h|s|%|F1|RMSE|MAE|AUROC|BLEU|mAP)\b")
TABLE_CAP_RE = re.compile(r"\bTable\s*\d+[A-Za-z]?\b", re.IGNORECASE)
VERSION_ERRATUM_RE = re.compile(r"\b(?:erratum|corrigendum|retracted|preprint|arXiv|supplement|extended\s+version|v\d+)\b", re.IGNORECASE)
PARA_ID_RE = re.compile(r"\b(?:P\d+|para[_-]?\d+|§\s*\d+(?:\.\d+)*)\b")


def _sha256_16(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def _read_pdf_text(path: Path, max_pages: int = 25) -> tuple[str, int | None]:
    try:
        import fitz  # type: ignore

        with fitz.open(str(path)) as doc:
            n_pages = len(doc)
            if doc.is_encrypted:
                return "", n_pages
            return "\n".join((doc[i].get_text("text") or "") for i in range(min(n_pages, max_pages))), n_pages
    except Exception:
        return "", None


def inspect_dir(root: Path) -> dict[str, Any]:
    if not root.exists():
        raise FileNotFoundError(f"Input path does not exist: {root}")
    files_out: list[dict[str, Any]] = []
    warnings: list[str] = []
    all_dois: dict[str, list[str]] = {}
    doc_ids: set[str] = set()
    all_units: set[str] = set()
    version_cues: list[str] = []
    case_summary: dict[str, Any] | None = None

    items = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
    base = root.parent if root.is_file() else root
    for p in items:
        if any(part in {"__pycache__", ".git"} for part in p.parts) or p.suffix.lower() in {".pyc", ".pyo"}:
            continue
        rel = p.relative_to(base).as_posix()
        ext = p.suffix.lower()
        detail: dict[str, Any] = {"path": rel, "bytes": p.stat().st_size, "sha256_16": _sha256_16(p)}
        raw = ""
        if ext in {".json", ".md", ".txt", ".csv", ".tsv"}:
            raw = p.read_text(encoding="utf-8", errors="replace")
            detail["kind"] = "json" if ext == ".json" else "text"
            if ext == ".json":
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
                        for key in ("documents", "papers", "sources"):
                            arr = obj.get(key)
                            if isinstance(arr, list):
                                for item in arr:
                                    if isinstance(item, dict):
                                        did = item.get("source_document_id") or item.get("source_id") or item.get("id")
                                        if did:
                                            doc_ids.add(str(did))
                except Exception as exc:
                    detail["json_error"] = str(exc)
        elif ext == ".pdf":
            detail["kind"] = "pdf"
            raw, n_pages = _read_pdf_text(p)
            if n_pages is not None:
                detail["page_count"] = n_pages
        else:
            detail["kind"] = "other"

        if raw:
            dois = sorted({d.rstrip(".,;:)]}>").lower() for d in DOI_RE.findall(raw)})[:30]
            for d in dois:
                all_dois.setdefault(d, []).append(rel)
            units = sorted({m.group(0) for m in UNIT_RE.finditer(raw)})[:20]
            all_units.update(units)
            tables = sorted({re.sub(r"\s+", " ", m.group(0)).strip() for m in TABLE_CAP_RE.finditer(raw)})[:15]
            paras = sorted({m.group(0) for m in PARA_ID_RE.finditer(raw)})[:15]
            vc = sorted({m.group(0).lower() for m in VERSION_ERRATUM_RE.finditer(raw)})[:8]
            if vc:
                version_cues.append(f"{rel}: {', '.join(vc)}")
            detail.update({
                "chars": len(raw),
                "dois": dois,
                "units_detected": units,
                "table_captions": tables,
                "paragraph_id_samples": paras,
                "version_or_erratum_cues": vc,
            })
        files_out.append(detail)

    shared = {d: fs for d, fs in all_dois.items() if len(fs) > 1}
    if shared:
        warnings.append(f"shared_dois_across_files: {len(shared)} DOI(s) appear in multiple files — check duplicate/version links")
    if version_cues:
        warnings.append(f"version_or_erratum_cues_detected: {version_cues[:6]} — group same-study editions before counting")

    return {
        "input_root": str(root),
        "summary": {
            "total_files": len(files_out),
            "source_document_ids": sorted(doc_ids)[:40],
            "unique_dois": sorted(all_dois.keys())[:40],
            "units_detected": sorted(all_units)[:30],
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
