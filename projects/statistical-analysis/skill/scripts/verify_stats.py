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


def sample_skewness(vals: list[float]) -> float | None:
    """Fisher-Pearson adjusted sample skewness (None if n < 3 or zero variance)."""
    n = len(vals)
    if n < 3:
        return None
    m = statistics.fmean(vals)
    s = statistics.stdev(vals)
    if s == 0:
        return 0.0
    m3 = sum(((x - m) / s) ** 3 for x in vals)
    return (n / ((n - 1) * (n - 2))) * m3


def check_simpsons_paradox(
    rows: list[dict[str, str]],
    group_col: str,
    value_col: str,
    stratum_col: str,
    group_a: str | None = None,
    group_b: str | None = None,
) -> dict[str, Any]:
    """Detect whether the pooled difference (A - B) reverses sign vs within-stratum differences."""
    pooled: dict[str, list[float]] = {}
    strata: dict[str, dict[str, list[float]]] = {}
    for r in rows:
        g = (r.get(group_col) or "").strip()
        s = (r.get(stratum_col) or "").strip()
        raw = (r.get(value_col) or "").strip().replace("\u2212", "-")
        if not g or not s:
            continue
        try:
            v = float(raw)
        except ValueError:
            continue
        pooled.setdefault(g, []).append(v)
        strata.setdefault(s, {}).setdefault(g, []).append(v)
    groups = sorted(pooled.keys())
    if len(groups) < 2:
        return {"checked": False, "reason": "fewer than 2 groups"}
    ga = group_a or groups[0]
    gb = group_b or groups[1]
    if ga not in pooled or gb not in pooled:
        return {"checked": False, "reason": f"groups {ga!r}/{gb!r} missing"}
    pooled_diff = statistics.fmean(pooled[ga]) - statistics.fmean(pooled[gb])
    stratum_diffs: dict[str, float] = {}
    for st_name, gmap in sorted(strata.items()):
        if gmap.get(ga) and gmap.get(gb):
            stratum_diffs[st_name] = round(statistics.fmean(gmap[ga]) - statistics.fmean(gmap[gb]), 6)
    reversed_strata = [
        st_name for st_name, d in stratum_diffs.items()
        if (pooled_diff > 0 and d < 0) or (pooled_diff < 0 and d > 0)
    ]
    unanimous_reversal = bool(stratum_diffs) and len(reversed_strata) == len(stratum_diffs)
    return {
        "checked": True,
        "contrast": f"{ga} - {gb}",
        "pooled_diff": round(pooled_diff, 6),
        "stratum_diffs": stratum_diffs,
        "reversed_strata": reversed_strata,
        "simpsons_paradox_alert": unanimous_reversal,
    }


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
    hedges_g_ci95 = None
    if hedges_g is not None:
        se_g = math.sqrt((na + nb) / (na * nb) + (hedges_g ** 2) / (2.0 * (na + nb)))
        hedges_g_ci95 = [round(hedges_g - 1.96 * se_g, 6), round(hedges_g + 1.96 * se_g, 6)]
    skew_a = sample_skewness(a)
    skew_b = sample_skewness(b)
    small_n_skewed = (min(na, nb) < 15) and (
        (skew_a is not None and abs(skew_a) > 1.0) or (skew_b is not None and abs(skew_b) > 1.0)
    )
    recommended_test = "mann_whitney_u_or_permutation" if small_n_skewed else "welch_t_test"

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
        "hedges_g_ci95": hedges_g_ci95,
        "skewness": {label_a: round(skew_a, 4) if skew_a is not None else None, label_b: round(skew_b, 4) if skew_b is not None else None},
        "small_n_nonnormal_warning": small_n_skewed,
        "recommended_test": recommended_test,
    })
    return out


def analyze_csv(
    csv_path: Path,
    group_col: str,
    value_col: str,
    unit_col: str | None = None,
    stratum_col: str | None = None,
) -> dict[str, Any]:
    groups: dict[str, list[float]] = {}
    unit_groups: dict[str, set[str]] = {}
    raw_rows: list[dict[str, str]] = []
    missing = 0
    with csv_path.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        for row in csv.DictReader(f):
            raw_rows.append(row)
            g = (row.get(group_col) or "").strip()
            raw = (row.get(value_col) or "").strip().replace("\u2212", "-")
            if not g or raw.lower() in {"", "na", "n/a", "nan", "null", "none", "nd"}:
                missing += 1
                continue
            try:
                val = float(raw)
            except ValueError:
                missing += 1
                continue
            groups.setdefault(g, []).append(val)
            if unit_col:
                uid = (row.get(unit_col) or "").strip()
                if uid:
                    unit_groups.setdefault(uid, set()).add(g)
    keys = sorted(groups.keys())
    warnings: list[str] = []
    res: dict[str, Any] = {"missing_or_invalid_rows": missing, "groups": {k: summarize_group(groups[k]) for k in keys}}
    if unit_col:
        cross_group_units = sorted(uid for uid, gs in unit_groups.items() if len(gs) > 1)
        repeated_detected = bool(cross_group_units)
        res["paired_design_check"] = {
            "unit_col": unit_col,
            "cross_group_unit_count": len(cross_group_units),
            "paired_design_detected": repeated_detected,
            "sample_ids": cross_group_units[:5],
        }
        if repeated_detected:
            warnings.append(f"paired_design_detected: {len(cross_group_units)} unit ID(s) appear in multiple groups; do not treat as independent samples")
    if len(keys) >= 2:
        pairs = []
        raw_ps = []
        for i in range(len(keys)):
            for j in range(i + 1, len(keys)):
                cmp = compare_two_groups(groups[keys[i]], groups[keys[j]], keys[i], keys[j])
                cmp["pair"] = f"{keys[i]} vs {keys[j]}"
                pairs.append(cmp)
                raw_ps.append(cmp.get("p_welch") if cmp.get("p_welch") is not None else 1.0)
                if cmp.get("small_n_nonnormal_warning"):
                    warnings.append(f"non_normal_small_n({cmp['pair']}): consider nonparametric/permutation sensitivity check")
        adj = bh_fdr(raw_ps)
        for cmp, q in zip(pairs, adj):
            cmp["p_bh_fdr"] = q
        if len(pairs) > 1:
            warnings.append(f"multiple_comparisons_warning: {len(pairs)} pairwise tests; report BH-FDR/Holm/Tukey adjusted p-values")
        res["pairwise"] = pairs
    if stratum_col:
        sp = check_simpsons_paradox(raw_rows, group_col, value_col, stratum_col)
        res["simpsons_paradox_check"] = sp
        if sp.get("simpsons_paradox_alert"):
            warnings.append(f"simpsons_paradox_alert: pooled effect ({sp['pooled_diff']}) reverses sign vs all strata {sp['stratum_diffs']}")
    res["warnings"] = warnings
    return res


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_path", type=Path, help="CSV file or JSON with {'a': [...], 'b': [...]} / {'pvals': [...]}")
    parser.add_argument("--group-col", default="group")
    parser.add_argument("--value-col", default="value")
    parser.add_argument("--unit-col", default=None, help="Optional unit/subject ID column to detect paired designs")
    parser.add_argument("--stratum-col", default=None, help="Optional stratification column to detect Simpson's paradox")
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
            report = analyze_csv(args.input_path, args.group_col, args.value_col, args.unit_col, args.stratum_col)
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
