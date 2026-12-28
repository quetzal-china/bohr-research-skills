"""Direct-input corpus inspector for systematic reviews (stdlib-first, optional pymupdf/pdftotext)."""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import unicodedata

DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s,;)}\]\"'<>]+)", re.I)
ARXIV_RE = re.compile(r"(?:arxiv[:\s/]+|10\.48550/arxiv\.)(\d{4}\.\d{4,5}|[a-z.-]+/\d{7})(v\d+)?", re.I)
ARXIV_BARE_RE = re.compile(r"\b(\d{4}\.\d{4,5}|[a-z.-]+/\d{7})(v\d+)?\b", re.I)
TRIAL_RE = re.compile(r"\b(NCT\d{8}|ISRCTN\d{5,}|ChiCTR[A-Za-z0-9\-]{6,}|CRD\d{11})\b", re.I)
ERRATUM_RE = re.compile(r"^(?:erratum|corrigendum|correction(?:\s+to)?|retraction)\b", re.I)
PREPRINT_HINTS = ("arxiv", "biorxiv", "medrxiv", "chemrxiv", "ssrn", "preprint")


def _norm_title(title: str) -> str:
    clean = ERRATUM_RE.sub("", unicodedata.normalize("NFKC", str(title or "")).strip())
    return " ".join(re.findall(r"[^\W_]+", clean.casefold()))


def _norm_doi(val) -> str | None:
    if not isinstance(val, str):
        return None
    s = re.sub(r"^(?:doi:\s*|https?://(?:dx\.)?doi\.org/)", "", val.strip(), flags=re.I)
    m = DOI_RE.fullmatch(s)
    return m.group(1).lower() if m else None


def _probe_pdf(path: Path) -> tuple[str, str]:
    raw = path.read_bytes()
    if b"%PDF-" not in raw[:1024]:
        return "invalid_pdf_signature", ""
    if b"/Encrypt" in raw:
        return "encrypted_pdf", ""
    try:
        try:
            import pymupdf as fitz  # type: ignore
        except ImportError:
            import fitz  # type: ignore
        with fitz.open(str(path)) as doc:
            if doc.is_encrypted:
                return "encrypted_pdf", ""
            snippet = "\n".join(doc[i].get_text("text") for i in range(min(2, len(doc))))[:5000]
            return ("text_readable" if snippet.strip() else "scanned_no_text_layer"), snippet
    except Exception:
        pass
    exe = shutil.which("pdftotext")
    if exe:
        try:
            proc = subprocess.run([exe, "-f", "1", "-l", "2", "-enc", "UTF-8", str(path), "-"],
                                  capture_output=True, timeout=10, check=False)
            if proc.returncode == 0:
                snippet = proc.stdout.decode("utf-8", "replace")[:5000]
                return ("text_readable" if snippet.strip() else "scanned_no_text_layer"), snippet
        except (OSError, subprocess.TimeoutExpired):
            pass
    return "pdf_probe_unavailable", ""


def _parse_bib(text: str, rel: str) -> list[dict]:
    out = []
    for m in re.finditer(r"@(\w+)\s*\{\s*([^,\s]+)\s*,(.*?)\n\}", text, flags=re.S):
        key, body = m.group(2), m.group(3)
        fields = {}
        for fm in re.finditer(r"(\w+)\s*=\s*(?:\{((?:[^{}]|\{[^{}]*\})*)\}|\"([^\"]*)\"|(\d+))", body):
            fields[fm.group(1).lower()] = (fm.group(2) or fm.group(3) or fm.group(4) or "").strip()
        out.append({
            "source_file": rel, "record_id": key,
            "title": re.sub(r"[{}]", "", fields.get("title", "")),
            "year": fields.get("year"), "doi": _norm_doi(fields.get("doi")),
            "arxiv": fields.get("eprint") or "", "venue": fields.get("journal") or fields.get("booktitle") or "",
            "raw_text": body,
        })
    return out


def _parse_ris(text: str, rel: str) -> list[dict]:
    out, cur = [], defaultdict(list)
    idx = 0
    for line in text.splitlines():
        if re.match(r"^ER\s*-", line):
            if cur:
                idx += 1
                out.append({
                    "source_file": rel,
                    "record_id": (cur.get("ID") or [f"ris-{idx}"])[0],
                    "title": (cur.get("TI") or cur.get("T1") or [""])[0],
                    "year": (cur.get("PY") or cur.get("Y1") or [""])[0][:4],
                    "doi": _norm_doi((cur.get("DO") or [""])[0]),
                    "venue": (cur.get("JO") or cur.get("T2") or [""])[0],
                    "raw_text": " ".join(v for vals in cur.values() for v in vals),
                })
                cur = defaultdict(list)
            continue
        m = re.match(r"^([A-Z0-9]{2})\s*-\s*(.*)$", line)
        if m:
            cur[m.group(1)].append(m.group(2).strip())
    return out


