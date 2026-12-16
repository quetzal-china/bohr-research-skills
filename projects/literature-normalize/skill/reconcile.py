"""Normalize linked literature observations without averaging evidence."""
import argparse
from collections import Counter, defaultdict
import csv
from decimal import Decimal, localcontext, ROUND_HALF_EVEN
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import re

KEY = ("document", "version", "entity", "condition", "observation", "metric")
REQUIRED = ("id", "locator", *KEY, "value", "unit")
OPTIONAL = ("minus", "plus", "low", "high", "operator", "uncertainty", "locale")
OPS = {"": "=", "=": "=", "<": "<", ">": ">", "<=": "<=", ">=": ">=", "≤": "<=", "≥": ">="}
SIGNS = str.maketrans({"−": "-", "–": "-", "＋": "+", "－": "-"})


def number(text, locale):
    """Lex only the declared numeric convention. Unit strings never pass through this."""
    text = str(text).strip().translate(SIGNS)
    if locale not in {"dot", "comma"}:
        raise ValueError("unknown_locale")
    if locale == "comma":
        if "." in text:
            raise ValueError("ambiguous_separator")
        text = text.replace(",", ".")
    if len(text) > 100 or not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,3})?", text):
        raise ValueError("ambiguous_number")
    return Fraction(Decimal(text))


def render(value, places):
    if value is None:
        return ""
    with localcontext() as ctx:
        ctx.prec = max(50, len(str(abs(value.numerator))) + len(str(value.denominator)) + places + 4)
        ctx.rounding = ROUND_HALF_EVEN
        return format(Decimal(value.numerator) / Decimal(value.denominator), f".{places}f")


def coefficient(value):
    # Convert decimal text instead of taking the binary representation of a float.
    return Fraction(str(value))


def configuration(rules):
    columns = {}
    if set(rules.get("columns", {})) - set(REQUIRED + OPTIONAL):
        raise ValueError("Unknown target column")
    for key in REQUIRED + OPTIONAL:
        for name in [key] + rules.get("columns", {}).get(key, []):
            if columns.setdefault(name, key) != key:
                raise ValueError("Ambiguous column: " + name)
    if not rules.get("metrics") or not rules.get("revision"):
        raise ValueError("Need a rules revision and metric definitions")
    names = {}
    unit_ids = set()
    for metric, definition in rules["metrics"].items():
        if not metric or not definition.get("target") or not definition.get("units"):
            raise ValueError("Metric needs a name, target and unit map")
        for alias in [metric] + definition.get("aliases", []):
            names.setdefault(alias, set()).add(metric)
        for unit, transform in definition["units"].items():
            if not unit or not transform.get("id") or coefficient(transform["factor"]) <= 0:
                raise ValueError("Unit conversion requires an id and strictly positive scale")
            if transform["id"] in unit_ids:
                raise ValueError("Duplicate conversion id")
            unit_ids.add(transform["id"])
            coefficient(transform.get("offset", "0"))
        if not 0 <= definition.get("places", 8) <= 20:
            raise ValueError("Choose between 0 and 20 decimal places for display")
        if "min" in definition and "max" in definition and coefficient(definition["min"])>coefficient(definition["max"]):
            raise ValueError("Invalid limits")
    return columns, names


def fields(row, columns):
    projected, extras, flags = {}, {}, []
    for original, value in row.items():
        if original not in columns:
            extras[original] = value
            continue
        key = columns[original]
        text = "" if value is None else str(value).strip()
        if key in projected and projected[key] != text:
            flags.append("column_collision:" + key)
        else:
            projected[key] = text
    return projected, extras, flags


