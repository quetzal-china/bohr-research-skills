#!/usr/bin/env python3
"""Deterministic statistical-rigor & data-leakage checker for methods-review (stdlib-only)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

PVAL_RE = re.compile(r"\bp\s*[<=>≤≥]\s*(0?\.\d+(?:e[-+]?\d+)?)\b", re.IGNORECASE)
DF_RE = re.compile(r"\bdf\s*=\s*(\d+)\b", re.IGNORECASE)
N_RE = re.compile(r"\bn\s*=\s*(\d+)\b", re.IGNORECASE)
MULT_CORR_RE = re.compile(r"\b(?:Bonferroni|Benjamini|BH|FDR|Holm|Tukey|Dunnett|Sidak|Šidák|family[- ]wise|FWER|adjusted\s+p|q[- ]value)\b", re.IGNORECASE)
PAIRED_RE = re.compile(r"\b(?:paired|matched|within[- ]subject|repeated[- ]measure|crossover|before[- ]and[- ]after)\b", re.IGNORECASE)
INDEP_TEST_RE = re.compile(r"\b(?:independent(?:\s+two[- ]sample)?\s+t[- ]test|unpaired\s+t|Mann[- ]Whitney|Welch)\b", re.IGNORECASE)
LEAKAGE_RE = re.compile(r"\b(?:normaliz\w+|standardiz\w+|scal\w+|imput\w+|feature\s+select\w+|PCA)\b.{0,80}\b(?:before|prior\s+to|entire\s+dataset|all\s+data|full\s+dataset)\b", re.IGNORECASE)
PARAMETRIC_RE = re.compile(r"\b(?:t[- ]test|ANOVA|Pearson|linear\s+regression|z[- ]test)\b", re.IGNORECASE)


def check_text(text: str) -> dict[str, Any]:
    flags: list[dict[str, str]] = []
    pvals = PVAL_RE.findall(text)
    dfs = sorted({int(x) for x in DF_RE.findall(text)})
    ns = sorted({int(x) for x in N_RE.findall(text)})

    # 1. Multiple testing check
    has_corr = bool(MULT_CORR_RE.search(text))
    if len(pvals) >= 3 and not has_corr:
        flags.append({
            "kind": "multiple_testing_unmentioned",
            "severity": "advisory",
            "detail": f"Found {len(pvals)} p-value expressions without mention of multiple-testing correction (e.g., BH/FDR, Bonferroni, Holm).",
        })

    # 2. df vs n arithmetic check (basic single/paired & two-sample heuristic)
    for df in dfs:
        if ns:
            compatible = any(df in (n - 1, n - 2) for n in ns) or any(df == a + b - 2 for a in ns for b in ns)
            if not compatible and df >= max(ns):
                flags.append({
                    "kind": "df_exceeds_or_mismatches_n",
                    "severity": "high_review",
                    "detail": f"Reported df={df} exceeds largest single n={max(ns)} (check for pooled/technical-repeat inflation or missing group n).",
                })

    # 3. Small-n parametric normality risk
    if ns and min(ns) < 15 and PARAMETRIC_RE.search(text):
        flags.append({
            "kind": "small_n_parametric_check",
            "severity": "advisory",
            "detail": f"Parametric test mentioned alongside small n={min(ns)}; verify normality/equal-variance assumptions or consider non-parametric sensitivity.",
        })

    # 4. Paired design vs unpaired test mismatch
    if PAIRED_RE.search(text) and INDEP_TEST_RE.search(text):
        flags.append({
            "kind": "paired_vs_independent_cue_cooccur",
            "severity": "high_review",
            "detail": "Both paired/repeated-design terms and independent/unpaired test terms appear — confirm the test matches the assignment unit.",
        })

    # 5. Train/test preprocessing leakage cue
    leak_hits = [m.group(0)[:100] for m in LEAKAGE_RE.finditer(text)]
    if leak_hits:
        flags.append({
            "kind": "potential_preprocessing_leakage",
            "severity": "high_review",
            "detail": f"Preprocessing before split cue detected: {leak_hits[:3]}",
        })

    return {
        "p_value_count": len(pvals),
        "has_multiple_testing_correction": has_corr,
        "dfs_seen": dfs,
        "ns_seen": ns,
        "flags": flags,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_path", type=Path, help="Text/markdown file or directory to inspect")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        if args.input_path.is_file():
            text = args.input_path.read_text(encoding="utf-8", errors="replace")
        elif args.input_path.is_dir():
            text = "\n".join(
                p.read_text(encoding="utf-8", errors="replace")
                for p in sorted(args.input_path.rglob("*"))
                if p.is_file() and p.suffix.lower() in {".md", ".txt", ".json", ".csv"}
            )
        else:
            raise FileNotFoundError(args.input_path)
        report = check_text(text)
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
