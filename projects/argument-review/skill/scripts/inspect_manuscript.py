"""Direct-input full-manuscript inspector (stdlib-first, optional pymupdf/pdftotext PDF extraction)."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

SECTION_RE = re.compile(
    r"(?im)^(?:#{1,4}\s+|(?:\d+(?:\.\d+)*\.?\s+))?"
    r"(abstract|introduction|background|related work|methods?|materials and methods|methodology|"
    r"experimental(?: setup)?|results?(?:\s+and\s+discussion)?|discussion|limitations?|conclusions?|"
    r"appendix|supplementary|references|bibliography|摘要|引言|绪论|方法|实验|结果|讨论|局限|结论|附录|参考文献)\b.*$"
)
FIG_TAB_RE = re.compile(r"\b(?:Fig(?:ure)?\.?|Table|Tab\.?|Appendix|Supplementary\s+(?:Fig|Table))\s*[A-Z]?\d+[a-z]?\b|(?:图|表|附表|附图)\s*[A-Z]?\d+", re.I)
CAUSAL_STRONG_RE = re.compile(
    r"\b(?:proves?|proved|demonstrates?|demonstrated|causes?|caused|guarantees?|universally|all\s+\w+|always|never|confirms?)\b"
    r"|(?:证明|必然|导致|所有|完全|显著提高|显著降低|缩短所有)",
    re.I,
)
HEDGE_LIMIT_RE = re.compile(
    r"\b(?:limitation|however|although|except|observational|cross-sectional|correlat|associat|may|might|could|tentative|hypothesis|control group)\b"
    r"|(?:局限|然而|尽管|例外|相关|观察性|未干预|假设|对照组|可能)",
    re.I,
)
SUBGROUP_PHACK_RE = re.compile(
    r"\b(?:subgroup|post[- ]hoc|exploratory\s+analysis|marginally\s+significant|trend\s+toward\s+significance|uncorrected|without\s+correction|p\s*=\s*0\.0[45]\d*|bonferroni|fdr|multiple\s+comparisons?)\b"
    r"|(?:亚组|事后分析|边缘显著|多重比较)",
    re.I,
)
CONTROL_BASE_RE = re.compile(
    r"\b(?:control\s+group|negative\s+control|baseline|placebo|sham|vehicle|ablation|randomized|benchmark)\b"
    r"|(?:阴性对照|对照组|基线|安慰剂|消融|随机)",
    re.I,
)
SAMPLE_N_RE = re.compile(r"\b(?:total|overall|entire\s+cohort|full\s+cohort)\b[^.\n]{0,40}\b[nN]\s*=\s*(\d{2,6})\b|\b[nN]\s*=\s*(\d{2,6})\b[^.\n]{0,25}\b(?:in\s+total|total\s+patients|total\s+samples|overall\s+cohort)\b", re.I)
SUBGROUP_EXCLUDE_RE = re.compile(r"\b(?:subgroup|subset|arm|control\s+group|placebo|treated|excluded|dropout|lost\s+to\s+follow)\b", re.I)
NUM_STAT_RE = re.compile(r"(?:[−\-+]?\d+(?:[.,]\d+)?(?:\s*%|\s*±\s*\d+(?:\.\d+)?)|p\s*[<=>]\s*0?\.\d+|n\s*=\s*\d+|95%\s*CI)", re.I)
TEXT_EXTS = {".txt", ".md", ".markdown", ".rst", ".tex", ".html", ".htm", ".xml", ".json", ".jsonl", ".csv", ".tsv"}


def _extract_pdf_pages(path: Path) -> tuple[str, list[str], list[int]]:
    """Return (state, pages_text, empty_page_numbers_1idx)."""
    raw = path.read_bytes()
    if b"%PDF-" not in raw[:1024]:
        return "invalid_pdf_signature", [], []
    if b"/Encrypt" in raw:
        return "encrypted_pdf", [], []
    try:
        try:
            import pymupdf as fitz  # type: ignore
        except ImportError:
            import fitz  # type: ignore
        with fitz.open(str(path)) as doc:
            if doc.is_encrypted:
                return "encrypted_pdf", [], []
            pages = [page.get_text("text") for page in doc]
            empty = [i + 1 for i, txt in enumerate(pages) if not txt.strip()]
            state = "scanned_no_text_layer" if (pages and len(empty) == len(pages)) else (
                "partial_scanned_pages" if empty else "extracted_pymupdf"
            )
            return state, pages, empty
    except Exception:
        pass
    exe = shutil.which("pdftotext")
    if exe:
        try:
            proc = subprocess.run([exe, "-enc", "UTF-8", str(path), "-"], capture_output=True, timeout=30, check=False)
            if proc.returncode == 0:
                text = proc.stdout.decode("utf-8", "replace")
                pages = text.split("\f")
                if pages and not pages[-1].strip():
                    pages = pages[:-1]
                empty = [i + 1 for i, txt in enumerate(pages) if not txt.strip()]
                state = "scanned_no_text_layer" if (pages and len(empty) == len(pages)) else (
                    "partial_scanned_pages" if empty else "extracted_pdftotext"
                )
                return state, pages, empty
        except (OSError, subprocess.TimeoutExpired):
            pass
    return "pdf_extraction_unavailable", [], []


def _analyze_text(text: str) -> dict:
    lines = text.splitlines()
    sections = []
    for idx, ln in enumerate(lines, 1):
        s = ln.strip()
        if s and len(s) <= 100 and SECTION_RE.match(s):
            sections.append({"line": idx, "heading": s})
    fig_tabs = sorted({m.group(0).strip() for m in FIG_TAB_RE.finditer(text)})[:40]
    strong_lines = []
    hedge_lines = []
    stat_lines = []
    subgroup_lines = []
    control_lines = []
    total_n_mentions: list[dict] = []

    for idx, ln in enumerate(lines, 1):
        s = ln.strip()
        if not s:
            continue
        if CAUSAL_STRONG_RE.search(s) and len(strong_lines) < 25:
            strong_lines.append({"line": idx, "snippet": s[:140]})
        if HEDGE_LIMIT_RE.search(s) and len(hedge_lines) < 25:
            hedge_lines.append({"line": idx, "snippet": s[:140]})
        if NUM_STAT_RE.search(s) and len(stat_lines) < 30:
            stat_lines.append({"line": idx, "snippet": s[:140]})
        if SUBGROUP_PHACK_RE.search(s) and len(subgroup_lines) < 20:
            subgroup_lines.append({"line": idx, "snippet": s[:140]})
        if CONTROL_BASE_RE.search(s) and len(control_lines) < 20:
            control_lines.append({"line": idx, "snippet": s[:140]})
        for m in SAMPLE_N_RE.finditer(s):
            if not SUBGROUP_EXCLUDE_RE.search(m.group(0)):
                n_val = int(m.group(1) or m.group(2))
                total_n_mentions.append({"line": idx, "n": n_val, "snippet": s[:120]})

    # Detect explicit total/overall cohort N discrepancies (never trigger on subgroup/arm counts)
    internal_discrepancies: list[dict] = []
    distinct_total_ns = sorted({m["n"] for m in total_n_mentions})
    if len(distinct_total_ns) >= 2:
        internal_discrepancies.append({
            "kind": "conflicting_total_sample_size_n",
            "values": distinct_total_ns[:8],
            "verify_note": "Verify same population, study version, and inclusion stage before reporting as contradiction.",
            "mentions": total_n_mentions[:6],
        })

    return {
        "characters": len(text),
        "lines": len(lines),
        "segments_formfeed": text.count("\f") + 1,
        "sections": sections[:40],
        "figures_and_tables": fig_tabs,
        "strong_claim_cues_count": len(strong_lines),
        "strong_claim_cues": strong_lines[:15],
        "hedge_and_limitation_cues_count": len(hedge_lines),
        "subgroup_or_multiple_testing_cues_count": len(subgroup_lines),
        "subgroup_or_multiple_testing_cues": subgroup_lines[:10],
        "control_and_baseline_cues_count": len(control_lines),
        "numeric_stat_lines_count": len(stat_lines),
        "internal_numeric_discrepancies": internal_discrepancies,
    }


def inspect_manuscript(materials_dir: Path, extract_dir: Path | None = None) -> dict:
    """Inspect full scientific manuscripts (text/PDF), extract page-delimited text, and index structure."""
    if not materials_dir.is_dir():
        raise ValueError(f"Materials directory not found: {materials_dir}")
    materials_dir = materials_dir.resolve()
    if extract_dir is not None:
        extract_dir.mkdir(parents=True, exist_ok=True)

    documents: list[dict] = []
    unreadable_or_scanned: list[dict] = []

    for path in sorted(materials_dir.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        rel = path.relative_to(materials_dir).as_posix()
        raw = path.read_bytes()
        entry: dict = {
            "path": rel, "ext": path.suffix.lower(), "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
        ext = path.suffix.lower()
        if ext == ".pdf":
            state, pages, empty_pages = _extract_pdf_pages(path)
            entry.update(state=state, total_pages=len(pages), empty_pages=empty_pages)
            if state in {"invalid_pdf_signature", "encrypted_pdf", "scanned_no_text_layer", "pdf_extraction_unavailable"}:
                unreadable_or_scanned.append({"path": rel, "state": state, "empty_pages": empty_pages})
            elif empty_pages:
                unreadable_or_scanned.append({"path": rel, "state": state, "empty_pages": empty_pages})
            if pages:
                full_text = "\f".join(pages)
                entry["structure"] = _analyze_text(full_text)
                if extract_dir is not None:
                    safe_name = rel.replace("/", "__") + ".txt"
                    out_txt = extract_dir / safe_name
                    out_txt.write_text(full_text, encoding="utf-8")
                    entry["extracted_text_path"] = str(out_txt)
        elif ext in TEXT_EXTS:
            if b"\x00" in raw[:4096]:
                entry["state"] = "binary_or_corrupt"
                unreadable_or_scanned.append({"path": rel, "state": "binary_or_corrupt"})
            else:
                try:
                    text = raw.decode("utf-8-sig")
                    entry["state"] = "readable_utf8"
                except UnicodeDecodeError:
                    text = raw.decode("gb18030", errors="replace")
                    entry["state"] = "non_utf8_fallback"
                entry["structure"] = _analyze_text(text)
        else:
            entry["state"] = "unsupported_or_binary"
        documents.append(entry)

    return {
        "materials_root": str(materials_dir),
        "summary": {
            "total_files": len(documents),
            "readable_documents": sum(1 for d in documents if "structure" in d),
            "pdf_files": sum(1 for d in documents if d["ext"] == ".pdf"),
            "unreadable_or_scanned_alerts": len(unreadable_or_scanned),
        },
        "unreadable_or_scanned": unreadable_or_scanned,
        "documents": documents,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--materials", type=Path, required=True, help="Directory with manuscript and supporting files")
    parser.add_argument("--extract-dir", type=Path, help="Optional directory to write page-delimited UTF-8 PDF extracts")
    parser.add_argument("--out", type=Path, help="Optional JSON output path")
    args = parser.parse_args(argv)
    try:
        report = inspect_manuscript(args.materials, args.extract_dir)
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
