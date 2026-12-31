"""Direct-input inspector for multi-step deep research inquiry materials (stdlib-first)."""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s,;)}\]\"'<>]+)", re.I)
ARXIV_RE = re.compile(r"(?:arxiv[:\s/]+|10\.48550/arxiv\.)(\d{4}\.\d{4,5}|[a-z.-]+/\d{7})(v\d+)?", re.I)
CONSTRAINT_RE = re.compile(
    r"(?:constraint|budget|deadline|protocol|must not|forbidden|prospective|proposal|limit|cap|maximum|预算|期限|约束|协议|禁止|提案|上限)",
    re.I,
)
REF_HEADING_RE = re.compile(
    r"(?im)^\s*(?:#+\s*)?(?:\d+\.?\s*)?(?:references|bibliography|works\s+cited|参考文献)\s*$"
)
TEXT_EXTS = {
    ".txt", ".md", ".markdown", ".rst", ".csv", ".tsv", ".json", ".jsonl",
    ".yaml", ".yml", ".bib", ".ris", ".html", ".htm", ".xml", ".tex",
}


def _clean_preview(text: str, limit: int = 360) -> str:
    compact = re.sub(r"\s+", " ", text).strip()
    if len(compact) <= limit:
        return compact
    return compact[:limit].rstrip() + " ...[truncated]"