def measure(row, definition, rules):
    transform = definition["units"].get(row["unit"])
    if not transform:
        raise ValueError("unknown_unit")
    scale = coefficient(transform["factor"])
    bias = coefficient(transform.get("offset", "0"))
    locale = row.get("locale") or rules.get("locale", "dot")
    operator = OPS.get(row.get("operator", ""))
    if operator is None:
        raise ValueError("unknown_operator")
    offsets = bool(row.get("minus") or row.get("plus"))
    interval = bool(row.get("low") or row.get("high"))
    if int(offsets) + int(interval) + int(operator != "=") > 1:
        raise ValueError("mixed_measure_types")
    if (offsets or interval) and not row.get("uncertainty"):
        raise ValueError("unknown_interval_semantics")
    v = None if interval and not row.get("value") else number(row["value"], locale) * scale + bias
    low = high = None
    if offsets:
        if not row.get("minus") or not row.get("plus"):
            raise ValueError("incomplete_errors")
        lower, upper = number(row["minus"], locale), number(row["plus"], locale)
        if lower > 0 or upper < 0:
            raise ValueError("expected_signed_errors")
        low, high = v + scale * lower, v + scale * upper
    if interval:
        if not row.get("low") or not row.get("high"):
            raise ValueError("incomplete_interval")
        low, high = (number(row[key], locale) * scale + bias for key in ("low", "high"))
        if low > high or (v is not None and not low <= v <= high):
            raise ValueError("invalid_interval")
    if not offsets and not interval and row.get("uncertainty"):
        raise ValueError("uncertainty_without_bounds")
    for key, direction in (("min", -1), ("max", 1)):
        checked = [v] if v is not None else [low, high]
        if key in definition and any(direction * (x - coefficient(definition[key])) > 0 for x in checked):
            raise ValueError("outside_" + key)
    places = definition.get("places", 8)
    displayed = [render(x, places) for x in (v,low,high)]
    if any(x is not None and x and Decimal(shown) == 0 for x,shown in zip((v,low,high),displayed)):
        raise ValueError("increase_display_precision")
    if low is not None and low != high and displayed[1]==displayed[2]:
        raise ValueError("interval_collapsed_at_precision")
    return {
        "operator": operator, "unit": definition["target"], "uncertainty": row.get("uncertainty", ""),
        "value": displayed[0], "low": displayed[1], "high": displayed[2],
        "exact": [None if x is None else str(x) for x in (v, low, high)],
        "rule": transform["id"], "formula": f"target = ({scale}) * source + ({bias})",
        "locale": locale, "places": places
    }


def signature(result):
    return result["operator"], result["uncertainty"], result["unit"], tuple(result["exact"])


def reconcile(rows, rules):
    columns, names = configuration(rules)
    missing = set(rules.get("missing", [])) | {""}
    items, groups, identifiers = [], defaultdict(list), defaultdict(list)
    unknown_identity = set(rules.get("unknown_identity", ["?", "unknown", "not reported"]))
    for i, raw in enumerate(rows, start=1):
        if not isinstance(raw, dict):
            raise ValueError(f"Record {i} must be a JSON object")
        row, extras, flags = fields(raw, columns)
        item = {"record": i, "raw": raw, "fields": row, "extra": extras, "issues": flags,
                "steps": ["C01", "C02"], "state": "review"}
        items.append(item)
        for key in REQUIRED:
            if key == "value" and not row.get(key) and row.get("low") and row.get("high"):
                continue
            if row.get(key, "") in missing or (key in KEY and row.get(key) in unknown_identity):
                flags.append("missing:" + key)
        if row.get("id") not in missing and row.get("id"):
            identifiers[row["id"]].append(item)
        canonical = names.get(row.get("metric"), set())
        if len(canonical) != 1:
            flags.append("ambiguous_or_unknown_metric")
            continue
        if any(row.get(k,"") in missing | unknown_identity for k in KEY) or any(
                "column_collision:" + k in flags for k in KEY):
            continue
        entity = rules.get("entities_by_document", {}).get(row["document"], {}).get(row["entity"], row["entity"])
        if not isinstance(entity, str) or not entity.strip():
            flags.append("ambiguous_entity")
            continue
        key = {k: row[k] for k in KEY}
        key.update(entity=entity, metric=next(iter(canonical)))
        item["key"] = key
        groups[tuple(key[k] for k in KEY)].append(item)
        if flags:
            continue
        item["steps"].append("C03")
        try:
            item["normalized"] = measure(row, rules["metrics"][key["metric"]], rules)
        except ValueError as exc:
            flags.append(str(exc))
    for rid, matches in identifiers.items():
        if len(matches) > 1:
            for item in matches:
                item["issues"].append("duplicate_id")
    table, buckets = [], defaultdict(list)
    for key, cluster in sorted(groups.items()):
        failed = any(it["issues"] for it in cluster)
        signatures = {signature(it["normalized"]) for it in cluster if not it["issues"]}
        for it in cluster:
            it["steps"].append("C04")
        if failed or len(signatures) != 1:
            display_keys = {(it["normalized"]["value"],it["normalized"]["low"],it["normalized"]["high"],
                             it["normalized"]["uncertainty"],it["normalized"]["operator"])
                            for it in cluster if not it["issues"]}
            for it in cluster:
                if len(signatures) > 1 and len(display_keys) == 1:
                    it["issues"].append("equal_only_after_rounding")
                if len(signatures) > 1:
                    it["issues"].append("same_measurement_conflict")
                if not it["issues"]:
                    it["issues"].append("incomplete_peer")
            continue
        cluster.sort(key=lambda x: x["fields"]["id"])
        primary = cluster[0]
        target = primary["fields"]["id"]
        for it in cluster:
            it["state"] = "kept" if it is primary else "repeat_extraction"
            it["target"] = target
        norm = primary["normalized"]
        result = dict(id=target, **primary["key"], **{k:norm[k] for k in
            ("operator","value","unit","low","high","uncertainty")})
        result.update(exact=norm["exact"], members=[it["fields"]["id"] for it in cluster])
        table.append(result)
        buckets[(key[2], key[5])].append(result)
    comparisons = []
    for (entity, metric), subset in sorted(buckets.items()):
        if len(subset) < 2:
            continue
        comparisons.append({"entity": entity, "metric": metric, "ids": [r["id"] for r in subset],
                            "same_tuple": len({signature(r) for r in subset}) == 1,
                            "action": "retain_separate_contexts"})
    counts = Counter(it["state"] for it in items)
    counts["input"] = len(items)
    review = [{"record": it["record"], "id": it["fields"].get("id"), "issues": it["issues"]}
              for it in items if it["state"] == "review"]
    return dict(status="empty" if not items else "partial" if review else "complete",
                counts=dict(counts), rules=rules, data=table, ledger=items, review=review, sets=comparisons,
                unmapped=dict(Counter(k for item in items for k in item["extra"])))


