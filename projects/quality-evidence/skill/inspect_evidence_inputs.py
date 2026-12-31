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
import time

DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s,;)}\]\"'<>]+)", re.I)
ARXIV_RE = re.compile(r"(?:arxiv[:\s/]+|10\.48550/arxiv\.)(\d{4}\.\d{4,5}|[a-z.-]+/\d{7})(v\d+)?", re.I)
DESIGN_PATTERNS = {
    "rct": re.compile(r"\b(?:randomi[sz]ed|double[- ]blind|placebo|allocation concealment|consort|nct\d{8})\b", re.I),
    "observational": re.compile(r"\b(?:cohort|case[- ]control|cross[- ]sectional|observational|confound|propensity|retrospective)\b", re.I),
    "diagnostic": re.compile(r"\b(?:sensitivity|specificity|auroc|roc\s+curve|reference\s+standard|index\s+test|quadas)\b", re.I),
    "algorithm_benchmark": re.compile(r"\b(?:train(?:ing)?|validation|test set|hyperparameter|random seed|benchmark|ablation|epoch|fine[- ]tun)\b", re.I),
    "systematic_review": re.compile(r"\b(?:prisma|systematic review|meta[- ]analysis|inclusion criteria|forest plot|cohen'?s kappa|amstar)\b", re.I),
    "theoretical": re.compile(r"\b(?:theorem|lemma|proof|corollary|proposition|asymptotic)\b", re.I),
}
STAT_RE = re.compile(r"(?:p\s*[<=>]\s*0?\.\d+|95%\s*CI|n\s*=\s*\d+|mean\s*[±:]|std|seed|table\s*\d+|表\s*\d+|attrition|dropout|失访)", re.I)
COI_FUNDING_RE = re.compile(r"\b(?:conflict(?:s)?\s+of\s+interest|competing\s+interest|funding|funded\s+by|sponsored\s+by|grant|disclos|利益冲突|资助)\b", re.I)
PREREG_RE = re.compile(r"\b(?:NCT\d{8}|ISRCTN\d{5,}|PROSPERO|CRD\d{11}|OSF|pre[- ]?regist\w*|clinicaltrials\.gov|protocol\s+registered)\b", re.I)
REF_HEADING_RE = re.compile(r"(?im)^\s*(?:#+\s*)?(?:\d+\.?\s*)?(?:references|bibliography|works\s+cited|参考文献)\s*$")
TEXT_EXTS = {".txt", ".md", ".markdown", ".rst", ".tex", ".html", ".htm", ".xml", ".json", ".jsonl", ".csv", ".tsv"}


def _clean_preview(text: str, limit: int = 340) -> str:
    compact = re.sub(r"\s+", " ", text).strip()
    return compact if len(compact) <= limit else compact[:limit].rstrip() + " ...[truncated]"


