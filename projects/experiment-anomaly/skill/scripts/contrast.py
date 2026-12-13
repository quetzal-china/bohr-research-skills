"""Auditable same-coordinate contrasts for two named series. Python 3.10+."""
import argparse
import csv
from collections import defaultdict
from decimal import Decimal, InvalidOperation
import hashlib
import io
import json
from pathlib import Path
import re
from statistics import median

FIELDS = ("group", "metric", "unit", "x", "arm", "value", "source")
ARMS = ("reference", "comparison")
K = Decimal("0.67448975")
LIMIT = Decimal("3.5")


def decimal(raw):
    if not isinstance(raw, str) or not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", raw):
        return None
    try:
        v = Decimal(raw)
    except (InvalidOperation, TypeError):
        return None
    return v if v.is_finite() and abs(v.adjusted()) < 100 else None


def summarize(series):
    if not series:
        return {"n": 0}
    values = [point["value"] for point in series]
    steps = [b - a for a, b in zip(values, values[1:])]
    reversals = [series[i]["x"] for i in range(1, len(steps))
                 if steps[i - 1] * steps[i] < 0]
    return {"n": len(values), "first": series[0], "last": series[-1],
            "change": values[-1] - values[0] if steps else None,
            "up": sum(i > 0 for i in steps), "flat": steps.count(0),
            "down": sum(i < 0 for i in steps),
            "strict_reversal_x": reversals,
            "largest_absolute_step": None if not steps else max(map(abs, steps))}


def contrast(cells, tolerance):
    series = {arm: [] for arm in ARMS}
    pairs, excluded = [], []
    for x, arms in sorted(cells.items()):
        valid = {}
        reasons = []
        for arm in ARMS:
            items = arms.get(arm, [])
            if len(items) != 1:
                reasons.append(arm + ("_duplicate" if items else "_absent"))
            elif items[0]["value"] is None:
                reasons.append(arm + "_unusable")
            else:
                valid[arm] = items[0]
        if len(valid) == 2 and valid["reference"]["source"] == valid["comparison"]["source"]:
            reasons.append("same_source_both_arms")
            valid.clear()
        for arm, item in valid.items():
            series[arm].append({"x": x, **item})
        if reasons:
            excluded.append({"x": x, "reasons": reasons, "records": dict(arms)})
            continue
        delta = valid["comparison"]["value"] - valid["reference"]["value"]
        pairs.append({"x": x, **valid, "delta": delta, "abs_delta": abs(delta)})
    diffs = [item["delta"] for item in pairs]
    center = median(diffs) if pairs else None
    mad = median(abs(d - center) for d in diffs) if pairs else None
    reason = "few_pairs" if len(pairs) < 5 else ("zero_mad" if not mad else None)
    for pair in pairs:
        z = None if reason else K * (pair["delta"] - center) / mad
        pair.update(modified_z=z, review_tail=None if reason else abs(z) > LIMIT,
                    exceeds_limit=None if tolerance is None else pair["abs_delta"] > tolerance)
    largest = max(map(abs, diffs), default=None)
    return {"trends": {name: summarize(points) for name, points in series.items()},
            "paired_trends": {arm: summarize([{"x": p["x"], **p[arm]} for p in pairs])
                              for arm in ARMS},
            "positive_deltas": sum(d > 0 for d in diffs),
            "negative_deltas": sum(d < 0 for d in diffs),
            "paired_n": len(pairs), "median_delta": center, "mad": mad,
            "screen_unavailable": reason, "absolute_limit": tolerance,
            "largest_gap_x": [p["x"] for p in pairs if p["abs_delta"] == largest],
            "review_tail_x": None if reason else [p["x"] for p in pairs if p["review_tail"]],
            "exceeds_limit_x": None if tolerance is None else [p["x"] for p in pairs if p["exceeds_limit"]],
            "pairs": pairs, "unpaired": excluded}


def analyze(raw, tolerance=None):
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
    if not reader.fieldnames or not set(FIELDS).issubset(reader.fieldnames) or len(set(reader.fieldnames)) != len(reader.fieldnames):
        raise ValueError("Require distinct columns including " + ",".join(FIELDS))
    groups = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    units = defaultdict(set)
    rejected = []
    seen = 0
    for row in reader:
        seen += 1
        data = {key: (row.get(key) or "").strip() for key in FIELDS}
        x = decimal(data["x"])
        group = tuple(data[k] for k in FIELDS[:3])
        bad_key = not all(group) or x is None or data["arm"] not in ARMS
        malformed = None in row or not data["source"] or row.get("value") is None
        if bad_key or malformed:
            rejected.append({"csv_end_line": reader.line_num, "reason": "invalid_identity_or_shape",
                             "fields": data})
        if bad_key:
            continue
        units[group[:2]].add(group[2])
        quality = (row.get("quality") or "").strip()
        value = decimal(data["value"]) if not malformed and quality in ("", "ok") else None
        groups[group][x][data["arm"]].append({
            "source": data["source"], "csv_end_line": reader.line_num,
            "raw": data["value"], "quality": quality, "value": value})
    if tolerance is not None:
        tolerance = decimal(str(tolerance))
        if tolerance is None or tolerance < 0 or len(groups) != 1:
            raise ValueError("An absolute limit requires one series group and a finite nonnegative number")
    results = [{**dict(zip(FIELDS[:3], key)), **contrast(cells, tolerance)}
               for key, cells in sorted(groups.items())]
    mixed = [{"group": g, "metric": m, "units": sorted(u)}
             for (g, m), u in units.items() if len(u) > 1]
    partial = not results or rejected or mixed or any(r["unpaired"] or r["screen_unavailable"] for r in results)
    return {"status": "partial" if partial else "computed", "rows": seen,
            "sha256": hashlib.sha256(raw).hexdigest(), "rejected": rejected,
            "mixed_units": mixed, "groups": results,
            "rule": "comparison - reference; abs(0.67448975 * (delta - median)/MAD) > 3.5 for review only"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--limit", help="Absolute difference tolerance for a single series group")
    args = parser.parse_args()
    try:
        report = analyze(args.csv.read_bytes(), args.limit)
        payload = json.dumps(report, default=str, ensure_ascii=False, indent=2)
        with args.out.open("x", encoding="utf-8") as stream:
            stream.write(payload + "\n")
    except (ValueError, OSError, csv.Error) as exc:
        parser.exit(2, str(exc) + "\n")
    print(report["status"], report["rows"], "rows,", len(report["groups"]), "groups")


if __name__ == "__main__":
    main()
