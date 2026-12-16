"""Independent cell means, within-stratum differences and direct interaction tests."""
import argparse
import csv
from collections import defaultdict, Counter
from contextlib import closing
import hashlib
from itertools import combinations
import json
from math import comb, fsum, isfinite, sqrt
import platform
from pathlib import Path
import re
import sqlite3
import sys
import warnings

import numpy as np
import scipy
from scipy import stats


def load(path, table=None):
    if table is None:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            names = reader.fieldnames
            if not names or len(set(names)) != len(names) or not all(names):
                raise ValueError("Need unique nonempty column headers")
            rows = list(reader)
            if any(None in r or None in r.values() for r in rows):
                raise ValueError("CSV row length differs from header")
            return rows, dict(csv_fields=names, order="CSV records after header, starting at 1")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", table):
        raise ValueError("Supply one simple table name")
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        if not db.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name=? AND "
                          "upper(sql) NOT LIKE 'CREATE VIRTUAL TABLE%'", (table,)).fetchone():
            raise ValueError("Unknown table, view or virtual table")
        db.row_factory = sqlite3.Row
        sql = f'SELECT * FROM "{table}"'
        schema = [dict(r) for r in db.execute(f'PRAGMA table_info("{table}")')]
        return [dict(r) for r in db.execute(sql)], dict(sql=sql, schema=schema,
            sqlite=sqlite3.sqlite_version, order="Fetch sequence only. Use unit ID for lookup.")


def text(value):
    return "" if value is None else str(value).strip()