def _extract_records_from_file(path: Path, rel: str) -> tuple[dict, list[dict]]:
    ext = path.suffix.lower()
    raw = path.read_bytes()
    info: dict = {"path": rel, "ext": ext, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
    records: list[dict] = []

    if ext == ".pdf":
        state, snippet = _probe_pdf(path)
        info["pdf_access"] = state
        dois = sorted({m.group(1).rstrip(".,;)").lower() for m in DOI_RE.finditer(snippet)})[:3]
        arxivs = sorted({(m.group(1) + (m.group(2) or "")).lower() for m in ARXIV_RE.finditer(snippet)})[:3]
        trials = sorted({m.group(1).upper() for m in TRIAL_RE.finditer(snippet)})[:5]
        first_line = next((ln.strip()[:140] for ln in snippet.splitlines() if ln.strip()), "")
        info.update(first_line=first_line, dois=dois, arxivs=arxivs, trial_ids=trials)
        records.append({
            "source_file": rel, "record_id": rel, "title": first_line,
            "doi": dois[0] if dois else None, "arxiv": arxivs[0] if arxivs else "",
            "venue": "", "raw_text": snippet, "full_text_access": state,
        })
        return info, records

    text = raw.decode("utf-8-sig", errors="replace")
    if ext in {".csv", ".tsv"}:
        rows = list(csv.DictReader(text.splitlines(), delimiter="\t" if ext == ".tsv" else ","))
        info.update(kind="table", rows=len(rows), headers=list(rows[0].keys())[:12] if rows else [])
        for i, r in enumerate(rows, 1):
            lc = {k.lower().strip(): (v or "").strip() for k, v in r.items() if k}
            records.append({
                "source_file": rel, "record_id": lc.get("id") or f"{rel}#row-{i}",
                "title": lc.get("title", ""), "year": lc.get("year", ""),
                "doi": _norm_doi(lc.get("doi")), "arxiv": lc.get("arxiv") or lc.get("arxiv_id") or "",
                "venue": lc.get("venue") or lc.get("journal") or "",
                "raw_text": " ".join(lc.values()),
            })
    elif ext == ".bib":
        records = _parse_bib(text, rel)
        info.update(kind="bibtex", rows=len(records))
    elif ext == ".ris":
        records = _parse_ris(text, rel)
        info.update(kind="ris", rows=len(records))
    elif ext in {".json", ".jsonl"}:
        try:
            items = [json.loads(ln) for ln in text.splitlines() if ln.strip()] if ext == ".jsonl" else json.loads(text)
            if isinstance(items, dict):
                for key in ("records", "items", "results", "studies", "reports", "sources"):
                    if isinstance(items.get(key), list):
                        items = items[key]
                        break
                else:
                    if isinstance(items.get("message"), dict) and isinstance(items["message"].get("items"), list):
                        items = items["message"]["items"]
                    elif isinstance(items.get("resultList"), dict) and isinstance(items["resultList"].get("result"), list):
                        items = items["resultList"]["result"]
                    else:
                        items = []
            if isinstance(items, list):
                info.update(kind=ext[1:], rows=len(items))
                for i, it in enumerate(items, 1):
                    if not isinstance(it, dict):
                        continue
                    t = it.get("title")
                    if isinstance(t, list) and t:
                        t = t[0]
                    records.append({
                        "source_file": rel, "record_id": str(it.get("id") or f"{rel}#{i}"),
                        "title": str(t or ""), "year": str(it.get("year") or it.get("pubYear") or ""),
                        "doi": _norm_doi(it.get("doi") or it.get("DOI")),
                        "arxiv": str(it.get("arxiv_id") or it.get("arxiv") or ""),
                        "venue": str(it.get("venue") or it.get("journalTitle") or ""),
                        "raw_text": json.dumps(it, ensure_ascii=False),
                    })
        except json.JSONDecodeError as exc:
            info.update(kind="invalid_json", error=str(exc))
    elif ext in {".txt", ".md"}:
        dois = sorted({m.group(1).rstrip(".,;)").lower() for m in DOI_RE.finditer(text)})[:5]
        arxivs = sorted({(m.group(1) + (m.group(2) or "")).lower() for m in ARXIV_RE.finditer(text)})[:5]
        trials = sorted({m.group(1).upper() for m in TRIAL_RE.finditer(text)})[:5]
        info.update(kind="text_doc", chars=len(text), dois=dois, arxivs=arxivs, trial_ids=trials)
    else:
        info["kind"] = "other"
    return info, records


def inspect_corpus(materials_dir: Path) -> dict:
    """Inspect systematic review materials: records, exact dupes, version splits, multi-report studies, PDF access."""
    if not materials_dir.is_dir():
        raise ValueError(f"Materials directory not found: {materials_dir}")
    materials_dir = materials_dir.resolve()
    files: list[dict] = []
    all_records: list[dict] = []
    for p in sorted(materials_dir.rglob("*")):
        if not p.is_file() or p.is_symlink():
            continue
        info, recs = _extract_records_from_file(p, p.relative_to(materials_dir).as_posix())
        files.append(info)
        all_records.extend(recs)

    by_doi: dict[str, list[dict]] = defaultdict(list)
    by_arxiv_base: dict[str, list[tuple[str, str]]] = defaultdict(list)
    by_norm_title: dict[str, list[dict]] = defaultdict(list)
    by_trial: dict[str, list[str]] = defaultdict(list)
    for r in all_records:
        if r.get("doi"):
            by_doi[r["doi"]].append(r)
        ax_val = str(r.get("arxiv") or "").strip()
        m_ax = (ARXIV_RE.search(ax_val) or ARXIV_BARE_RE.search(ax_val)) if ax_val else ARXIV_RE.search(r.get("raw_text", ""))
        if m_ax:
            base, ver = m_ax.group(1).lower(), (m_ax.group(2) or "").lower()
            by_arxiv_base[base].append((ver, r["record_id"]))
        nt = _norm_title(r.get("title", ""))
        if len(nt) >= 10:
            by_norm_title[nt].append(r)
        for m in TRIAL_RE.finditer(r.get("raw_text", "")):
            tid = m.group(1).upper()
            if r["record_id"] not in by_trial[tid]:
                by_trial[tid].append(r["record_id"])

    exact_doi_dups = [{"doi": d, "records": [x["record_id"] for x in rs]} for d, rs in sorted(by_doi.items()) if len(rs) > 1]
    alt_versions = [
        {"arxiv_base": base, "versions": sorted({v or "unversioned" for v, _ in items}),
         "records": sorted({rid for _, rid in items})}
        for base, items in sorted(by_arxiv_base.items()) if len({v for v, _ in items}) > 1
    ]
    multi_report_cues = []
    for tid, rids in sorted(by_trial.items()):
        if len(rids) > 1:
            multi_report_cues.append({"basis": f"trial_id:{tid}", "records": rids})
    for nt, rs in sorted(by_norm_title.items()):
        if len(rs) > 1:
            has_err = any(ERRATUM_RE.match(x.get("title", "")) for x in rs)
            has_pre = any(any(h in (x.get("venue", "") + " " + x.get("arxiv", "")).lower() for h in PREPRINT_HINTS) for x in rs)
            if has_err or has_pre or len({x.get("doi") for x in rs if x.get("doi")}) > 1:
                multi_report_cues.append({
                    "basis": "erratum_or_preprint_pair" if (has_err or has_pre) else "same_title_distinct_doi",
                    "title": nt[:80], "records": [x["record_id"] for x in rs],
                })
    pdf_access_alerts = [
        {"path": f["path"], "pdf_access": f["pdf_access"]}
        for f in files if f.get("pdf_access") and f["pdf_access"] != "text_readable"
    ]

    return {
        "materials_root": str(materials_dir),
        "summary": {
            "total_files": len(files),
            "extracted_records": len(all_records),
            "unique_dois": len(by_doi),
            "exact_doi_duplicate_clusters": len(exact_doi_dups),
            "arxiv_alternate_version_clusters": len(alt_versions),
            "multi_report_same_study_cues": len(multi_report_cues),
            "pdf_access_alerts": len(pdf_access_alerts),
        },
        "exact_doi_duplicates": exact_doi_dups,
        "arxiv_alternate_versions": alt_versions,
        "multi_report_same_study_cues": multi_report_cues,
        "pdf_access_alerts": pdf_access_alerts,
        "files": files,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--materials", type=Path, required=True, help="Directory with review materials")
    parser.add_argument("--out", type=Path, help="Optional JSON output path")
    args = parser.parse_args(argv)
    try:
        report = inspect_corpus(args.materials)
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
