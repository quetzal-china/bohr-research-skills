#!/usr/bin/env python3
"""Claim-to-source numerical & statistical cross-checker for manuscript-evidence (stdlib-only).

Extracts from draft and all source files:
- numbers with units & percentages
- p-values, 95% CIs, sample sizes (n=...), df=...
- DOIs and Fig./Table/Eq. cross-references
Reports:
- draft values/stats NOT found verbatim in supplied sources (with line number)
- internal draft inconsistencies (e.g. conflicting n=... across sections)
- Fig./Table labels cited in draft that do not appear in sources.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

NUM_UNIT_RE = re.compile(
    r"[-−+]?\d+(?:,\d{3})*(?:\.\d+)?\s*(?:%|°C|(?:ppb|ppm|ppt|km/s|m/s|mg/L|µg/mL|ug/mL|mV|V|mM|µM|nM|nm|µm|mm|cm|kg|mg|g|s|ms|min|h|K)\b)"
)
PVAL_RE = re.compile(r"\bp\s*([<=>≤≥])\s*(0?\.\d+(?:e[-+]?\d+)?)\b", re.IGNORECASE)
CI_RE = re.compile(r"\b(?:95%\s*CI|CI\s*95%?)\s*[:=]?\s*[\[(]\s*([-−+]?\d+(?:\.\d+)?)\s*[,–to-]+\s*([-−+]?\d+(?:\.\d+)?)\s*[\])]", re.IGNORECASE)
N_RE = re.compile(r"\b(n|df)\s*=\s*(\d+)\b", re.IGNORECASE)
FIG_TAB_RE = re.compile(r"\b((?:fig(?:ure)?|table|tab|eq)\.?\s*\d+[a-z]?)\b", re.IGNORECASE)
DOI_RE = re.compile(r"\b10\.\d{4,9}/[^\s\"'<>),;]+", re.IGNORECASE)
CAUSAL_RE = re.compile(r"\b(?:proves?|proved|causes?|caused|guarantees?|universally|conclusively)\b|(?:证明|必然导致|完全证明)", re.I)
OBSERVATIONAL_RE = re.compile(r"\b(?:observational|cross[- ]sectional|correlat|cohort|retrospective|survey)\b|(?:观察性|横断面|相关分析|队列)", re.I)
NOVELTY_RE = re.compile(r"\b(?:first\s+ever|unprecedented|never\s+before|first\s+to\s+(?:prove|demonstrate|show)|world'?s\s+first)\b|(?:首次证明|全球首创|前所未有|首个全面)", re.I)
SEC_SPLIT_RE = re.compile(r"(?im)^(?:#{1,4}\s+)(abstract|introduction|methods?|results?|discussion|conclusion|摘要|引言|方法|结果|讨论|结论)\b.*$")


def _norm_tok(s: str) -> str:
    return re.sub(r"\s+", "", s).replace("\u2212", "-").lower()


def _extract_bundle(text: str) -> dict[str, set[str]]:
    return {
        "numeric_units": {_norm_tok(x) for x in NUM_UNIT_RE.findall(text)},
        "p_values": {f"p{op}{val}" for op, val in PVAL_RE.findall(text)},
        "cis": {f"[{a.replace(chr(8722), '-')},{b.replace(chr(8722), '-')}]" for a, b in CI_RE.findall(text)},
        "sample_sizes": {f"{k.lower()}={v}" for k, v in N_RE.findall(text)},
        "fig_refs": {_norm_tok(x).replace("figure", "fig").replace("table", "tab").rstrip(".") for x in FIG_TAB_RE.findall(text)},
        "dois": {d.rstrip(".,;:)]}>").lower() for d in DOI_RE.findall(text)},
    }


def crosscheck(draft_path: Path, sources_dir: Path) -> dict[str, Any]:
    if not draft_path.exists():
        raise FileNotFoundError(f"Draft not found: {draft_path}")
    draft_text = draft_path.read_text(encoding="utf-8", errors="replace")
    src_chunks: list[str] = []
    src_files: list[str] = []
    paths = [sources_dir] if sources_dir.is_file() else sorted(p for p in sources_dir.rglob("*") if p.is_file())
    for p in paths:
        if p.resolve() == draft_path.resolve():
            continue
        if p.suffix.lower() in {".md", ".txt", ".csv", ".tsv", ".json", ".xml", ".bib", ".tex", ".yaml", ".yml"}:
            src_chunks.append(p.read_text(encoding="utf-8", errors="replace"))
            src_files.append(p.name)
    src_text = "\n".join(src_chunks)

    d_bundle = _extract_bundle(draft_text)
    s_bundle = _extract_bundle(src_text)

    unmatched: dict[str, list[str]] = {}
    for k in ("numeric_units", "p_values", "cis", "sample_sizes", "fig_refs", "dois"):
        diff = sorted(d_bundle[k] - s_bundle[k])
        if diff:
            unmatched[k] = diff[:30]

    # Line-level locator for unmatched numeric/p-value/DOI tokens
    line_flags: list[dict[str, Any]] = []
    watch_tokens = set(unmatched.get("numeric_units", []) + unmatched.get("dois", []))
    if watch_tokens:
        for lineno, line in enumerate(draft_text.splitlines(), 1):
            found = [t for t in watch_tokens if t in _norm_tok(line)]
            if found:
                line_flags.append({"line": lineno, "tokens": sorted(found)[:8], "snippet": line.strip()[:140]})
                if len(line_flags) >= 25:
                    break

    # Internal consistency: distinct n= / df= values across the draft (advisory)
    n_values: dict[str, set[str]] = defaultdict(set)
    for k, v in N_RE.findall(draft_text):
        n_values[k.lower()].add(v)
    multi_n = {k: sorted(vs) for k, vs in n_values.items() if len(vs) > 1}

    # Abstract vs body/table numeric consistency
    sections: dict[str, str] = {}
    matches = list(SEC_SPLIT_RE.finditer(draft_text))
    for i, m in enumerate(matches):
        name = m.group(1).lower()
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(draft_text)
        sections[name] = draft_text[start:end]
    abstract_txt = sections.get("abstract") or sections.get("摘要") or ""
    body_txt = "\n".join(v for k, v in sections.items() if k not in {"abstract", "摘要"})
    abstract_only_numbers: list[str] = []
    if abstract_txt and body_txt:
        ab_b = _extract_bundle(abstract_txt)
        bd_b = _extract_bundle(body_txt)
        abstract_only_numbers = sorted(ab_b["numeric_units"] - bd_b["numeric_units"])[:15]

    # Causal-overclaim, ungrounded-novelty, and bare p-value completeness flags
    is_obs = bool(OBSERVATIONAL_RE.search(draft_text) or OBSERVATIONAL_RE.search(src_text))
    causal_overclaims: list[dict[str, Any]] = []
    novelty_overclaims: list[dict[str, Any]] = []
    bare_p_lines: list[dict[str, Any]] = []
    for lineno, line in enumerate(draft_text.splitlines(), 1):
        if is_obs and CAUSAL_RE.search(line):
            causal_overclaims.append({"line": lineno, "snippet": line.strip()[:140]})
        if NOVELTY_RE.search(line):
            novelty_overclaims.append({"line": lineno, "snippet": line.strip()[:140]})
        if PVAL_RE.search(line) and not (CI_RE.search(line) or N_RE.search(line) or re.search(r"\b(?:d|g|r|OR|HR|RR|beta|Δ)\s*=", line)):
            bare_p_lines.append({"line": lineno, "snippet": line.strip()[:140]})

    return {
        "draft": str(draft_path),
        "sources_scanned": len(src_files),
        "matched_counts": {k: len(d_bundle[k] & s_bundle[k]) for k in d_bundle},
        "unmatched_in_sources": unmatched,
        "draft_line_flags": line_flags,
        "internal_multiple_sample_sizes": multi_n,
        "abstract_numbers_absent_in_body": abstract_only_numbers,
        "causal_overclaim_flags": causal_overclaims[:15],
        "ungrounded_novelty_flags": novelty_overclaims[:15],
        "bare_pvalue_without_effect_or_n": bare_p_lines[:15],
        "note": "Unmatched numeric tokens may be valid derived calculations — confirm each has an explicit formula/source.",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--draft", required=True, type=Path)
    parser.add_argument("--sources", required=True, type=Path)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        report = crosscheck(args.draft, args.sources)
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