def _split_body_and_refs(text: str) -> tuple[str, str]:
    """Separate main body from References/Bibliography so shared citations are not merged as same study."""
    if not text:
        return "", ""
    min_pos = max(200, len(text) // 5)
    for m in REF_HEADING_RE.finditer(text):
        if m.start() >= min_pos:
            return text[: m.start()], text[m.start() :]
    return text, ""


def _extract_constraint_snippets(text: str, max_hits: int = 3) -> list[str]:
    snippets: list[str] = []
    seen: set[str] = set()
    for line_no, raw_line in enumerate(text.splitlines(), 1):
        line = raw_line.strip()
        if not line or not CONSTRAINT_RE.search(line):
            continue
        snippet = f"L{line_no}: {line[:180]}"
        if snippet not in seen:
            seen.add(snippet)
            snippets.append(snippet)
            if len(snippets) >= max_hits:
                break
    return snippets


def _probe_pdf(path: Path, remaining_s: float) -> tuple[str, str, dict]:
    """Extract PDF text with page markers under a bounded time budget without false scanned-PDF labels."""
    meta: dict = {"total_pages": 0, "inspected_pages": 0, "empty_pages": []}
    try:
        raw = path.read_bytes()
    except OSError as exc:
        return f"read_error:{exc.__class__.__name__}", "", meta
    if b"%PDF-" not in raw[:1024]:
        return "invalid_pdf_signature", "", meta
    if b"/Encrypt" in raw:
        return "encrypted_pdf", "", meta
    if remaining_s <= 0.5:
        return "time_budget_skipped", "", meta

    t0 = time.monotonic()
    try:
        try:
            import pymupdf as fitz  # type: ignore
        except ImportError:
            import fitz  # type: ignore
        with fitz.open(str(path)) as doc:
            if doc.is_encrypted:
                return "encrypted_pdf", "", meta
            total = len(doc)
            meta["total_pages"] = total
            page_chunks: list[str] = []
            empty_pages: list[int] = []
            inspected = 0
            truncated_by_budget = False
            for idx in range(total):
                if idx > 0 and (time.monotonic() - t0) >= remaining_s:
                    truncated_by_budget = True
                    break
                page_txt = doc[idx].get_text("text") or ""
                inspected += 1
                if page_txt.strip():
                    page_chunks.append(f"[PAGE {idx + 1}]\n{page_txt.strip()}")
                else:
                    empty_pages.append(idx + 1)
            meta["inspected_pages"] = inspected
            meta["empty_pages"] = empty_pages[:20]
            combined = "\n\n".join(page_chunks)
            if combined.strip():
                if truncated_by_budget:
                    return "readable_pdf_partial_budget", combined, meta
                return ("readable_pdf" if not empty_pages else "readable_pdf_with_empty_pages"), combined, meta
            if truncated_by_budget or inspected < total:
                return "sampled_pages_no_text", "", meta
            return "scanned_no_text_layer", "", meta
    except Exception:
        pass

    exe = shutil.which("pdftotext")
    if exe:
        try:
            timeout = max(2.0, min(15.0, remaining_s))
            proc = subprocess.run(
                [exe, "-enc", "UTF-8", str(path), "-"],
                capture_output=True,
                timeout=timeout,
                check=False,
            )
            if proc.returncode == 0:
                decoded = proc.stdout.decode("utf-8", "replace")
                pages = decoded.split("\f")
                if pages and not pages[-1].strip():
                    pages = pages[:-1]
                meta["total_pages"] = len(pages)
                meta["inspected_pages"] = len(pages)
                empty_pages = [i + 1 for i, p_txt in enumerate(pages) if not p_txt.strip()]
                meta["empty_pages"] = empty_pages[:20]
                labeled = "\n\n".join(
                    f"[PAGE {i + 1}]\n{p_txt.strip()}" for i, p_txt in enumerate(pages) if p_txt.strip()
                )
                if labeled.strip():
                    return ("readable_pdf" if not empty_pages else "readable_pdf_with_empty_pages"), labeled, meta
                return "scanned_no_text_layer", "", meta
        except (OSError, subprocess.TimeoutExpired):
            return "pdf_extract_timeout", "", meta
    return "pdf_probe_unavailable", "", meta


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
            t_txt = task_md.read_text(encoding="utf-8-sig", errors="replace")
            ctx["task_path"] = str(task_md)
            ctx["task_preview"] = _clean_preview(t_txt, limit=900)
        except OSError as exc:
            ctx["task_error"] = str(exc)
    return ctx


def inspect_inquiry_inputs(
    materials_dir: Path,
    case_path: Path | None = None,
    cache_dir: Path | None = None,
    time_budget_s: float = 25.0,
) -> dict:
    """Inventory multi-source research files, primary vs cited DOI families, constraint cues, and PDF accessibility."""
    if not materials_dir.is_dir():
        raise ValueError(f"Materials directory not found: {materials_dir}")
    materials_dir = materials_dir.resolve()
    deadline = time.monotonic() + max(1.0, time_budget_s)

    sources: list[dict] = []
    by_primary_doi: dict[str, list[str]] = defaultdict(list)
    by_cited_doi: dict[str, list[str]] = defaultdict(list)
    by_arxiv_base: dict[str, list[tuple[str, str]]] = defaultdict(list)
    by_sha256: dict[str, list[str]] = defaultdict(list)
    unreadable_alerts: list[dict] = []
    constraint_files: list[str] = []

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
            access_err = "permission_denied" if isinstance(exc, PermissionError) else f"read_error:{exc.__class__.__name__}"
            unreadable_alerts.append({"path": rel, "access": access_err, "detail": str(exc)})
            sources.append({"path": rel, "ext": ext, "bytes": None, "sha256": None, "access": access_err})
            continue

        digest = hashlib.sha256(raw).hexdigest()
        entry: dict = {"path": rel, "ext": ext, "bytes": len(raw), "sha256": digest}
        if raw:
            by_sha256[digest].append(rel)
        text = ""

        if ext == ".pdf":
            rem = max(0.0, deadline - time.monotonic())
            st, text, pdf_meta = _probe_pdf(p, rem)
            entry["access"] = st
            entry.update(pdf_meta)
            if not st.startswith("readable_pdf"):
                unreadable_alerts.append({"path": rel, "access": st})
            elif st != "readable_pdf":
                unreadable_alerts.append({"path": rel, "access": st, "empty_pages": pdf_meta.get("empty_pages", [])})
        elif ext in TEXT_EXTS:
            if b"\x00" in raw[:4096]:
                entry["access"] = "corrupt_binary"
                unreadable_alerts.append({"path": rel, "access": "corrupt_binary"})
            else:
                text = raw.decode("utf-8-sig", errors="replace")
                entry["access"] = "readable_text"
                if ext in {".csv", ".tsv"}:
                    rows = list(csv.reader(io.StringIO(text), delimiter="\t" if ext == ".tsv" else ","))
                    entry["rows"] = max(0, len(rows) - 1)
                    entry["headers"] = rows[0][:15] if rows else []
                    if len(rows) > 1:
                        entry["sample_rows"] = [r[:10] for r in rows[1:4]]
                elif ext == ".json":
                    try:
                        obj = json.loads(text)
                        if isinstance(obj, list):
                            entry["rows"] = len(obj)
                            entry["sample_records"] = [
                                {k: str(v)[:80] for k, v in list(it.items())[:6]}
                                for it in obj[:3]
                                if isinstance(it, dict)
                            ]
                        elif isinstance(obj, dict):
                            entry["top_keys"] = sorted(obj.keys())[:15]
                            for list_k in ("records", "items", "papers", "documents", "sources", "results"):
                                if isinstance(obj.get(list_k), list):
                                    entry["rows"] = len(obj[list_k])
                                    break
                    except json.JSONDecodeError as exc:
                        entry["json_error"] = str(exc)
                elif ext == ".jsonl":
                    lines = [ln for ln in text.splitlines() if ln.strip()]
                    entry["rows"] = len(lines)
        else:
            entry["access"] = "other"

        if text:
            body_text, ref_text = _split_body_and_refs(text)
            primary_dois = sorted({m.group(1).rstrip(".,;)\"'").lower() for m in DOI_RE.finditer(body_text)})[:10]
            cited_dois = sorted(
                {m.group(1).rstrip(".,;)\"'").lower() for m in DOI_RE.finditer(ref_text)} - set(primary_dois)
            )[:15]
            arxivs = []
            for m in ARXIV_RE.finditer(body_text):
                base, ver = m.group(1).lower(), (m.group(2) or "").lower()
                arxivs.append(base + ver)
                by_arxiv_base[base].append((ver, rel))
            for d in primary_dois:
                by_primary_doi[d].append(rel)
            for d in cited_dois:
                by_cited_doi[d].append(rel)
            c_hits = len(CONSTRAINT_RE.findall(text))
            c_snips = _extract_constraint_snippets(text)
            if c_hits:
                constraint_files.append(rel)
            entry.update(
                dois=primary_dois,
                cited_dois=cited_dois,
                arxivs=sorted(set(arxivs))[:5],
                constraint_cues=c_hits,
                constraint_snippets=c_snips,
                chars=len(text),
                preview=_clean_preview(text, limit=360),
            )
            if cache_dir is not None and (ext == ".pdf" or len(text) > 1200):
                safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", rel) + ".txt"
                cache_path = cache_dir / safe_name
                cache_path.write_text(text, encoding="utf-8")
                entry["cached_text"] = str(cache_path)
        sources.append(entry)

    exact_duplicate_files = [
        {"sha256": h[:16], "files": sorted(fs)} for h, fs in sorted(by_sha256.items()) if len(fs) > 1
    ]
    shared_doi_families = [
        {"doi": d, "files": sorted(set(fs)), "confidence": "primary_or_body_doi"}
        for d, fs in sorted(by_primary_doi.items())
        if len(set(fs)) > 1
    ]
    shared_cited_dois = [
        {"doi": d, "files": sorted(set(fs)), "relation": "citation_link_only_do_not_auto_merge"}
        for d, fs in sorted(by_cited_doi.items())
        if len(set(fs)) > 1 and d not in by_primary_doi
    ]
    arxiv_version_families = [
        {"arxiv_base": b, "versions": sorted({v or "unversioned" for v, _ in vs}), "files": sorted({f for _, f in vs})}
        for b, vs in sorted(by_arxiv_base.items())
        if len({f for _, f in vs}) > 1 or len({v for _, v in vs}) > 1
    ]

    case_context = _summarize_case_context(materials_dir, case_path)
    return {
        "materials_root": str(materials_dir),
        "case_context": case_context,
        "summary": {
            "total_files": len(sources),
            "unique_dois": len(by_primary_doi),
            "exact_duplicate_groups": len(exact_duplicate_files),
            "shared_doi_families": len(shared_doi_families),
            "shared_cited_dois": len(shared_cited_dois),
            "arxiv_version_families": len(arxiv_version_families),
            "constraint_or_protocol_files": len(constraint_files),
            "unreadable_or_limited_files": len(unreadable_alerts),
        },
        "exact_duplicate_files": exact_duplicate_files,
        "shared_doi_families": shared_doi_families,
        "shared_cited_dois": shared_cited_dois[:20],
        "arxiv_version_families": arxiv_version_families,
        "constraint_files": sorted(constraint_files),
        "unreadable_alerts": unreadable_alerts,
        "sources": sources,
    }


def format_brief(report: dict, max_chars: int = 8000) -> str:
    """Format a compact, budget-capped digest for 1-turn pre-reading (anti-900s timeout)."""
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
    if report.get("shared_doi_families"):
        lines.append("SHARED_PRIMARY_DOI_FAMILIES: " + json.dumps(report["shared_doi_families"], ensure_ascii=False))
    if report.get("arxiv_version_families"):
        lines.append("ARXIV_VERSION_FAMILIES: " + json.dumps(report["arxiv_version_families"], ensure_ascii=False))
    if report.get("shared_cited_dois"):
        lines.append(
            "CITATION_ONLY_SHARED_DOIS (do not auto-merge): "
            + json.dumps(report["shared_cited_dois"][:5], ensure_ascii=False)
        )
    if report.get("unreadable_alerts"):
        lines.append("UNREADABLE_ALERTS: " + json.dumps(report["unreadable_alerts"], ensure_ascii=False))

    lines.append("=== SOURCES ===")
    for s in report.get("sources", []):
        meta_bits = [f"{s['path']} [{s.get('access')}]"]
        if s.get("total_pages"):
            meta_bits.append(f"pages={s['total_pages']}")
        if s.get("rows") is not None:
            meta_bits.append(f"rows={s['rows']}")
        if s.get("dois"):
            meta_bits.append(f"doi={s['dois'][:2]}")
        if s.get("arxivs"):
            meta_bits.append(f"arxiv={s['arxivs'][:2]}")
        if s.get("cached_text"):
            meta_bits.append(f"cache={s['cached_text']}")
        lines.append("- " + " | ".join(meta_bits))
        if s.get("headers"):
            lines.append(f"  headers: {s['headers']}")
        if s.get("constraint_snippets"):
            lines.append(f"  constraints: {' ; '.join(s['constraint_snippets'][:2])}")
        if s.get("preview"):
            lines.append(f"  preview: {s['preview']}")

    out = "\n".join(lines) + "\n"
    if len(out) > max_chars:
        out = out[: max_chars - 80].rstrip() + "\n...[BRIEF TRUNCATED — see full inspect.json and cached_text files]\n"
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--materials", type=Path, required=True, help="Directory with research materials")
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
        report = inspect_inquiry_inputs(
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