def clean(rows, plan):
    cols = [plan["id"], plan["group"], plan["value"]]
    if plan.get("stratum"):
        cols.append(plan["stratum"])
    if plan.get("unit_field"):
        cols.append(plan["unit_field"])
    if len(set(cols)) != len(cols):
        raise ValueError("Column roles must differ")
    groups = plan["levels"]
    strata = plan["strata"] if plan.get("stratum") else ["all"]
    for labels in (groups, strata):
        if not isinstance(labels,list) or not labels or not all(isinstance(s, str) and s.strip() == s and s for s in labels) or len(set(labels)) != len(labels):
            raise ValueError("Expected unique ordered text levels")
    if len(groups) < 2:
        raise ValueError("Need at least two prespecified levels")
    if any(not isinstance(plan.get(key), str) or text(plan[key]).casefold() in {"","?","n/a","unknown","未知"}
           for key in ("unit","observation")):
        raise ValueError("Resolve units and independent observation before inference")
    missing = set(plan.get("missing", ["", "NA", "N/A"]))
    log, units = [], defaultdict(list)
    for seq, raw in enumerate(rows, 1):
        if not all(k in raw for k in cols):
            raise ValueError("Check data dictionary and field mapping")
        rid, group, val = (text(raw[k]) for k in cols[:3])
        stratum = text(raw[plan["stratum"]]) if plan.get("stratum") else "all"
        unit = text(raw[plan["unit_field"]]) if plan.get("unit_field") else plan["unit"]
        entry = dict(row=seq, id=rid, stratum=stratum, group=group, raw=val, unit=unit)
        log.append(entry)
        if not rid or rid in missing:
            entry["status"] = "missing_id"
        else:
            units[rid].append(entry)
    cells = {(s, g): [] for s in strata for g in groups}
    for entries in units.values():
        if len({(e["stratum"], e["group"], e["raw"], e["unit"]) for e in entries}) > 1:
            for e in entries:
                e["status"] = "conflicting_id"
            continue
        r = entries[0]
        for duplicate in entries[1:]:
            duplicate.update(status="duplicate", first=r["row"])
        key = r["stratum"], r["group"]
        if key not in cells:
            r["status"] = "unmapped_level"
        elif r["unit"] != plan["unit"]:
            r["status"] = "check_unit"
        elif not r["raw"] or r["raw"] in missing:
            r["status"] = "missing_value"
        elif not re.fullmatch(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?", r["raw"]) or not isfinite(float(r["raw"])):
            r["status"] = "invalid_numeric"
        else:
            r.update(status="used", value=float(r["raw"]))
            cells[key].append(r)
    return log, cells, strata, groups


def describe(entries):
    values = [r["value"] for r in entries]
    n = len(values)
    if not n:
        return dict(n=0, sd=None, flags=["empty"])
    q1, med, q3 = np.quantile(values, [.25,.5,.75], method="linear").tolist()
    fence = (q3-q1)*1.5
    atypical = []
    for e in entries:
        e["outside_fence"] = e["value"] < q1-fence or e["value"] > q3+fence
        if e["outside_fence"]:
            atypical.append(e["id"])
    sd = float(np.std(values, ddof=1)) if n > 1 else None
    shapiro = float(stats.shapiro(values).pvalue) if 3 <= n <= 5000 and sd else None
    flags = []
    if n < 10:
        flags.append("small_cell")
    if sd == 0:
        flags.append("constant")
    if atypical:
        flags.append("review_extremes_retained")
    if shapiro is not None and shapiro < .05:
        flags.append("shape_review")
    if all(x.is_integer() for x in values):
        flags.append("integer_observations")
    return dict(n=n, mean=fsum(values)/n, sd=sd, q1=q1, median=med, q3=q3, minimum=min(values),
                maximum=max(values), shapiro_p=shapiro, outside_ids=atypical, flags=flags)


def contrast(spec, stats_by_cell, m, alpha):
    result = dict(terms=[dict(stratum=s,group=g,weight=c,n=stats_by_cell[(s,g)]["n"])
                         for (s,g),c in spec])
    if any(not stats_by_cell[k]["n"] for k, _ in spec):
        return dict(result, reason="empty_cell")
    diff = fsum(c*stats_by_cell[k]["mean"] for k,c in spec)
    result["estimate"] = diff
    if any(not stats_by_cell[k]["sd"] for k, _ in spec):
        return dict(result, reason="insufficient_replication_or_constant")
    variances = [(c*c*stats_by_cell[k]["sd"]**2/stats_by_cell[k]["n"],stats_by_cell[k]["n"])
                 for k,c in spec]
    variance = fsum(v for v,_ in variances)
    se = sqrt(variance)
    df = variance**2/fsum(v**2/(n-1) for v,n in variances)
    t = diff/se
    p = float(stats.t.sf(abs(t),df))*2
    def bounds(level):
        width = float(stats.t.isf(level/2,df))*se
        return [diff-width, diff+width]
    result.update(se=se, t=t, df=df, p=p, p_adjusted=min(1,m*p), marginal_ci=bounds(alpha),
                  simultaneous_ci=bounds(alpha/m), reject_adjusted=(m*p < alpha))
    return result


def exact_sensitivity(left,right):
    """Two-sided permutation of labels conditional on exchangeability, not a mean test under unequal variances."""
    data = left+right
    n, k = len(data), len(left)
    if n > 500:
        return dict(reason="enumeration_budget")
    total = comb(n,k)
    if total > 60000:
        return dict(reason="enumeration_budget",assignments=total if total < 10**12 else ">1e12")
    pooled = fsum(data)
    def gap(x):
        return abs(fsum(x)*n - pooled*k)
    observed = gap(left)
    upper = sum(gap(x) >= observed - 1e-12*observed for x in combinations(data,k))
    return dict(assignments=total, extreme=upper, p=upper/total)


def analyse(rows, plan):
    if plan.get("design") != "independent":
        raise ValueError("Only independent cells. Use the actual paired, clustered or time-series design.")
    alpha = plan.get("alpha",.05)
    if not 0 < alpha < 1:
        raise ValueError("Check alpha")
    log, cells, strata, groups = clean(rows,plan)
    summaries = {k:describe(v) for k,v in cells.items()}
    values = {k:[r["value"] for r in v] for k,v in cells.items()}
    levene = None
    if all(s["sd"] for s in summaries.values()):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            p=float(stats.levene(*values.values(),center="median").pvalue)
            if isfinite(p):
                levene=p
    jobs = []
    for low, high in combinations(groups,2):
        contrasts = {s:[((s,high),1),((s,low),-1)] for s in strata}
        for s,weights in contrasts.items():
            jobs.append(("difference",weights))
        for a,b in combinations(strata,2):
            jobs.append(("interaction",contrasts[b]+[(key,-sign) for key,sign in contrasts[a]]))
    m = len(jobs)
    results = []
    for typ,weights in jobs:
        c = contrast(weights,summaries,m,alpha)
        c["type"] = typ
        if typ=="difference" and plan.get("exchangeability_check") and "t" in c:
            c["exchangeability_sensitivity"] = exact_sensitivity(*(values[k] for k,_ in weights))
        results.append(c)
    counts = dict(Counter(x["status"] for x in log))
    incomplete = any(s not in {"used","duplicate"} for s in counts) or any("reason" in c for c in results)
    return dict(status="partial" if incomplete else "computed",plan=plan,rows=log,counts=counts,
                summary=[dict(stratum=s,group=g,**desc) for (s,g),desc in summaries.items()],
                levene_median_p=levene,method="Welch-Satterthwaite, two-sided, Bonferroni",
                alpha=alpha,family_size=m,results=results,
                caveats=["Conditional on independent units and a common outcome scale.",
                         "Small or skewed cells require review. Diagnostics do not establish assumptions.",
                         "Intervals cover mean contrasts, not individuals. Non-rejection does not establish equality.",
                         "Permutation, if requested, assumes exchangeability. It does not replace the family test."])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input",type=Path)
    parser.add_argument("plan",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    plan=json.loads(args.plan.read_text(encoding="utf-8-sig"))
    rows,source=load(args.input,plan.get("table"))
    report=analyse(rows,plan)
    report.update(source=dict(source,sha256=hashlib.sha256(args.input.read_bytes()).hexdigest(),records=len(rows)),
                  environment=dict(python=platform.python_version(),numpy=np.__version__,scipy=scipy.__version__))
    body=json.dumps(report,ensure_ascii=False,allow_nan=False,indent=2)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open("x",encoding="utf8") as f:
        f.write(body+"\n")
    print(report["status"],report["counts"],"family",report["family_size"])


if __name__=="__main__":
    main()

