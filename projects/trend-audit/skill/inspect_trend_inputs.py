"""Direct-input inspector for research frontier & trend analysis corpora (stdlib-first)."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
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
YEAR_RE = re.compile(r"\b((?:19|20)\d{2})\b")
DATE_KEYS = ("year", "pubyear", "publication_year", "online_year", "print_year", "preprint_year", "date", "issued")
VENUE_KEYS = ("venue", "journal", "conference", "booktitle", "source_venue")
GROUP_KEYS = ("group", "lab", "affiliation", "institution", "first_author", "author", "authors")


def _clean_preview(text: str, limit: int = 320) -> str:
    compact = re.sub(r"\s+", " ", text).strip()
    return compact if len(compact) <= limit else compact[:limit].rstrip() + " ...[truncated]"


def _extract_year(val) -> int | None:
    if type(val) is int and 1900 <= val <= 2035:
        return val
    if isinstance(val, str):
        m = YEAR_RE.search(val)
        if m:
            y = int(m.group(1))
            if 1900 <= y <= 2035:
                return y
    if isinstance(val, dict):
        dp = val.get("date-parts")
        if isinstance(dp, list) and dp and isinstance(dp[0], list) and dp[0] and isinstance(dp[0][0], int):
            return dp[0][0]
    return None


def _norm_doi(val) -> str | None:
    if not isinstance(val, str):
        return None
    s = re.sub(r"^(?:doi:\s*|https?://(?:dx\.)?doi\.org/)", "", val.strip(), flags=re.I)
    m = DOI_RE.fullmatch(s)
    return m.group(1).lower() if m else None


def _probe_pdf(path: Path, remaining_s: float) -> tuple[str, int, str]:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        return f"read_error:{exc.__class__.__name__}", 0, ""
    if b"%PDF-" not in raw[:1024]:
        return "invalid_pdf_signature", 0, ""
    if b"/Encrypt" in raw:
        return "encrypted_pdf", 0, ""
    if remaining_s <= 0.5:
        return "time_budget_skipped", 0, ""

    t0 = time.monotonic()
    try:
        try:
            import pymupdf as fitz  # type: ignore
        except ImportError:
            import fitz  # type: ignore
        with fitz.open(str(path)) as doc:
            if doc.is_encrypted:
                return "encrypted_pdf", 0, ""
            total = len(doc)
            chunks: list[str] = []
            inspected = 0
            truncated = False
            for idx in range(total):
                if idx > 0 and (time.monotonic() - t0) >= remaining_s:
                    truncated = True
                    break
                ptxt = doc[idx].get_text("text") or ""
                inspected += 1
                if ptxt.strip():
                    chunks.append(f"[PAGE {idx + 1}]\n{ptxt.strip()}")
            combined = "\n\n".join(chunks)
            if combined.strip():
                return ("readable_pdf_partial_budget" if truncated else "readable_pdf"), total, combined
            return ("sampled_pages_no_text" if (truncated or inspected < total) else "scanned_no_text_layer"), total, ""
    except Exception:
        pass

    exe = shutil.which("pdftotext")
    if exe:
        try:
            proc = subprocess.run(
                [exe, "-enc", "UTF-8", str(path), "-"],
                capture_output=True,
                timeout=max(2.0, min(15.0, remaining_s)),
                check=False,
            )
            if proc.returncode == 0:
                decoded = proc.stdout.decode("utf-8", "replace")
                pages = decoded.split("\f")
                if pages and not pages[-1].strip():
                    pages = pages[:-1]
                labeled = "\n\n".join(f"[PAGE {i + 1}]\n{t.strip()}" for i, t in enumerate(pages) if t.strip())
                return ("readable_pdf" if labeled.strip() else "scanned_no_text_layer"), len(pages), labeled
        except (OSError, subprocess.TimeoutExpired):
            return "pdf_extract_timeout", 0, ""
    return "pdf_probe_unavailable", 0, ""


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


def inspect_trend_inputs(
    materials_dir: Path,
    case_path: Path | None = None,
    cache_dir: Path | None = None,
    time_budget_s: float = 25.0,
) -> dict:
    """Inspect corpus files for year distribution, missing years, date-convention splits, venue/group mix, and duplicate DOIs."""
    if not materials_dir.is_dir():
        raise ValueError(f"Materials directory not found: {materials_dir}")
    materials_dir = materials_dir.resolve()
    deadline = time.monotonic() + max(1.0, time_budget_s)
    files: list[dict] = []
    year_counts: Counter[int] = Counter()
    venue_counts: Counter[str] = Counter()
    group_counts: Counter[str] = Counter()
    missing_year_records = 0
    total_records = 0
    multi_date_conflicts: list[dict] = []
    by_doi: dict[str, list[str]] = defaultdict(list)
    by_sha256: dict[str, list[str]] = defaultdict(list)
    unreadable_alerts: list[dict] = []

    if cache_dir is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)

    def _process_row(row: dict, rel: str, idx: int):
        nonlocal total_records, missing_year_records
        total_records += 1
        lc = {str(k).lower().strip(): v for k, v in row.items()}
        years_found: dict[str, int] = {}
        for k in DATE_KEYS:
            if k in lc and lc[k] not in (None, ""):
                y = _extract_year(lc[k])
                if y is not None:
                    years_found[k] = y
        if years_found:
            primary_y = next(iter(years_found.values()))
            year_counts[primary_y] += 1
            if len(set(years_found.values())) > 1:
                multi_date_conflicts.append({"file": rel, "row": idx, "years": years_found})
        else:
            missing_year_records += 1
        for vk in VENUE_KEYS:
            val = lc.get(vk)
            if isinstance(val, str) and val.strip():
                venue_counts[val.strip()[:80]] += 1
                break
        for gk in GROUP_KEYS:
            val = lc.get(gk)
            if isinstance(val, str) and val.strip():
                group_counts[val.strip()[:80]] += 1
                break
        for dk in ("doi", "citation_doi"):
            d = _norm_doi(lc.get(dk))
            if d:
                by_doi[d].append(f"{rel}#{idx}")
                break

    for p in sorted(materials_dir.rglob("*")):
        if not p.is_file() or p.is_symlink() or "__pycache__" in p.parts:
            continue
        rel = p.relative_to(materials_dir).as_posix()
        ext = p.suffix.lower()
        try:
            raw = p.read_bytes()
        except OSError as exc:
            err_kind = "permission_denied" if isinstance(exc, PermissionError) else f"read_error:{exc.__class__.__name__}"
            unreadable_alerts.append({"path": rel, "reason": err_kind, "detail": str(exc)})
            files.append({"path": rel, "ext": ext, "bytes": None, "sha256": None, "kind": err_kind})
            continue

        digest = hashlib.sha256(raw).hexdigest()
        entry: dict = {"path": rel, "ext": ext, "bytes": len(raw), "sha256": digest}
        if raw:
            by_sha256[digest].append(rel)

        if ext in {".csv", ".tsv"}:
            text = raw.decode("utf-8-sig", errors="replace")
            rows = list(csv.DictReader(io.StringIO(text), delimiter="\t" if ext == ".tsv" else ","))
            entry.update(kind=ext[1:], rows=len(rows), headers=list(rows[0].keys())[:15] if rows else [])
            if rows:
                entry["sample_records"] = [{k: str(v)[:70] for k, v in list(r.items())[:6]} for r in rows[:3]]
            for i, r in enumerate(rows, 1):
                _process_row(r, rel, i)
        elif ext in {".json", ".jsonl"}:
            text = raw.decode("utf-8-sig", errors="replace")
            try:
                data = [json.loads(ln) for ln in text.splitlines() if ln.strip()] if ext == ".jsonl" else json.loads(text)
                items = []
                if isinstance(data, list):
                    items = [x for x in data if isinstance(x, dict)]
                elif isinstance(data, dict):
                    for key in ("records", "items", "results", "papers", "documents", "sources"):
                        if isinstance(data.get(key), list):
                            items = [x for x in data[key] if isinstance(x, dict)]
                            break
                    if not items and isinstance(data.get("message"), dict) and isinstance(data["message"].get("items"), list):
                        items = [x for x in data["message"]["items"] if isinstance(x, dict)]
                    elif not items and isinstance(data.get("resultList"), dict) and isinstance(data["resultList"].get("result"), list):
                        items = [x for x in data["resultList"]["result"] if isinstance(x, dict)]
                entry.update(kind=ext[1:], rows=len(items))
                if items:
                    entry["sample_records"] = [{k: str(v)[:70] for k, v in list(r.items())[:6]} for r in items[:3]]
                for i, r in enumerate(items, 1):
                    _process_row(r, rel, i)
            except json.JSONDecodeError as exc:
                entry.update(kind="invalid_json", error=str(exc))
                unreadable_alerts.append({"path": rel, "reason": "invalid_json", "detail": str(exc)})
        elif ext == ".bib":
            text = raw.decode("utf-8-sig", errors="replace")
            entries = re.findall(r"@\w+\s*\{\s*([^,\s]+)\s*,(.*?)\n\}", text, flags=re.S)
            entry.update(kind="bib", rows=len(entries))
            for i, (key, body) in enumerate(entries, 1):
                ym = re.search(r"year\s*=\s*[\{\"]?(\d{4})", body, re.I)
                dm = re.search(r"doi\s*=\s*[\{\"]([^\}\"]+)[\}\"]", body, re.I)
                vm = re.search(r"(?:journal|booktitle)\s*=\s*[\{\"]([^\}\"]+)[\}\"]", body, re.I)
                _process_row(
                    {"id": key, "year": ym.group(1) if ym else "", "doi": dm.group(1) if dm else "", "venue": vm.group(1) if vm else ""},
                    rel,
                    i,
                )
        elif ext == ".pdf":
            rem = max(0.0, deadline - time.monotonic())
            st, npages, pdf_text = _probe_pdf(p, rem)
            entry.update(kind="pdf", access=st, total_pages=npages)
            if not st.startswith("readable_pdf"):
                unreadable_alerts.append({"path": rel, "reason": st})
            if pdf_text:
                dois = sorted({m.group(1).rstrip(".,;)\"'").lower() for m in DOI_RE.finditer(pdf_text[:3000])})
                years = sorted({int(m.group(1)) for m in YEAR_RE.finditer(pdf_text) if 1900 <= int(m.group(1)) <= 2035})
                entry.update(chars=len(pdf_text), dois_found=len(dois), years_mentioned=years[:10], preview=_clean_preview(pdf_text))
                if cache_dir is not None:
                    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", rel) + ".txt"
                    cpath = cache_dir / safe_name
                    cpath.write_text(pdf_text, encoding="utf-8")
                    entry["cached_text"] = str(cpath)
        elif ext in {".txt", ".md", ".markdown", ".rst"}:
            if b"\x00" in raw[:4096]:
                entry["kind"] = "corrupt_binary"
                unreadable_alerts.append({"path": rel, "reason": "corrupt_binary"})
            else:
                text = raw.decode("utf-8-sig", errors="replace")
                dois = sorted({m.group(1).rstrip(".,;)\"'").lower() for m in DOI_RE.finditer(text)})
                years = sorted({int(m.group(1)) for m in YEAR_RE.finditer(text) if 1900 <= int(m.group(1)) <= 2035})
                entry.update(kind="text", chars=len(text), dois_found=len(dois), years_mentioned=years[:10], preview=_clean_preview(text))
                if cache_dir is not None and len(text) > 1200:
                    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", rel) + ".txt"
                    cpath = cache_dir / safe_name
                    cpath.write_text(text, encoding="utf-8")
                    entry["cached_text"] = str(cpath)
        else:
            entry["kind"] = "other"
        files.append(entry)

    sorted_years = sorted(year_counts.keys())
    year_gaps = []
    if len(sorted_years) >= 2:
        year_gaps = [y for y in range(sorted_years[0], sorted_years[-1] + 1) if y not in year_counts]
    latest_year_lag_alert = None
    if len(sorted_years) >= 3:
        prev_avg = (year_counts[sorted_years[-2]] + year_counts[sorted_years[-3]]) / 2.0
        last_cnt = year_counts[sorted_years[-1]]
        if prev_avg > 0 and last_cnt < 0.65 * prev_avg:
            latest_year_lag_alert = {
                "latest_year": sorted_years[-1],
                "latest_count": last_cnt,
                "prior_two_year_avg": round(prev_avg, 2),
                "note": "Final year dropped >35% vs prior 2-year average; treat as potential indexing-lag truncation before declaring a decline.",
            }
    dup_dois = [{"doi": d, "rows": rs} for d, rs in sorted(by_doi.items()) if len(rs) > 1]
    exact_dups = [{"sha256": h[:16], "files": sorted(fs)} for h, fs in sorted(by_sha256.items()) if len(fs) > 1]

    return {
        "materials_root": str(materials_dir),
        "case_context": _summarize_case_context(materials_dir, case_path),
        "summary": {
            "total_files": len(files),
            "structured_records": total_records,
            "distinct_years": len(sorted_years),
            "year_span": [sorted_years[0], sorted_years[-1]] if sorted_years else None,
            "missing_year_records": missing_year_records,
            "missing_intermediate_years": year_gaps,
            "multi_date_convention_conflicts": len(multi_date_conflicts),
            "duplicate_doi_clusters": len(dup_dois),
            "exact_duplicate_files": len(exact_dups),
            "unreadable_or_limited_files": len(unreadable_alerts),
            "latest_year_indexing_lag_flag": latest_year_lag_alert is not None,
            "trend_evaluable_hint": len(sorted_years) >= 2,
        },
        "year_distribution": {str(y): year_counts[y] for y in sorted_years},
        "top_venues": dict(venue_counts.most_common(10)),
        "top_groups": dict(group_counts.most_common(10)),
        "latest_year_lag_alert": latest_year_lag_alert,
        "multi_date_conflicts": multi_date_conflicts[:20],
        "duplicate_dois": dup_dois[:20],
        "exact_duplicate_files": exact_dups,
        "unreadable_alerts": unreadable_alerts,
        "files": files,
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
    if report.get("year_distribution"):
        lines.append("YEAR_DENOMINATORS: " + json.dumps(report["year_distribution"], ensure_ascii=False))
    if report.get("latest_year_lag_alert"):
        lines.append("INDEXING_LAG_ALERT: " + json.dumps(report["latest_year_lag_alert"], ensure_ascii=False))
    if report.get("top_venues"):
        lines.append("TOP_VENUES: " + json.dumps(report["top_venues"], ensure_ascii=False))
    if report.get("top_groups"):
        lines.append("TOP_GROUPS: " + json.dumps(report["top_groups"], ensure_ascii=False))
    if report.get("multi_date_conflicts"):
        lines.append("MULTI_DATE_CONFLICTS: " + json.dumps(report["multi_date_conflicts"][:5], ensure_ascii=False))
    if report.get("duplicate_dois"):
        lines.append("DUPLICATE_DOIS: " + json.dumps(report["duplicate_dois"][:5], ensure_ascii=False))
    if report.get("unreadable_alerts"):
        lines.append("UNREADABLE_ALERTS: " + json.dumps(report["unreadable_alerts"], ensure_ascii=False))

    lines.append("=== FILES ===")
    for f in report.get("files", []):
        bits = [f"{f['path']} [{f.get('kind')}]"]
        if f.get("access"):
            bits.append(f["access"])
        if f.get("rows") is not None:
            bits.append(f"rows={f['rows']}")
        if f.get("total_pages"):
            bits.append(f"pages={f['total_pages']}")
        if f.get("years_mentioned"):
            bits.append(f"years={f['years_mentioned'][:6]}")
        if f.get("cached_text"):
            bits.append(f"cache={f['cached_text']}")
        lines.append("- " + " | ".join(bits))
        if f.get("headers"):
            lines.append(f"  headers: {f['headers']}")
        if f.get("preview"):
            lines.append(f"  preview: {f['preview']}")

    out = "\n".join(lines) + "\n"
    if len(out) > max_chars:
        out = out[: max_chars - 80].rstrip() + "\n...[BRIEF TRUNCATED — see full inspect.json and cached_text files]\n"
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--materials", type=Path, required=True, help="Directory with trend corpus files")
    parser.add_argument("--case", type=Path, help="Optional path to /input/case.json")
    parser.add_argument("--out", type=Path, help="Optional JSON output path")
    parser.add_argument("--cache-dir", type=Path, help="Optional directory for extracted text cache")
    parser.add_argument("--brief", action="store_true", help="Print compact digest & cache text next to --out")
    parser.add_argument("--time-budget", type=float, default=25.0, help="Global PDF extraction time budget (seconds)")
    args = parser.parse_args(argv)

    cache_dir = args.cache_dir
    if cache_dir is None and args.brief and args.out is not None:
        cache_dir = args.out.parent / "extracted"

    try:
        report = inspect_trend_inputs(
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
