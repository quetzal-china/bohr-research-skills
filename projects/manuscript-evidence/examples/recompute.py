"""Rebuild sufficient statistics from two unedited R data tables. No source rows are distributed."""
from collections import defaultdict
from hashlib import sha256
import math
from pathlib import Path
import statistics as st
from urllib.request import urlopen

TABLES = "https://raw.githubusercontent.com/wch/r-source/trunk/src/library/datasets/data/"


def source(key, folder):
    if folder is None:
        with urlopen(TABLES + key + ".tab", timeout=45) as response:
            return response.read()
    return (folder / (key + ".tab")).read_bytes()


def sufficient(folder):
    speed = source("morley", folder)
    air = source("airquality", folder)
    header, *rows = [s.split() for s in speed.decode("utf8").splitlines() if s.strip()]
    assert header == ["Expt", "Run", "Speed"] and len(rows) == 100
    expts = defaultdict(dict)
    for rid, group, index, x in rows:
        g, j = int(group), int(index)
        assert int(rid) == (g-1)*20+j and j not in expts[g]
        expts[g][j] = int(x)
    assert set(expts) == set(range(1,6))
    blocks = []
    for g in sorted(expts):
        assert set(expts[g]) == set(range(1,21))
        v = [expts[g][j] for j in range(1,21)]
        blocks.append(dict(group=g, n=len(v), total=sum(v), squares=sum(x*x for x in v),
                           adjacent_r=round(st.correlation(v[:-1],v[1:]),6)))
    header, *rows = [s.split() for s in air.decode("utf8").splitlines() if s.strip()]
    assert header == ["Ozone", "Solar.R", "Wind", "Temp", "Month", "Day"] and len(rows) == 153
    dates = [(int(r[4]), int(r[5])) for r in rows]
    assert dates == [(m, day) for m,n in zip(range(5,10),[31,30,31,31,30]) for day in range(1,n+1)]
    samples = []
    for m in range(5,10):
        daily = [r for r in rows if int(r[4]) == m]
        observed = [int(r[0]) for r in daily if r[0] != "NA"]
        full = [int(r[0]) for r in daily if "NA" not in r]
        samples.append(dict(month=m, days=len(daily), observed=len(observed), total=sum(observed),
                            complete=len(full), complete_total=sum(full)))
    return {"morley":blocks, "airquality":samples,
            "hashes":{"morley":sha256(speed).hexdigest(), "airquality":sha256(air).hexdigest()}}


def critical95(df):
    """Invert the central probability by integrating cos(theta) ** (df - 1).
    For t >= 0 take theta = atan(t / sqrt(df)), then bisect the normalized integral.
    """
    if df not in {3,4,79,99}:
        raise ValueError("Only the four demonstration degrees of freedom are supported")

    def integral(theta):
        s,c = math.sin(theta), math.cos(theta)
        value = theta if df%2 else s
        for k in range(2+(df-1)%2, df, 2):
            value = (s*c**(k-1)+(k-1)*value)/k
        return value

    lo, hi = 0.0, math.pi/2
    target = 0.95*integral(hi)
    for _ in range(60):
        mid = (lo+hi)/2
        if integral(mid) < target:
            lo = mid
        else:
            hi = mid
    return math.tan(mid)*math.sqrt(df)


def summarize(groups):
    assert len(groups) in (4,5)
    assert all(g["n"] == 20 for g in groups)
    n = sum(g["n"] for g in groups)
    count = len(groups)
    means = [g["total"]/g["n"] for g in groups]
    mu = 299000 + st.mean(means)
    se = st.stdev(means)/math.sqrt(count)
    total = sum(g["total"] for g in groups)
    pooled = math.sqrt((sum(g["squares"] for g in groups) - total**2/n)/(n-1)/n)
    width = se*critical95(count-1)
    naive = pooled*critical95(n-1)
    return dict(groups=count, runs=n, mean=mu, df=count-1, lower=mu-width, upper=mu+width,
                run_df=n-1, run_lower=mu-naive, run_upper=mu+naive,
                min_lag=min(r["adjacent_r"] for r in groups),
                max_lag=max(r["adjacent_r"] for r in groups))
