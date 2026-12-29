"""Direct-input inspector for literature quality & risk-of-bias appraisal (stdlib-first)."""
from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s,;)}\]\"'<>]+)", re.I)
ARXIV_RE = re.compile(r"(?:arxiv[:\s/]+|10\.48550/arxiv\.)(\d{4}\.\d{4,5}|[a-z.-]+/\d{7})(v\d+)?", re.I)
DESIGN_PATTERNS = {
    "rct": re.compile(r"\b(?:randomi[sz]ed|double[- ]blind|placebo|allocation concealment|consort|nct\d{8})\b", re.I),
    "observational": re.compile(r"\b(?:cohort|case[- ]control|cross[- ]sectional|observational|confound|propensity|retrospective)\b", re.I),
    "algorithm_benchmark": re.compile(r"\b(?:train(?:ing)?|validation|test set|hyperparameter|random seed|benchmark|ablation|epoch|fine[- ]tun)\b", re.I),
    "systematic_review": re.compile(r"\b(?:prisma|systematic review|meta[- ]analysis|inclusion criteria|forest plot|cohen'?s kappa)\b", re.I),
    "theoretical": re.compile(r"\b(?:theorem|lemma|proof|corollary|proposition|asymptotic)\b", re.I),
}
STAT_RE = re.compile(r"(?:p\s*[<=>]\s*0?\.\d+|95%\s*CI|n\s*=\s*\d+|mean\s*[±:]|std|seed|table\s*\d+|表\s*\d+)", re.I)
COI_FUNDING_RE = re.compile(r"\b(?:conflict(?:s)?\s+of\s+interest|competing\s+interest|funding|funded\s+by|sponsored\s+by|grant|disclos|利益冲突|资助)\b", re.I)
PREREG_RE = re.compile(r"\b(?:NCT\d{8}|ISRCTN\d{5,}|PROSPERO|CRD\d{11}|OSF|pre[- ]?regist\w*|clinicaltrials\.gov|protocol\s+registered)\b", re.I)
TEXT_EXTS = {".txt", ".md", ".markdown", ".rst", ".tex", ".html", ".htm", ".xml", ".json", ".jsonl", ".csv", ".tsv"}


def _extract_pdf_preview(path: Path) -> tuple[str, int, list[int], str]:
    raw = path.read_bytes()
    if b"%PDF-" not in raw[:1024]:
        return "invalid_pdf_signature", 0, [], ""
    if b"/Encrypt" in raw:
        return "encrypted_pdf", 0, [], ""
    try:
        try:
            import pymupdf as fitz  # type: ignore
        except ImportError:
            import fitz  # type: ignore
        with fitz.open(str(path)) as doc:
            if doc.is_encrypted:
                return "encrypted_pdf", 0, [], ""
            pages = [p.get_text("text") for p in doc]
            empty = [i + 1 for i, t in enumerate(pages) if not t.strip()]
            state = "scanned_no_text_layer" if (pages and len(empty) == len(pages)) else (
                "partial_scanned_pages" if empty else "full_text_readable"
            )
            return state, len(pages), empty, "\f".join(pages)
    except Exception:
        pass
    exe = shutil.which("pdftotext")
    if exe:
        try:
            proc = subprocess.run([exe, "-enc", "UTF-8", str(path), "-"], capture_output=True, timeout=20, check=False)
            if proc.returncode == 0:
                text = proc.stdout.decode("utf-8", "replace")
                pages = text.split("\f")
                if pages and not pages[-1].strip():
                    pages = pages[:-1]
                empty = [i + 1 for i, t in enumerate(pages) if not t.strip()]
                state = "scanned_no_text_layer" if (pages and len(empty) == len(pages)) else "full_text_readable"
                return state, len(pages), empty, text
        except (OSError, subprocess.TimeoutExpired):
            pass
    return "pdf_probe_unavailable", 0, [], ""


