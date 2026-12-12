"""Clean a delimited research table using documented, field-specific rules."""

import argparse
import csv
import hashlib
import io
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal, DecimalException, localcontext
from pathlib import Path
from tempfile import TemporaryDirectory


NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
CENSOR = re.compile(r"(<=|<|≤|>=|>|≥)\s*(.+)")


def decimal(value):
    if not NUMBER.fullmatch(value):
        raise ValueError("invalid decimal")
    number = Decimal(value)
    if len(number.as_tuple().digits) > 1000 or abs(number.as_tuple().exponent) > 1000:
        raise ValueError("unsupported decimal precision or exponent")
    return number


def fixed(number):
    if not number:
        return "0"
    rendered = format(number, "f")
    return rendered.rstrip("0").rstrip(".") if "." in rendered else rendered


def convert(text, rule, unit):
    number = decimal(text)
    factor = "1"
    if "unit_column" in rule:
        factor = rule.get("factors", {}).get(unit)
        if factor is None:
            raise LookupError("unknown_unit")
    with localcontext() as context:
        context.prec = 2000
        return number * decimal(factor)


def cell(raw, row, rule):
    value = raw.strip() if rule.get("trim") else raw
    missing = rule.get("missing", {"": "blank"})
    if value in missing:
        return "", [missing[value]], False, {"state": missing[value]}
    kind = rule.get("type", "text")
    if kind == "text":
        value = value.casefold() if rule.get("casefold") else value
        return value, [], False, {"state": "valid"}
    if kind == "datetime":
        try:
            stamp = datetime.strptime(value, rule["format"])
            if stamp.tzinfo:
                stamp = stamp.astimezone(timezone.utc)
            return stamp.isoformat(), [], False, {"state": "valid"}
        except ValueError:
            return value, ["invalid_datetime"], True, {"state": "invalid_datetime"}

    unit = row[rule["unit_column"]].strip() if "unit_column" in rule else None
    bound = CENSOR.fullmatch(value) if rule.get("censored") else None
    try:
        converted = convert(bound[2] if bound else value, rule, unit)
    except LookupError:
        return value, ["unknown_unit"], True, {"state": "unknown_unit"}
    except (ValueError, DecimalException):
        return value, ["invalid_number"], True, {"state": "invalid_number"}
    evidence = {"state": "valid"}
    if unit is not None:
        evidence.update(source_unit=unit, unit=rule["unit"], factor=rule["factors"][unit])
    if bound:
        operator = {"≤": "<=", "≥": ">="}.get(bound[1], bound[1])
        evidence.update(state="censored", operator=operator, limit=fixed(converted))
        return "", ["censored"], False, evidence
    outside = ("min" in rule and converted < decimal(rule["min"])) or (
        "max" in rule and converted > decimal(rule["max"])
    )
    return fixed(converted), ["outside_range"] if outside else [], False, evidence


def read_table(raw, encoding, delimiter):
    stream = io.StringIO(raw.decode(encoding), newline="")
    reader = csv.reader(stream, delimiter=delimiter, strict=True)
    header = next(reader, [])
    if not header or "" in header or len(header) != len(set(header)):
        raise ValueError("blank, missing or duplicate header")
    header_end = reader.line_num
    for row in reader:
        if len(row) != len(header):
            raise ValueError(f"row ending on physical line {reader.line_num} has wrong field count")
        yield reader.line_num, dict(zip(header, row))
    if reader.line_num == header_end:
        raise ValueError("header only: no records")


def validate(config, columns):
    rules = config["fields"]
    keys = config["keys"]
    if not keys or len(set(keys)) != len(keys) or set(keys) - set(columns):
        raise ValueError("keys must name distinct source columns")
    if set(rules) - set(columns):
        raise ValueError("field rules name missing source columns")
    targets = {rule["unit_column"] for rule in rules.values() if "unit_column" in rule}
    if targets - set(columns) or targets.intersection(keys):
        raise ValueError("source unit columns must exist and must not be part of the key")
    if any(name in rules for name in targets):
        raise ValueError("unit columns are controlled by their numeric field rules")
    if len(targets) != sum("unit_column" in rule for rule in rules.values()):
        raise ValueError("each source unit column must have exactly one numeric owner")
    missing_states = {"blank", "not_detected", "not_measured", "missing"}
    allowed = {"type", "trim", "casefold", "missing", "format", "censored",
               "unit_column", "unit", "factors", "min", "max"}
    for field, rule in rules.items():
        kind = rule.get("type", "text")
        if set(rule) - allowed or kind not in {"text", "decimal", "datetime"}:
            raise ValueError(f"{field}: unrecognized rule or type")
        if set(rule.get("missing", {}).values()) - missing_states:
            raise ValueError(f"{field}: unrecognized missing state")
        if kind == "datetime" and not rule.get("format"):
            raise ValueError(f"{field}: datetime needs a format")
        if kind != "decimal" and set(rule).intersection({"min", "max", "factors", "unit_column", "censored"}):
            raise ValueError(f"{field}: numeric rules require decimal fields")
        if ("unit_column" in rule) != ("factors" in rule):
            raise ValueError(f"{field}: unit_column and factors are required together")
        if "unit_column" in rule:
            factors = rule["factors"]
            if not rule.get("unit") or not factors or any(decimal(v) <= 0 for v in factors.values()):
                raise ValueError(f"{field}: specify target unit and positive factors")
            if rule["unit"] not in factors or decimal(factors[rule["unit"]]) != 1:
                raise ValueError(f"{field}: target unit must carry factor 1")
        bounds = {bound: decimal(rule[bound]) for bound in ("min", "max") if bound in rule}
        if len(bounds) == 2 and bounds["min"] > bounds["max"]:
            raise ValueError(f"{field}: minimum exceeds maximum")


