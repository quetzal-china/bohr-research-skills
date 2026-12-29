"""Direct-input inspector for multi-database federated literature snapshots (stdlib-only)."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re
import sys

DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s,;)}\]\"'<>]+)", re.I)
PMID_RE = re.compile(r"\bPMID[:\s]*(\d{5,9})\b", re.I)
PMCID_RE = re.compile(r"\b(PMC\d{5,10})\b", re.I)
OPENALEX_RE = re.compile(r"(?:https?://openalex\.org/)?(W\d{6,})", re.I)
ARXIV_REV_RE = re.compile(r"arxiv\.org/(?:abs|pdf|html)/((?:\d{4}\.\d{4,5}|[a-z.-]+/\d{7})v[1-9]\d*)", re.I)
PUBLISHER_KEYS = {
    "citation_doi", "citation_title", "citation_author", "citation_journal_title",
    "citation_publication_date", "citation_pmid", "citation_public_url", "citation_conference_title",
}


def _norm_doi(val) -> str | None:
    if not isinstance(val, str):
        return None
    s = re.sub(r"^(?:doi:\s*|https?://(?:dx\.)?doi\.org/)", "", val.strip(), flags=re.I)
    m = DOI_RE.fullmatch(s)
    return m.group(1).lower() if m else None


def _detect_json_adapter(data) -> tuple[str, list[dict], dict]:
    """Return (adapter_name, items_list, page_meta)."""
    meta: dict = {}
    if isinstance(data, dict):
        if "message" in data and isinstance(data["message"], dict):
            msg = data["message"]
            if isinstance(msg.get("items"), list):
                total = msg.get("total-results")
                if isinstance(total, int) and total > len(msg["items"]):
                    meta["truncated"] = {"reported_total": total, "observed_rows": len(msg["items"])}
                return "crossref", [x for x in msg["items"] if isinstance(x, dict)], meta
            if "DOI" in msg or "title" in msg:
                return "crossref", [msg], meta
        if "resultList" in data and isinstance(data["resultList"], dict) and isinstance(data["resultList"].get("result"), list):
            items = [x for x in data["resultList"]["result"] if isinstance(x, dict)]
            total = data.get("hitCount")
            if isinstance(total, int) and total > len(items):
                meta["truncated"] = {"reported_total": total, "observed_rows": len(items)}
            return "europepmc", items, meta
        if isinstance(data.get("results"), list) and ("meta" in data or any(isinstance(x, dict) and str(x.get("id", "")).startswith("https://openalex.org/") for x in data["results"][:3])):
            items = [x for x in data["results"] if isinstance(x, dict)]
            total = (data.get("meta") or {}).get("count") if isinstance(data.get("meta"), dict) else None
            if isinstance(total, int) and total > len(items):
                meta["truncated"] = {"reported_total": total, "observed_rows": len(items)}
            return "openalex", items, meta
        if str(data.get("id", "")).startswith("https://openalex.org/") and "title" in data:
            return "openalex", [data], meta
        if any(k in data for k in PUBLISHER_KEYS):
            return "publisher", [data], meta
        if isinstance(data.get("records"), list):
            return "normalized", [x for x in data["records"] if isinstance(x, dict)], meta
        if any(k in data for k in ("error", "status_code", "http_status", "detail")) and not any(k in data for k in ("items", "results", "records")):
            return "error_snapshot", [], {"error_fields": {k: data.get(k) for k in ("status", "status_code", "http_status", "error", "detail") if k in data}}
    if isinstance(data, list) and data and all(isinstance(x, dict) for x in data[:5]):
        return "json_list", [x for x in data if isinstance(x, dict)], meta
    return "unknown_json", [], meta


def _extract_item_ids(item: dict) -> dict:
    dois, pmids, pmcids, oids, arxiv_revs = set(), set(), set(), set(), set()
    retracted = False
    has_title = False
    for k, v in item.items():
        kl = k.lower()
        if kl == "is_retracted" and v is True:
            retracted = True
        if kl in {"title", "citation_title"} and v:
            has_title = True
        if kl in {"doi", "citation_doi"}:
            vals = v if isinstance(v, list) else [v]
            for x in vals:
                d = _norm_doi(x)
                if d:
                    dois.add(d)
        if kl in {"pmid", "citation_pmid"}:
            vals = v if isinstance(v, list) else [v]
            for x in vals:
                if str(x).strip().isdigit():
                    pmids.add(str(x).strip())
        if kl == "pmcid" and isinstance(v, str) and re.fullmatch(r"PMC\d+", v.strip(), re.I):
            pmcids.add(v.strip().upper())
        if kl in {"id", "openalex_id"} and isinstance(v, str):
            m = OPENALEX_RE.fullmatch(v.strip())
            if m:
                oids.add(m.group(1).upper())
    blob = json.dumps(item, ensure_ascii=False)
    for m in ARXIV_REV_RE.finditer(blob):
        arxiv_revs.add(m.group(1).lower())
    return {
        "dois": sorted(dois), "pmids": sorted(pmids), "pmcids": sorted(pmcids),
        "openalex_ids": sorted(oids), "arxiv_revisions": sorted(arxiv_revs),
        "is_retracted": retracted, "has_title": has_title,
    }


def inspect_sources(source_dir: Path) -> dict:
    """Scan raw input directory for scholarly snapshots, adapters, truncation, errors, and ID overlap."""
    if not source_dir.is_dir():
        raise ValueError(f"Input directory not found: {source_dir}")
    source_dir = source_dir.resolve()
    snapshots: list[dict] = []
    doi_sources: dict[str, set[str]] = defaultdict(set)
    pmid_sources: dict[str, set[str]] = defaultdict(set)
    pmcid_sources: dict[str, set[str]] = defaultdict(set)
    oa_sources: dict[str, set[str]] = defaultdict(set)
    doi_arxiv_revs: dict[str, set[str]] = defaultdict(set)
    retracted_hits: list[dict] = []
    truncated_files: list[dict] = []
    error_files: list[dict] = []

    for path in sorted(source_dir.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        rel = path.relative_to(source_dir).as_posix()
        ext = path.suffix.lower()
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        entry: dict = {"path": rel, "ext": ext, "bytes": len(raw), "sha256": digest}

        if ext == ".json":
            try:
                data = json.loads(raw.decode("utf-8-sig"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                entry.update(adapter="invalid_json", rows=0, error=str(exc))
                error_files.append({"path": rel, "reason": str(exc)})
                snapshots.append(entry)
                continue
            adapter, items, meta = _detect_json_adapter(data)
            entry["adapter"] = adapter
            entry["rows"] = len(items)
            if meta.get("truncated"):
                entry["truncated"] = meta["truncated"]
                truncated_files.append({"path": rel, "adapter": adapter, **meta["truncated"]})
            if adapter == "error_snapshot":
                entry["error_fields"] = meta.get("error_fields", {})
                error_files.append({"path": rel, **entry["error_fields"]})
            f_dois, f_pmids, f_pmcids, f_oas = set(), set(), set(), set()
            missing_title = 0
            for idx, it in enumerate(items):
                info = _extract_item_ids(it)
                f_dois.update(info["dois"])
                f_pmids.update(info["pmids"])
                f_pmcids.update(info["pmcids"])
                f_oas.update(info["openalex_ids"])
                for d in info["dois"]:
                    doi_sources[d].add(rel)
                    doi_arxiv_revs[d].update(info["arxiv_revisions"])
                for p in info["pmids"]:
                    pmid_sources[p].add(rel)
                for p in info["pmcids"]:
                    pmcid_sources[p].add(rel)
                for o in info["openalex_ids"]:
                    oa_sources[o].add(rel)
                if info["is_retracted"]:
                    retracted_hits.append({"path": rel, "row_index": idx, "dois": info["dois"]})
                if not info["has_title"]:
                    missing_title += 1
            entry["unique_dois"] = len(f_dois)
            entry["unique_pmids"] = len(f_pmids)
            entry["unique_pmcids"] = len(f_pmcids)
            entry["unique_openalex_ids"] = len(f_oas)
            if missing_title:
                entry["rows_missing_title"] = missing_title
        elif ext in {".csv", ".tsv"}:
            text = raw.decode("utf-8-sig", errors="replace")
            rows = list(csv.DictReader(text.splitlines(), delimiter="\t" if ext == ".tsv" else ","))
            entry.update(adapter=ext[1:], rows=len(rows), headers=list(rows[0].keys())[:12] if rows else [])
            for m in DOI_RE.finditer(text):
                doi_sources[m.group(1).rstrip(".,;)").lower()].add(rel)
        elif ext in {".bib", ".ris", ".txt", ".md", ".html", ".xml"}:
            text = raw.decode("utf-8-sig", errors="replace")
            dois = {m.group(1).rstrip(".,;)").lower() for m in DOI_RE.finditer(text)}
            for d in dois:
                doi_sources[d].add(rel)
            entry.update(adapter=ext[1:], unique_dois=len(dois))
        elif ext == ".pdf":
            entry.update(adapter="pdf", valid_pdf_header=b"%PDF-" in raw[:1024])
        else:
            entry["adapter"] = "other"
        snapshots.append(entry)

    multi_source_dois = sorted(d for d, srcs in doi_sources.items() if len(srcs) > 1)
    single_source_dois = sorted(d for d, srcs in doi_sources.items() if len(srcs) == 1)
    revision_alerts = [
        {"doi": d, "arxiv_revisions": sorted(revs), "files": sorted(doi_sources[d])}
        for d, revs in sorted(doi_arxiv_revs.items()) if len(revs) > 1
    ]
    adapter_counts = Counter(s.get("adapter", "other") for s in snapshots)

    return {
        "source_root": str(source_dir),
        "summary": {
            "total_files": len(snapshots),
            "adapters": dict(sorted(adapter_counts.items())),
            "total_unique_dois": len(doi_sources),
            "multi_source_dois": len(multi_source_dois),
            "single_source_dois": len(single_source_dois),
            "total_unique_pmids": len(pmid_sources),
            "total_unique_pmcids": len(pmcid_sources),
            "total_unique_openalex_ids": len(oa_sources),
            "truncated_snapshots": len(truncated_files),
            "error_or_invalid_snapshots": len(error_files),
            "retracted_observations": len(retracted_hits),
            "arxiv_revision_split_alerts": len(revision_alerts),
        },
        "truncated_snapshots": truncated_files,
        "error_snapshots": error_files,
        "retracted_observations": retracted_hits,
        "arxiv_revision_alerts": revision_alerts,
        "snapshots": snapshots,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--materials", type=Path, required=True, help="Directory with input snapshots")
    parser.add_argument("--out", type=Path, help="Optional JSON output path")
    args = parser.parse_args(argv)
    try:
        report = inspect_sources(args.materials)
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
