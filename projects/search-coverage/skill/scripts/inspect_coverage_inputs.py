"""Direct-input inspector for known-set search coverage and omission audits (stdlib-only)."""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re
import sys

DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s,;)}\]\"'<>]+)", re.I)
PMID_RE = re.compile(r"\b(?:PMID[:\s]*)?(\d{7,9})\b", re.I)


def _norm_doi(val) -> str | None:
    if not isinstance(val, str):
        return None
    s = re.sub(r"^(?:doi:\s*|https?://(?:dx\.)?doi\.org/)", "", val.strip(), flags=re.I)
    m = DOI_RE.fullmatch(s)
    return m.group(1).lower() if m else None


def _norm_text(s) -> str:
    return " ".join(re.findall(r"[^\W_]+", str(s or "").casefold()))


def _classify_json(data) -> tuple[str, list[dict], dict]:
    meta: dict = {}
    if isinstance(data, dict):
        if isinstance(data.get("references"), list) and isinstance(data.get("queries"), list):
            return "coverage_manifest", data["references"], {
                "sources": sorted((data.get("sources") or {}).keys()) if isinstance(data.get("sources"), dict) else [],
                "query_count": len(data["queries"]),
                "baseline_queries": data.get("baseline_queries"),
            }
        if isinstance(data.get("references"), list) or isinstance(data.get("known_set"), list):
            items = data.get("references") if isinstance(data.get("references"), list) else data["known_set"]
            return "reference_set", [x for x in items if isinstance(x, dict)], meta
        if "message" in data and isinstance(data["message"], dict):
            msg = data["message"]
            items = msg["items"] if isinstance(msg.get("items"), list) else ([msg] if "DOI" in msg else [])
            tot = msg.get("total-results")
            if isinstance(tot, int) and tot > len(items):
                meta["truncated"] = {"reported_total": tot, "observed_rows": len(items)}
            return "crossref_snapshot", [x for x in items if isinstance(x, dict)], meta
        if isinstance(data.get("resultList"), dict) and isinstance(data["resultList"].get("result"), list):
            items = [x for x in data["resultList"]["result"] if isinstance(x, dict)]
            hc = data.get("hitCount")
            if isinstance(hc, int) and hc > len(items):
                meta["truncated"] = {"reported_total": hc, "observed_rows": len(items)}
            return "europepmc_snapshot", items, meta
        if isinstance(data.get("records"), list):
            return "source_records", [x for x in data["records"] if isinstance(x, dict)], meta
        if any(k in data for k in ("error", "http_status", "status_code", "timeout")):
            return "failed_source", [], {"error": data.get("error") or data.get("detail") or data.get("status")}
    if isinstance(data, list) and data and all(isinstance(x, dict) for x in data[:5]):
        return "record_list", [x for x in data if isinstance(x, dict)], meta
    return "other_json", [], meta


def _item_doi(item: dict) -> str | None:
    for k in ("doi", "DOI", "citation_doi"):
        v = item.get(k)
        if isinstance(v, list) and v:
            v = v[0]
        d = _norm_doi(v)
        if d:
            return d
    return None


def _item_title(item: dict) -> str:
    for k in ("title", "citation_title"):
        v = item.get(k)
        if isinstance(v, list) and v:
            v = v[0]
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def _item_year(item: dict) -> int | None:
    for k in ("year", "pubYear", "publication_year"):
        v = item.get(k)
        if isinstance(v, int):
            return v
        if isinstance(v, str) and re.fullmatch(r"\d{4}", v.strip()):
            return int(v.strip())
    pub = item.get("published") or item.get("issued")
    if isinstance(pub, dict):
        dp = pub.get("date-parts")
        if isinstance(dp, list) and dp and isinstance(dp[0], list) and dp[0] and isinstance(dp[0][0], int):
            return dp[0][0]
    return None


