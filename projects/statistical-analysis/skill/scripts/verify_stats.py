#!/usr/bin/env python3
"""Deterministic statistical recomputation helper for statistical-analysis.

Stdlib-first (descriptive stats, Welch t-statistic/df, Cohen's d, Hedges' g,
95% CI, BH-FDR adjusted p-values), with optional SciPy exact p-values & Mann-Whitney U.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any


def bh_fdr(pvals: list[float]) -> list[float]:
    m = len(pvals)
    if m == 0:
        return []
    indexed = sorted(enumerate(pvals), key=lambda x: x[1])
    adj = [0.0] * m
    running_min = 1.0
    for rank in range(m, 0, -1):
        orig_idx, p = indexed[rank - 1]
        running_min = min(running_min, p * m / rank)
        adj[orig_idx] = min(1.0, max(0.0, running_min))
    return [round(x, 6) for x in adj]


def _normal_two_sided_p(z: float) -> float:
    return 2.0 * 0.5 * math.erfc(abs(z) / math.sqrt(2.0))


def summarize_group(vals: list[float]) -> dict[str, Any]:
    n = len(vals)
    if n == 0:
        return {"n": 0}
    sorted_v = sorted(vals)
    mean = statistics.fmean(vals)
    sd = statistics.stdev(vals) if n >= 2 else None
    se = (sd / math.sqrt(n)) if sd is not None else None
    return {
        "n": n,
        "mean": round(mean, 6),
        "sd": round(sd, 6) if sd is not None else None,
        "se": round(se, 6) if se is not None else None,
        "median": round(statistics.median(sorted_v), 6),
        "min": round(sorted_v[0], 6),
        "max": round(sorted_v[-1], 6),
    }


def compare_two_groups(a: list[float], b: list[float], label_a: str = "A", label_b: str = "B") -> dict[str, Any]:
    sa, sb = summarize_group(a), summarize_group(b)
    out: dict[str, Any] = {label_a: sa, label_b: sb}
    if len(a) < 2 or len(b) < 2:
        out["status"] = "insufficient_n_for_inference"
        return out
    ma, mb = statistics.fmean(a), statistics.fmean(b)
    va, vb = statistics.variance(a), statistics.variance(b)
    na, nb = len(a), len(b)
    diff = ma - mb
    se_welch = math.sqrt(va / na + vb / nb)
    t_stat = diff / se_welch if se_welch > 0 else None
    denom = ((va / na) ** 2 / (na - 1)) + ((vb / nb) ** 2 / (nb - 1))
    df_welch = ((va / na + vb / nb) ** 2 / denom) if denom > 0 else None
    sp2 = (((na - 1) * va) + ((nb - 1) * vb)) / (na + nb - 2)
    cohens_d = (diff / math.sqrt(sp2)) if sp2 > 0 else None
    j_corr = 1.0 - (3.0 / (4.0 * (na + nb - 2) - 1.0)) if (na + nb) > 2 else 1.0
    hedges_g = (cohens_d * j_corr) if cohens_d is not None else None

    p_welch = None
    ci95 = None
    mw_p = None
    scipy_used = False
    try:
        from scipy import stats  # type: ignore

        scipy_used = True
        p_welch = float(stats.ttest_ind(a, b, equal_var=False).pvalue)
        tcrit = float(stats.t.ppf(0.975, df_welch)) if df_welch else 1.96
        ci95 = [round(diff - tcrit * se_welch, 6), round(diff + tcrit * se_welch, 6)]
        mw_p = float(stats.mannwhitneyu(a, b, alternative="two-sided").pvalue)
    except Exception:
        if t_stat is not None:
            p_welch = _normal_two_sided_p(t_stat)
        ci95 = [round(diff - 1.96 * se_welch, 6), round(diff + 1.96 * se_welch, 6)]

    out.update({
        "status": "computed",
        "scipy_exact": scipy_used,
        "diff_a_minus_b": round(diff, 6),
        "se_welch": round(se_welch, 6),
        "t_welch": round(t_stat, 6) if t_stat is not None else None,
        "df_welch": round(df_welch, 4) if df_welch is not None else None,
        "ci95_diff": ci95,
        "p_welch": round(p_welch, 6) if p_welch is not None else None,
        "p_mann_whitney": round(mw_p, 6) if mw_p is not None else None,
        "cohens_d": round(cohens_d, 6) if cohens_d is not None else None,
        "hedges_g": round(hedges_g, 6) if hedges_g is not None else None,
    })
    return out


def analyze_csv(csv_path: Path, group_col: str, value_col: str) -> dict[str, Any]:
    groups: dict[str, list[float]] = {}
    missing = 0
    with csv_path.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        for row in csv.DictReader(f):
            g = (row.get(group_col) or "").strip()
            raw = (row.get(value_col) or "").strip().replace("\u2212", "-")
            if not g or raw.lower() in {"", "na", "n/a", "nan", "null", "none", "nd"}:
                missing += 1
                continue
            try:
                groups.setdefault(g, []).append(float(raw))
            except ValueError:
                missing += 1
    keys = sorted(groups.keys())
    res: dict[str, Any] = {"missing_or_invalid_rows": missing, "groups": {k: summarize_group(groups[k]) for k in keys}}
    if len(keys) >= 2:
        pairs = []
        raw_ps = []
        for i in range(len(keys)):
            for j in range(i + 1, len(keys)):
                cmp = compare_two_groups(groups[keys[i]], groups[keys[j]], keys[i], keys[j])
                cmp["pair"] = f"{keys[i]} vs {keys[j]}"
                pairs.append(cmp)
                raw_ps.append(cmp.get("p_welch") if cmp.get("p_welch") is not None else 1.0)
        adj = bh_fdr(raw_ps)
        for cmp, q in zip(pairs, adj):
            cmp["p_bh_fdr"] = q
        res["pairwise"] = pairs
    return res


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_path", type=Path, help="CSV file or JSON with {'a': [...], 'b': [...]} / {'pvals': [...]}")
    parser.add_argument("--group-col", default="group")
    parser.add_argument("--value-col", default="value")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        if args.input_path.suffix.lower() == ".json":
            spec = json.loads(args.input_path.read_text(encoding="utf-8"))
            if "pvals" in spec and "a" not in spec:
                report = {"pvals": spec["pvals"], "bh_fdr": bh_fdr([float(x) for x in spec["pvals"]])}
            else:
                report = compare_two_groups([float(x) for x in spec["a"]], [float(x) for x in spec["b"]], spec.get("label_a", "A"), spec.get("label_b", "B"))
                if "pvals" in spec:
                    report["bh_fdr"] = bh_fdr([float(x) for x in spec["pvals"]])
        else:
            report = analyze_csv(args.input_path, args.group_col, args.value_col)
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
