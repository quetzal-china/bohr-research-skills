#!/usr/bin/env python3
"""Bidirectional in-text <-> bibliography closure checker and 4-way citation fidelity scanner (stdlib-only)."""
from __future__ import annotations

import argparse
from collections import Counter
from difflib import SequenceMatcher
import json
from pathlib import Path
import re
import sys
from typing import Any

REF_HEADER_RE = re.compile(r"(?im)^\s*(?:#{1,4}\s+)?(?:references|bibliography|works cited|参考文献)\s*$")
BRACKET_CITE_RE = re.compile(r"\[(\s*\d+(?:\s*[-–—]\s*\d+)?(?:\s*,\s*\d+(?:\s*[-–—]\s*\d+)?)*\s*)\]")
AUTHOR_YEAR_RE = re.compile(
    r"\(([A-Z][A-Za-z\-]+(?:\s+(?:et\s+al\.?|&\s+[A-Z][A-Za-z\-]+|and\s+[A-Z][A-Za-z\-]+))?),\s*((?:19|20)\d{2}[a-z]?)\)"
)
REF_ENTRY_NUM_RE = re.compile(r"(?m)^\s*(?:\[(\d+)\]|(\d+)\.)\s+(.+)$")
DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s,;)}\]\"'<>]+)", re.I)
YEAR_RE = re.compile(r"\b((?:19|20)\d{2})\b")
VOL_PAGE_RE = re.compile(r"\b(\d{1,4})\s*\(\s*\d{1,3}\s*\)\s*[,:]\s*(\d{1,5}(?:\s*[-–—]\s*\d{1,5})?)")
RETRACTED_RE = re.compile(r"\b(?:retracted|retraction\s+notice|withdrawn|expression\s+of\s+concern)\b|(?:撤稿|已撤回|关注声明)", re.I)
STOPWORDS = {"the", "and", "for", "with", "from", "that", "this", "into", "using", "based", "study", "analysis", "effect", "effects", "model", "data"}
OVERCLAIM_RE = re.compile(
    r"\b(?:proves?|proved|always|never|universally|causes?|guarantees?|conclusively|all\s+patients|all\s+cases)\b"
    r"|(?:证明|必然|所有|绝对|唯一|彻底解决|因果关系)",
    re.I,
)


def _expand_bracket_nums(expr: str) -> list[int]:
    out: list[int] = []
    for part in expr.split(","):
        part = part.strip()
        m = re.fullmatch(r"(\d+)\s*[-–—]\s*(\d+)", part)
        if m:
            lo, hi = int(m.group(1)), int(m.group(2))
            if 0 < lo <= hi and hi - lo <= 100:
                out.extend(range(lo, hi + 1))
        elif part.isdigit():
            out.append(int(part))
    return out


def _parse_bib_entries(bib_text: str) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    # BibTeX format
    if re.search(r"@\w+\s*\{", bib_text):
        for idx, m in enumerate(re.finditer(r"@(\w+)\s*\{\s*([^,\s]+)\s*,(.*?)\n\}", bib_text, flags=re.S), 1):
            key, body = m.group(2), m.group(3)
            am = re.search(r"author\s*=\s*[\{\"]([^\}\"]+)[\}\"]", body, re.I)
            ym = re.search(r"year\s*=\s*[\{\"]?(\d{4})", body, re.I)
            tm = re.search(r"title\s*=\s*[\{\"]([^\}\"]+)[\}\"]", body, re.I)
            vm = re.search(r"volume\s*=\s*[\{\"]?([0-9A-Za-z]+)", body, re.I)
            pm = re.search(r"pages?\s*=\s*[\{\"]?([0-9]+(?:\s*[-–—]{1,2}\s*[0-9]+)?)", body, re.I)
            dm = DOI_RE.search(body)
            entries.append({
                "index": idx, "key": key,
                "author_raw": am.group(1).strip() if am else "",
                "year": int(ym.group(1)) if ym else None,
                "title": tm.group(1).strip() if tm else "",
                "volume": vm.group(1).strip() if vm else None,
                "pages": pm.group(1).replace("--", "-").strip() if pm else None,
                "doi": dm.group(1).rstrip(".,;)").lower() if dm else None,
                "retracted_marker": bool(RETRACTED_RE.search(body)),
                "raw": body.strip()[:240],
            })
        return entries
    # Numbered reference lines
    for m in REF_ENTRY_NUM_RE.finditer(bib_text):
        num = int(m.group(1) or m.group(2))
        line = m.group(3).strip()
        ym = YEAR_RE.search(line)
        dm = DOI_RE.search(line)
        vpm = VOL_PAGE_RE.search(line)
        first_author = re.split(r"[,.;(&]", line, maxsplit=1)[0].strip()
        # Extract quoted/middle title segment heuristically (between year and journal/doi)
        title_seg = ""
        tm = re.search(r"(?:19|20)\d{2}\)?[.,;]\s+([^.?!]{12,180})[.]", line)
        if tm:
            title_seg = tm.group(1).strip()
        entries.append({
            "index": num, "key": str(num),
            "author_raw": first_author,
            "year": int(ym.group(1)) if ym else None,
            "title": title_seg,
            "volume": vpm.group(1) if vpm else None,
            "pages": vpm.group(2).replace("–", "-").replace("—", "-") if vpm else None,
            "doi": dm.group(1).rstrip(".,;)").lower() if dm else None,
            "retracted_marker": bool(RETRACTED_RE.search(line)),
            "raw": line[:240],
        })
    return entries