def _classify_text(text: str) -> dict:
    designs = [name for name, rx in DESIGN_PATTERNS.items() if rx.search(text)]
    dois = sorted({m.group(1).rstrip(".,;)").lower() for m in DOI_RE.finditer(text)})[:5]
    arxivs = sorted({(m.group(1) + (m.group(2) or "")).lower() for m in ARXIV_RE.finditer(text)})[:5]
    stat_hits = len(STAT_RE.findall(text))
    has_methods = bool(re.search(r"(?im)^\s*(?:#+\s*)?(?:\d+\.?\s*)?(?:methods?|experimental|methodology|方法|实验)\b", text))
    has_abstract = bool(re.search(r"(?i)\babstract\b|摘要", text))
    coverage_hint = "full_text_or_extended" if (len(text) > 3500 or has_methods) else (
        "abstract_or_excerpt_only" if (has_abstract or len(text) > 80) else "minimal_or_metadata_only"
    )
    return {
        "characters": len(text),
        "coverage_hint": coverage_hint,
        "design_cues": designs,
        "dois": dois,
        "arxivs": arxivs,
        "stat_and_table_cues": stat_hits,
        "coi_or_funding_cues": len(COI_FUNDING_RE.findall(text)),
        "preregistration_cues": sorted({m.group(0) for m in PREREG_RE.finditer(text)})[:5],
    }


def inspect_evidence_inputs(materials_dir: Path) -> dict:
    """Scan appraisal materials for text coverage (full-text vs abstract-only), study-design cues, and duplicate DOIs."""
    if not materials_dir.is_dir():
        raise ValueError(f"Materials directory not found: {materials_dir}")
    materials_dir = materials_dir.resolve()
    docs: list[dict] = []
    by_doi: dict[str, list[str]] = defaultdict(list)
    limited_access: list[dict] = []

    for p in sorted(materials_dir.rglob("*")):
        if not p.is_file() or p.is_symlink():
            continue
        rel = p.relative_to(materials_dir).as_posix()
        ext = p.suffix.lower()
        raw = p.read_bytes()
        entry: dict = {"path": rel, "ext": ext, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
        text = ""
        if ext == ".pdf":
            state, npages, empty, text = _extract_pdf_preview(p)
            entry.update(access_state=state, total_pages=npages, empty_pages=empty)
            if state != "full_text_readable":
                limited_access.append({"path": rel, "reason": state, "empty_pages": empty})
        elif ext in TEXT_EXTS:
            if b"\x00" in raw[:4096]:
                entry["access_state"] = "corrupt_binary"
                limited_access.append({"path": rel, "reason": "corrupt_binary"})
            else:
                text = raw.decode("utf-8-sig", errors="replace")
                entry["access_state"] = "readable_text"
        else:
            entry["access_state"] = "non_text"
        if text:
            info = _classify_text(text)
            entry.update(info)
            if info["coverage_hint"] != "full_text_or_extended":
                limited_access.append({"path": rel, "reason": info["coverage_hint"]})
            for d in info["dois"]:
                by_doi[d].append(rel)
        docs.append(entry)

    dup_dois = [{"doi": d, "files": sorted(set(fs))} for d, fs in sorted(by_doi.items()) if len(set(fs)) > 1]
    return {
        "materials_root": str(materials_dir),
        "summary": {
            "total_files": len(docs),
            "unique_dois": len(by_doi),
            "duplicate_or_multi_file_dois": len(dup_dois),
            "limited_access_or_excerpt_files": len(limited_access),
        },
        "duplicate_dois": dup_dois,
        "limited_access_alerts": limited_access,
        "documents": docs,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--materials", type=Path, required=True, help="Directory with papers/snapshots to appraise")
    parser.add_argument("--out", type=Path, help="Optional JSON output path")
    args = parser.parse_args(argv)
    try:
        report = inspect_evidence_inputs(args.materials)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"{exc}\n")
    text = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
        print(json.dumps(report["summary"], ensure_ascii=False))
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