def clean(raw, config):
    source = list(read_table(raw, config.get("encoding", "utf-8-sig"), config.get("delimiter", ",")))
    columns = list(source[0][1])
    validate(config, columns)
    rules = config["fields"]
    keys = config["keys"]
    diagnostics = defaultdict(Counter)
    groups = defaultdict(list)
    invalid_keys = defaultdict(list)
    ledger = []
    for line, original in source:
        entry = {"line_end": line, "raw": original, "cleaned": original.copy(), "fields": {}}
        ledger.append(entry)
        blocked = False
        invalid_key = False
        for field, rule in rules.items():
            value, flags, invalid, evidence = cell(original[field], original, rule)
            entry["cleaned"][field] = value
            if "source_unit" in evidence:
                entry["cleaned"][rule["unit_column"]] = rule["unit"]
            evidence["flags"] = flags
            entry["fields"][field] = evidence
            diagnostics[field].update(flags)
            blocked |= invalid
            invalid_key |= invalid and field in keys
        key = tuple(entry["cleaned"][field] for field in keys)
        if blocked or any(not part.strip() for part in key):
            entry["disposition"] = "invalid" if blocked else "missing_key"
            if blocked and not invalid_key and all(part.strip() for part in key):
                invalid_keys[key].append(line)
            continue
        groups[key].append(entry)

    duplicate_groups = conflict_groups = 0
    for key, group in groups.items():
        first = group[0]
        rows = [entry["line_end"] for entry in group] + invalid_keys[key]
        # Qualify blank cells with their measurement states and retained censor limits.
        same = all(
            entry["cleaned"] == first["cleaned"]
            and all(
                tuple(evidence.get(k) for k in ("state", "operator", "limit"))
                == tuple(first["fields"][field].get(k) for k in ("state", "operator", "limit"))
                for field, evidence in entry["fields"].items()
            )
            for entry in group[1:]
        )
        if not same or invalid_keys[key]:
            conflict_groups += 1
            for entry in group:
                entry.update(disposition="key_conflict", related_lines=sorted(rows))
            continue
        duplicate_groups += len(group) > 1
        first["disposition"] = "kept"
        for entry in group[1:]:
            entry.update(disposition="duplicate", kept_line=first["line_end"])

    retained = [entry["cleaned"] for entry in ledger if entry["disposition"] == "kept"]
    counts = Counter(entry["disposition"] for entry in ledger)
    quality = {
        "input_rows": len(source),
        "output_rows": len(retained),
        "dispositions": dict(counts),
        "duplicate_groups": duplicate_groups,
        "conflict_groups": conflict_groups,
        "field_diagnostics": {field: dict(diagnostics[field]) for field in rules},
        "output_blank_counts": {
            field: sum(row[field] == "" for row in retained) for field in columns
        },
    }
    assert sum(counts.values()) == len(source) and counts["kept"] == len(retained)
    return columns, retained, ledger, quality


def run(source, rules, output):
    raw = source.read_bytes()
    rule_bytes = rules.read_bytes()
    config = json.loads(rule_bytes)
    columns, retained, ledger, quality = clean(raw, config)
    quality["source_sha256"] = hashlib.sha256(raw).hexdigest()
    quality["rules_sha256"] = hashlib.sha256(rule_bytes).hexdigest()
    if output.exists() or output.is_symlink():
        raise ValueError("output must be a fresh directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    names = ["clean.csv", "ledger.jsonl", "quality.json", "measurements.csv"]
    with TemporaryDirectory(dir=output.parent) as temp:
        staging = Path(temp) / "run"
        staging.mkdir()
        with (staging / names[0]).open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=columns, lineterminator="\n")
            writer.writeheader()
            writer.writerows(retained)
        with (staging / names[1]).open("w", encoding="utf-8") as handle:
            for entry in ledger:
                handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
        (staging / names[2]).write_text(
            json.dumps(quality, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        with (staging / names[3]).open("w", encoding="utf-8", newline="") as handle:
            fields = ["clean_row", "source_line_end", "field", "observation_type",
                      "value", "operator", "limit", "unit", "flags"]
            writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
            writer.writeheader()
            kept = (entry for entry in ledger if entry["disposition"] == "kept")
            for clean_row, entry in enumerate(kept, start=1):
                for field, rule in config["fields"].items():
                    if rule.get("type") != "decimal":
                        continue
                    evidence = entry["fields"][field]
                    state = evidence["state"]
                    writer.writerow({
                        "clean_row": clean_row,
                        "source_line_end": entry["line_end"],
                        "field": field,
                        "observation_type": "measured" if state == "valid" else state,
                        "value": entry["cleaned"][field] if state == "valid" else "",
                        "operator": evidence.get("operator", ""),
                        "limit": evidence.get("limit", ""),
                        "unit": rule.get("unit", ""),
                        "flags": "|".join(evidence["flags"]),
                    })
        staging.rename(output)
    return quality


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("rules", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        quality = run(args.source, args.rules, args.output)
    except (OSError, ValueError, LookupError, TypeError, AttributeError, csv.Error, DecimalException) as exc:
        print(f"Cleaning failed: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(quality, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