def check_citations(
    manuscript_path: Path,
    bibliography_path: Path | None = None,
    sources_dir: Path | None = None,
) -> dict[str, Any]:
    """Check bidirectional in-text <-> bibliography closure and 4-way fidelity cues (author/year/DOI/overclaim)."""
    text = manuscript_path.read_text(encoding="utf-8-sig", errors="replace")
    parts = REF_HEADER_RE.split(text, maxsplit=1)
    body = parts[0]
    inline_ref_section = parts[1] if len(parts) > 1 else ""

    bib_text = bibliography_path.read_text(encoding="utf-8-sig", errors="replace") if (
        bibliography_path and bibliography_path.is_file()
    ) else inline_ref_section
    bib_entries = _parse_bib_entries(bib_text) if bib_text else []

    # Collect numeric in-text citations & check surrounding sentence for overclaim markers
    cited_nums: set[int] = set()
    overclaim_cues: list[dict[str, Any]] = []
    for ln_no, line in enumerate(body.splitlines(), 1):
        nums_in_line: list[int] = []
        for m in BRACKET_CITE_RE.finditer(line):
            nums = _expand_bracket_nums(m.group(1))
            nums_in_line.extend(nums)
            cited_nums.update(nums)
        ay_in_line = AUTHOR_YEAR_RE.findall(line)
        if (nums_in_line or ay_in_line) and OVERCLAIM_RE.search(line):
            overclaim_cues.append({
                "line": ln_no,
                "citations": nums_in_line or [f"{a}, {y}" for a, y in ay_in_line],
                "snippet": line.strip()[:160],
            })

    author_year_cites = sorted({f"{a} ({y})" for a, y in AUTHOR_YEAR_RE.findall(body)})

    # Bidirectional closure for numbered bibliography
    bib_nums = [e["index"] for e in bib_entries if type(e.get("index")) is int]
    dup_bib_nums = sorted(n for n, c in Counter(bib_nums).items() if c > 1)
    bib_num_set = set(bib_nums)
    orphan_in_text = sorted(cited_nums - bib_num_set) if bib_num_set else []
    uncited_bib = sorted(bib_num_set - cited_nums) if cited_nums else []

    # Duplicate DOI entries in bibliography
    doi_counts = Counter(e["doi"] for e in bib_entries if e.get("doi"))
    dup_bib_dois = sorted(d for d, c in doi_counts.items() if c > 1)

    # 6-way fidelity cross-check: DOI, year, author (+fuzzy typo), volume/page, title overlap, retraction
    fidelity_flags: list[dict[str, Any]] = []
    retracted_refs: list[dict[str, Any]] = []
    for e in bib_entries:
        if e.get("retracted_marker"):
            retracted_refs.append({"ref": e["key"], "reason": "retraction/withdrawal marker in bibliography entry"})
    if sources_dir is not None and sources_dir.is_dir():
        src_texts: dict[str, str] = {}
        src_dois: set[str] = set()
        for p in sorted(sources_dir.rglob("*")):
            if not p.is_file() or p.is_symlink():
                continue
            raw = p.read_bytes()
            if b"\x00" in raw[:4096]:
                continue
            st = raw.decode("utf-8-sig", errors="replace")
            src_texts[p.relative_to(sources_dir).as_posix()] = st
            for dm in DOI_RE.finditer(st):
                src_dois.add(dm.group(1).rstrip(".,;)").lower())

        for e in bib_entries:
            edoi = e.get("doi")
            eyear = e.get("year")
            eauth = (e.get("author_raw") or "").split()[0].strip(",.") if e.get("author_raw") else ""
            if edoi and src_dois and edoi not in src_dois:
                fidelity_flags.append({"ref": e["key"], "dimension": "doi", "issue": f"DOI {edoi} not found in supplied source texts"})
            elif edoi:
                matching_files = [fn for fn, st in src_texts.items() if edoi in st.lower()]
                for fn in matching_files:
                    st = src_texts[fn]
                    st_low = st.lower()
                    if RETRACTED_RE.search(st):
                        retracted_refs.append({"ref": e["key"], "source": fn, "reason": "retraction/withdrawal marker in matching source"})
                    if eyear and str(eyear) not in st:
                        fidelity_flags.append({"ref": e["key"], "dimension": "year", "source": fn,
                                               "issue": f"Cited year {eyear} not observed in {fn}"})
                    if eauth and len(eauth) >= 3 and eauth.lower() not in st_low:
                        words = set(re.findall(r"\b[A-Za-z]{3,}\b", st))
                        near = [w for w in words if SequenceMatcher(None, eauth.lower(), w.lower()).ratio() >= 0.78]
                        hint = f" (possible misspelling of {sorted(near)[:2]})" if near else ""
                        fidelity_flags.append({"ref": e["key"], "dimension": "author", "source": fn,
                                               "issue": f"Cited author '{eauth}' not observed in {fn}{hint}"})
                    if e.get("volume") and e.get("pages"):
                        first_pg = e["pages"].split("-")[0].strip()
                        if e["volume"] not in st or (first_pg and first_pg not in st):
                            fidelity_flags.append({"ref": e["key"], "dimension": "volume_or_page", "source": fn,
                                                   "issue": f"Cited vol/page {e['volume']}:{e['pages']} not matched in {fn}"})
                    if e.get("title"):
                        t_tokens = [w for w in re.findall(r"[a-z]{4,}", e["title"].lower()) if w not in STOPWORDS]
                        if len(t_tokens) >= 4:
                            hits = sum(1 for tok in t_tokens if tok in st_low)
                            if hits / len(t_tokens) < 0.35:
                                fidelity_flags.append({"ref": e["key"], "dimension": "title_doi_mismatch", "source": fn,
                                                       "issue": f"Only {hits}/{len(t_tokens)} title tokens found in {fn} matching DOI {edoi}"})

    # Per-citation preliminary verdict taxonomy
    verdict_counts: Counter[str] = Counter()
    flagged_refs = {str(f["ref"]) for f in fidelity_flags}
    retracted_keys = {str(r["ref"]) for r in retracted_refs}
    overclaim_refs = {str(c) for cue in overclaim_cues for c in cue.get("citations", [])}
    for e in bib_entries:
        ek = str(e["key"])
        if ek in retracted_keys:
            verdict_counts["retracted_alert"] += 1
        elif ek in flagged_refs:
            verdict_counts["metadata_mismatch"] += 1
        elif ek in overclaim_refs:
            verdict_counts["overclaim_review"] += 1
        else:
            verdict_counts["ok_or_unverified"] += 1

    warnings: list[str] = []
    if orphan_in_text:
        warnings.append(f"orphan_in_text_citations: {orphan_in_text}")
    if uncited_bib:
        warnings.append(f"uncited_bibliography_entries: {uncited_bib}")
    if dup_bib_nums:
        warnings.append(f"duplicate_bibliography_numbers: {dup_bib_nums}")
    if dup_bib_dois:
        warnings.append(f"duplicate_bibliography_dois: {dup_bib_dois}")
    if retracted_refs:
        warnings.append(f"retracted_reference_alerts: {len(retracted_refs)}")
    if fidelity_flags:
        warnings.append(f"fidelity_mismatches: {len(fidelity_flags)}")
    if overclaim_cues:
        warnings.append(f"strong_overclaim_near_citations: {len(overclaim_cues)}")

    return {
        "manuscript": str(manuscript_path),
        "summary": {
            "in_text_numeric_count": len(cited_nums),
            "in_text_author_year_count": len(author_year_cites),
            "bibliography_entries": len(bib_entries),
            "orphan_in_text_count": len(orphan_in_text),
            "uncited_bibliography_count": len(uncited_bib),
            "retracted_alerts_count": len(retracted_refs),
            "fidelity_flags_count": len(fidelity_flags),
            "overclaim_cues_count": len(overclaim_cues),
        },
        "verdict_taxonomy_summary": dict(verdict_counts),
        "orphan_in_text_citations": orphan_in_text,
        "uncited_bibliography_entries": uncited_bib,
        "duplicate_bibliography_numbers": dup_bib_nums,
        "duplicate_bibliography_dois": dup_bib_dois,
        "retracted_refs": retracted_refs,
        "fidelity_flags": fidelity_flags,
        "overclaim_cues": overclaim_cues[:20],
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manuscript", required=True, type=Path)
    parser.add_argument("--bibliography", type=Path, default=None)
    parser.add_argument("--sources", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    rep = check_citations(args.manuscript, args.bibliography, args.sources)
    text = json.dumps(rep, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