def inspect_coverage_inputs(materials_dir: Path) -> dict:
    """Inspect raw reference sets, bibliographic snapshots, conflicts, retractions, and DOI overlap."""
    if not materials_dir.is_dir():
        raise ValueError(f"Materials directory not found: {materials_dir}")
    materials_dir = materials_dir.resolve()
    files: list[dict] = []
    ref_dois: dict[str, list[dict]] = defaultdict(list)
    ref_titles: dict[str, list[str]] = defaultdict(list)
    source_dois: dict[str, set[str]] = defaultdict(set)
    retracted_refs: list[dict] = []
    missing_strong_id_refs: list[dict] = []
    failed_sources: list[dict] = []
    years_seen: list[int] = []

    for path in sorted(materials_dir.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        rel = path.relative_to(materials_dir).as_posix()
        ext = path.suffix.lower()
        raw = path.read_bytes()
        entry: dict = {"path": rel, "ext": ext, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}

        if ext == ".json":
            try:
                data = json.loads(raw.decode("utf-8-sig"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                entry.update(role="invalid_json", error=str(exc))
                failed_sources.append({"path": rel, "reason": str(exc)})
                files.append(entry)
                continue
            role, items, meta = _classify_json(data)
            entry.update(role=role, rows=len(items), **meta)
            if role == "failed_source":
                failed_sources.append({"path": rel, **meta})
            is_ref = role in {"reference_set", "coverage_manifest"} or (
                role not in {"crossref_snapshot", "europepmc_snapshot", "failed_source"}
                and bool(re.search(r"(?:^|[/_-])(?:refs?|references?|known|gold)(?:[/_.-]|$)", rel.lower()))
            )
            for idx, it in enumerate(items):
                d = _item_doi(it)
                t = _item_title(it)
                yr = _item_year(it)
                if yr is not None:
                    years_seen.append(yr)
                if is_ref:
                    if d:
                        ref_dois[d].append({"path": rel, "index": idx, "id": it.get("id"), "title": t, "year": yr})
                    elif not any(it.get(k) for k in ("pmid", "pmcid", "accession")):
                        missing_strong_id_refs.append({"path": rel, "index": idx, "id": it.get("id"), "title": t[:80]})
                    if t:
                        ref_titles[_norm_text(t)].append(f"{rel}#{it.get('id', idx)}")
                    if it.get("retracted") or it.get("is_retracted"):
                        retracted_refs.append({"path": rel, "id": it.get("id"), "doi": d})
                else:
                    if d:
                        source_dois[d].add(rel)
            if role == "coverage_manifest" and isinstance(data.get("sources"), dict):
                for sname, sdata in data["sources"].items():
                    if isinstance(sdata, dict):
                        if sdata.get("status") not in ("ok", "partial"):
                            failed_sources.append({"path": rel, "source": sname, "status": sdata.get("status"),
                                                   "detail": sdata.get("detail")})
                        for rec in sdata.get("records") or []:
                            if isinstance(rec, dict) and _item_doi(rec):
                                source_dois[_item_doi(rec)].add(f"{rel}:{sname}")
        elif ext in {".csv", ".tsv"}:
            text = raw.decode("utf-8-sig", errors="replace")
            rows = list(csv.DictReader(text.splitlines(), delimiter="\t" if ext == ".tsv" else ","))
            entry.update(role=f"{ext[1:]}_table", rows=len(rows), headers=list(rows[0].keys())[:12] if rows else [])
            is_ref = bool(re.search(r"(?:^|[/_-])(?:refs?|references?|known|gold)(?:[/_.-]|$)", rel.lower()))
            for idx, r in enumerate(rows):
                d = _item_doi(r)
                if d:
                    if is_ref:
                        ref_dois[d].append({"path": rel, "index": idx, "title": _item_title(r)})
                    else:
                        source_dois[d].add(rel)
        elif ext in {".bib", ".ris", ".txt", ".md"}:
            text = raw.decode("utf-8-sig", errors="replace")
            dois = {m.group(1).rstrip(".,;)").lower() for m in DOI_RE.finditer(text)}
            for d in dois:
                source_dois[d].add(rel)
            entry.update(role=ext[1:], unique_dois=len(dois))
        else:
            entry["role"] = "other"
        files.append(entry)

    doi_conflicts = []
    for d, occs in sorted(ref_dois.items()):
        if len(occs) > 1:
            titles = {_norm_text(o.get("title")) for o in occs if _norm_text(o.get("title"))}
            years = {o.get("year") for o in occs if o.get("year") is not None}
            if len(titles) > 1 or len(years) > 1:
                doi_conflicts.append({"doi": d, "occurrences": occs})
    title_collisions = [
        {"normalized_title": nt, "entries": ents}
        for nt, ents in sorted(ref_titles.items()) if nt and len(ents) > 1
    ]
    ref_doi_set = set(ref_dois.keys())
    src_doi_set = set(source_dois.keys())

    return {
        "materials_root": str(materials_dir),
        "summary": {
            "total_files": len(files),
            "reference_unique_dois": len(ref_doi_set),
            "source_unique_dois": len(src_doi_set),
            "doi_overlap_count": len(ref_doi_set & src_doi_set),
            "reference_dois_absent_from_sources": len(ref_doi_set - src_doi_set),
            "conflicting_reference_dois": len(doi_conflicts),
            "reference_title_collisions": len(title_collisions),
            "missing_strong_id_refs": len(missing_strong_id_refs),
            "retracted_refs": len(retracted_refs),
            "failed_or_invalid_sources": len(failed_sources),
            "year_range": [min(years_seen), max(years_seen)] if years_seen else None,
        },
        "reference_doi_conflicts": doi_conflicts,
        "reference_title_collisions": title_collisions,
        "missing_strong_id_refs": missing_strong_id_refs,
        "retracted_refs": retracted_refs,
        "failed_sources": failed_sources,
        "absent_reference_dois": sorted(ref_doi_set - src_doi_set),
        "files": files,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--materials", type=Path, required=True, help="Directory with reference sets and search snapshots")
    parser.add_argument("--out", type=Path, help="Optional JSON output path")
    args = parser.parse_args(argv)
    try:
        report = inspect_coverage_inputs(args.materials)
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