def unique(items):
    if len(dict(items)) != len(items):
        raise ValueError("Duplicate JSON keys")
    return dict(items)


def load(path, encoding):
    if path.suffix.lower()==".csv":
        with path.open(encoding=encoding, newline="") as f:
            reader=csv.DictReader(f, strict=True)
            if not reader.fieldnames or len(set(reader.fieldnames))!=len(reader.fieldnames):
                raise ValueError("Missing or repeated CSV header")
            data=list(reader)
            if any(None in row or None in row.values() for row in data):
                raise ValueError("Inconsistent CSV field count")
    else:
        data=json.loads(path.read_text(encoding=encoding), object_pairs_hook=unique,
                        parse_int=str, parse_float=str)
    if not isinstance(data,list):
        raise ValueError("Expected a JSON list of rows or a CSV")
    return data


def export(data, destination):
    destination.mkdir(exist_ok=False, parents=True)
    for name in ("ledger", "review", "sets", "rules"):
        (destination/(name+".json")).write_text(
            json.dumps(data[name], ensure_ascii=False, indent=2)+"\n", encoding="utf8")
    cols=("id", *KEY, "operator", "value", "unit", "low", "high", "uncertainty", "exact", "members")
    with (destination/"data.csv").open("x", encoding="utf8", newline="") as f:
        writer=csv.DictWriter(f,fieldnames=cols)
        writer.writeheader()
        for row in data["data"]:
            writer.writerow({**row, **{k:json.dumps(row[k],ensure_ascii=False) for k in ("members","exact")}})
    summary={k:data[k] for k in ("counts","status","sha256","encoding","unmapped")}
    (destination/"summary.json").write_text(json.dumps(summary, indent=2)+"\n",encoding="utf8")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("rows",type=Path)
    p.add_argument("rules",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--encoding",default="utf-8-sig")
    args=p.parse_args()
    try:
        rows=load(args.rows,args.encoding)
        rules=json.loads(args.rules.read_text(encoding="utf-8-sig"), object_pairs_hook=unique, parse_float=str)
        result=reconcile(rows,rules)
        result["sha256"]={key:sha256(path.read_bytes()).hexdigest() for key,path in
                          [("input",args.rows),("rules",args.rules)]}
        result["encoding"]=args.encoding
        export(result,args.out)
        print(json.dumps(result["counts"]))
    except (OSError,LookupError,ValueError,csv.Error,ZeroDivisionError) as exc:
        p.error(str(exc))


if __name__=="__main__":
    main()