def _split_body_and_refs(text: str) -> tuple[str, str]:
    if not text:
        return "", ""
    min_pos = max(200, len(text) // 5)
    for m in REF_HEADING_RE.finditer(text):
        if m.start() >= min_pos:
            return text[: m.start()], text[m.start() :]
    return text, ""


def _extract_signal_snippets(text: str, max_hits: int = 3) -> list[str]:
    snippets: list[str] = []
    seen: set[str] = set()
    for line_no, raw_line in enumerate(text.splitlines(), 1):
        line = raw_line.strip()
        if not line:
            continue
        if STAT_RE.search(line) or COI_FUNDING_RE.search(line) or PREREG_RE.search(line):
            snip = f"L{line_no}: {line[:170]}"
            if snip not in seen:
                seen.add(snip)
                snippets.append(snip)
                if len(snippets) >= max_hits:
                    break
    return snippets


def _extract_pdf_preview(path: Path, remaining_s: float = 20.0) -> tuple[str, int, list[int], str]:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        return f"read_error:{exc.__class__.__name__}", 0, [], ""
    if b"%PDF-" not in raw[:1024]:
        return "invalid_pdf_signature", 0, [], ""
    if b"/Encrypt" in raw:
        return "encrypted_pdf", 0, [], ""
    if remaining_s <= 0.5:
        return "time_budget_skipped", 0, [], ""

    t0 = time.monotonic()
    try:
        try:
            import pymupdf as fitz  # type: ignore
        except ImportError:
            import fitz  # type: ignore
        with fitz.open(str(path)) as doc:
            if doc.is_encrypted:
                return "encrypted_pdf", 0, [], ""
            total = len(doc)
            labeled_pages: list[str] = []
            empty: list[int] = []
            inspected = 0
            truncated_budget = False
            for idx in range(total):
                if idx > 0 and (time.monotonic() - t0) >= remaining_s:
                    truncated_budget = True
                    break
                ptxt = doc[idx].get_text("text") or ""
                inspected += 1
                if ptxt.strip():
                    labeled_pages.append(f"[PAGE {idx + 1}]\n{ptxt.strip()}")
                else:
                    empty.append(idx + 1)
            combined = "\n\n".join(labeled_pages)
            if combined.strip():
                if truncated_budget:
                    state = "partial_budget_readable"
                elif empty:
                    state = "partial_scanned_pages"
                else:
                    state = "full_text_readable"
                return state, total, empty[:20], combined
            if truncated_budget or inspected < total:
                return "sampled_pages_no_text", total, empty[:20], ""
            return "scanned_no_text_layer", total, empty[:20], ""
    except Exception:
        pass

    exe = shutil.which("pdftotext")
    if exe:
        try:
            proc = subprocess.run(
                [exe, "-enc", "UTF-8", str(path), "-"],
                capture_output=True,
                timeout=max(2.0, min(20.0, remaining_s)),
                check=False,
            )
            if proc.returncode == 0:
                text = proc.stdout.decode("utf-8", "replace")
                pages = text.split("\f")
                if pages and not pages[-1].strip():
                    pages = pages[:-1]
                empty = [i + 1 for i, t in enumerate(pages) if not t.strip()]
                labeled = "\n\n".join(f"[PAGE {i + 1}]\n{t.strip()}" for i, t in enumerate(pages) if t.strip())
                state = (
                    "scanned_no_text_layer"
                    if (pages and len(empty) == len(pages))
                    else ("partial_scanned_pages" if empty else "full_text_readable")
                )
                return state, len(pages), empty[:20], labeled
        except (OSError, subprocess.TimeoutExpired):
            return "pdf_extract_timeout", 0, [], ""
    return "pdf_probe_unavailable", 0, [], ""


def _classify_text(text: str) -> dict:
    body_text, ref_text = _split_body_and_refs(text)
    designs = [name for name, rx in DESIGN_PATTERNS.items() if rx.search(body_text)]
    dois = sorted({m.group(1).rstrip(".,;)\"'").lower() for m in DOI_RE.finditer(body_text)})[:5]
    cited_dois = sorted({m.group(1).rstrip(".,;)\"'").lower() for m in DOI_RE.finditer(ref_text)} - set(dois))[:10]
    arxivs = sorted({(m.group(1) + (m.group(2) or "")).lower() for m in ARXIV_RE.finditer(body_text)})[:5]
    stat_hits = len(STAT_RE.findall(body_text))
    has_methods = bool(re.search(r"(?im)^\s*(?:#+\s*)?(?:\d+\.?\s*)?(?:methods?|experimental|methodology|方法|实验)\b", body_text))
    has_abstract = bool(re.search(r"(?i)\babstract\b|摘要", body_text))
    coverage_hint = "full_text_or_extended" if (len(text) > 3500 or has_methods) else (
        "abstract_or_excerpt_only" if (has_abstract or len(text) > 80) else "minimal_or_metadata_only"
    )
    return {
        "characters": len(text),
        "coverage_hint": coverage_hint,
        "design_cues": designs,
        "dois": dois,
        "cited_dois": cited_dois,
        "arxivs": arxivs,
        "stat_and_table_cues": stat_hits,
        "coi_or_funding_cues": len(COI_FUNDING_RE.findall(text)),
        "preregistration_cues": sorted({m.group(0) for m in PREREG_RE.finditer(body_text)})[:5],
        "key_snippets": _extract_signal_snippets(body_text),
        "preview": _clean_preview(body_text, limit=340),
    }


def _summarize_case_context(materials_dir: Path, case_path: Path | None) -> dict:
    ctx: dict = {}
    cand_case = case_path if case_path is not None else (materials_dir.parent / "case.json")
    if cand_case.is_file():
        try:
            case_obj = json.loads(cand_case.read_text(encoding="utf-8-sig"))
            if isinstance(case_obj, dict):
                ctx["case_path"] = str(cand_case)
                ctx["case_id"] = case_obj.get("case_id")
                oc = case_obj.get("output_contract")
                if isinstance(oc, dict):
                    keys = list((oc.get("properties") or oc.get("fields") or oc).keys())
                    ctx["contract_keys"] = keys[:20]
                    if isinstance(oc.get("required"), list):
                        ctx["required_keys"] = oc["required"][:20]
                    elif isinstance(oc.get("required_fields"), list):
                        ctx["required_keys"] = [
                            x["name"] if isinstance(x, dict) and "name" in x else x
                            for x in oc["required_fields"][:20]
                        ]
                elif isinstance(oc, list):
                    ctx["required_keys"] = [
                        x["name"] if isinstance(x, dict) and "name" in x else x for x in oc[:20]
                    ]
        except Exception as exc:
            ctx["case_error"] = str(exc)

    task_md = cand_case.parent / "task.md" if cand_case else (materials_dir.parent / "task.md")
    if task_md.is_file():
        try:
            ctx["task_path"] = str(task_md)
            ctx["task_preview"] = _clean_preview(task_md.read_text(encoding="utf-8-sig", errors="replace"), limit=900)
        except OSError as exc:
            ctx["task_error"] = str(exc)
    return ctx


def inspect_evidence_inputs(
    materials_dir: Path,
    case_path: Path | None = None,
    cache_dir: Path | None = None,
    time_budget_s: float = 25.0,
) -> dict:
    """Scan appraisal materials for text coverage (full-text vs abstract-only), study-design cues, and duplicate DOIs."""
    if not materials_dir.is_dir():
        raise ValueError(f"Materials directory not found: {materials_dir}")
    materials_dir = materials_dir.resolve()
    deadline = time.monotonic() + max(1.0, time_budget_s)
    docs: list[dict] = []
    by_doi: dict[str, list[str]] = defaultdict(list)
    by_cited_doi: dict[str, list[str]] = defaultdict(list)
    by_sha256: dict[str, list[str]] = defaultdict(list)
    limited_access: list[dict] = []

    if cache_dir is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)

    for p in sorted(materials_dir.rglob("*")):
        if not p.is_file() or p.is_symlink() or "__pycache__" in p.parts:
            continue
        rel = p.relative_to(materials_dir).as_posix()
        ext = p.suffix.lower()
        try:
            raw = p.read_bytes()
        except OSError as exc:
            err_state = "permission_denied" if isinstance(exc, PermissionError) else f"read_error:{exc.__class__.__name__}"
            limited_access.append({"path": rel, "reason": err_state, "detail": str(exc)})
            docs.append({"path": rel, "ext": ext, "bytes": None, "sha256": None, "access_state": err_state})
            continue

        digest = hashlib.sha256(raw).hexdigest()
        entry: dict = {"path": rel, "ext": ext, "bytes": len(raw), "sha256": digest}
        if raw:
            by_sha256[digest].append(rel)
        text = ""
        if ext == ".pdf":
            rem = max(0.0, deadline - time.monotonic())
            state, npages, empty, text = _extract_pdf_preview(p, rem)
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
            for d in info["cited_dois"]:
                by_cited_doi[d].append(rel)
            if cache_dir is not None and (ext == ".pdf" or len(text) > 1200):
                safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", rel) + ".txt"
                cache_path = cache_dir / safe_name
                cache_path.write_text(text, encoding="utf-8")
                entry["cached_text"] = str(cache_path)
        docs.append(entry)

    exact_dups = [{"sha256": h[:16], "files": sorted(fs)} for h, fs in sorted(by_sha256.items()) if len(fs) > 1]
    dup_dois = [{"doi": d, "files": sorted(set(fs))} for d, fs in sorted(by_doi.items()) if len(set(fs)) > 1]
    shared_cited = [
        {"doi": d, "files": sorted(set(fs)), "relation": "citation_link_only"}
        for d, fs in sorted(by_cited_doi.items())
        if len(set(fs)) > 1 and d not in by_doi
    ]
    return {
        "materials_root": str(materials_dir),
        "case_context": _summarize_case_context(materials_dir, case_path),
        "summary": {
            "total_files": len(docs),
            "unique_dois": len(by_doi),
            "exact_duplicate_groups": len(exact_dups),
            "duplicate_or_multi_file_dois": len(dup_dois),
            "shared_cited_dois": len(shared_cited),
            "limited_access_or_excerpt_files": len(limited_access),
        },
        "exact_duplicate_files": exact_dups,
        "duplicate_dois": dup_dois,
        "shared_cited_dois": shared_cited[:20],
        "limited_access_alerts": limited_access,
        "documents": docs,
    }


def format_brief(report: dict, max_chars: int = 8000) -> str:
    """Format a compact digest for 1-turn pre-reading (anti-900s timeout)."""
    lines: list[str] = []
    ctx = report.get("case_context") or {}
    if ctx:
        lines.append("=== CASE & CONTRACT ===")
        if ctx.get("case_id") is not None:
            lines.append(f"case_id: {ctx['case_id']}")
        if ctx.get("required_keys"):
            lines.append(f"required_keys: {ctx['required_keys']}")
        elif ctx.get("contract_keys"):
            lines.append(f"contract_keys: {ctx['contract_keys']}")
        if ctx.get("task_preview"):
            lines.append(f"task: {ctx['task_preview']}")

    lines.append("=== SUMMARY ===")
    lines.append(json.dumps(report["summary"], ensure_ascii=False))
    if report.get("exact_duplicate_files"):
        lines.append("EXACT_DUPLICATES: " + json.dumps(report["exact_duplicate_files"], ensure_ascii=False))
    if report.get("duplicate_dois"):
        lines.append("DUPLICATE_PRIMARY_DOIS: " + json.dumps(report["duplicate_dois"], ensure_ascii=False))
    if report.get("limited_access_alerts"):
        lines.append("LIMITED_ACCESS_ALERTS: " + json.dumps(report["limited_access_alerts"], ensure_ascii=False))

    lines.append("=== DOCUMENTS ===")
    for d in report.get("documents", []):
        bits = [f"{d['path']} [{d.get('access_state')}]"]
        if d.get("coverage_hint"):
            bits.append(d["coverage_hint"])
        if d.get("total_pages"):
            bits.append(f"pages={d['total_pages']}")
        if d.get("design_cues"):
            bits.append(f"design={d['design_cues']}")
        if d.get("preregistration_cues"):
            bits.append(f"prereg={d['preregistration_cues'][:2]}")
        if d.get("coi_or_funding_cues"):
            bits.append(f"coi_hits={d['coi_or_funding_cues']}")
        if d.get("cached_text"):
            bits.append(f"cache={d['cached_text']}")
        lines.append("- " + " | ".join(bits))
        if d.get("key_snippets"):
            lines.append(f"  signals: {' ; '.join(d['key_snippets'][:2])}")
        if d.get("preview"):
            lines.append(f"  preview: {d['preview']}")

    out = "\n".join(lines) + "\n"
    if len(out) > max_chars:
        out = out[: max_chars - 80].rstrip() + "\n...[BRIEF TRUNCATED — see full inspect.json and cached_text files]\n"
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--materials", type=Path, required=True, help="Directory with papers/snapshots to appraise")
    parser.add_argument("--case", type=Path, help="Optional path to /input/case.json")
    parser.add_argument("--out", type=Path, help="Optional JSON output path")
    parser.add_argument("--cache-dir", type=Path, help="Optional directory for extracted text cache")
    parser.add_argument("--brief", action="store_true", help="Print compact digest & cache PDF text next to --out")
    parser.add_argument("--time-budget", type=float, default=25.0, help="Global PDF extraction time budget (seconds)")
    args = parser.parse_args(argv)

    cache_dir = args.cache_dir
    if cache_dir is None and args.brief and args.out is not None:
        cache_dir = args.out.parent / "extracted"

    try:
        report = inspect_evidence_inputs(
            args.materials,
            case_path=args.case,
            cache_dir=cache_dir,
            time_budget_s=args.time_budget,
        )
    except (OSError, ValueError) as exc:
        parser.exit(2, f"{exc}\n")

    text = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
        if args.brief:
            sys.stdout.write(format_brief(report))
        else:
            print(json.dumps(report["summary"], ensure_ascii=False))
    else:
        sys.stdout.write(format_brief(report) if args.brief else text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
