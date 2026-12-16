"""Check cell anchors, normalize compatible measurements and explain pairwise exclusions."""
from __future__ import annotations

import argparse
from decimal import Decimal, localcontext
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import re
import unicodedata

BASE = ("task", "metric", "units", "material", "pollutant", "budget", "value")
MISSING = {"not_reported", "unreadable", "not_checked", "unresolved"}
UNITS = {
    "%": ("%", "1"), "fraction": ("%", "100"),
    "min-1": ("h-1", "60"), "1/min": ("h-1", "60"),
    "h-1": ("h-1", "1"), "1/h": ("h-1", "1"), "s-1": ("h-1", "3600"),
    "mg/L": ("mg/L", "1"), "g/L": ("mg/L", "1000"),
    "min": ("min", "1"), "h": ("min", "60"), "s": ("s", "1"),
    "mg/g": ("mg/g", "1"), "g/kg": ("mg/g", "1"), "m3/kJ": ("m3/kJ", "1"),
    "ppm": ("ppm", "1"), "mM": ("mM", "1"), "kJ/m2": ("kJ/m2", "1")
}
NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d{1,3})?"


def clean(value):
    return " ".join(unicodedata.normalize("NFKC", value).split())


def measurement_unit(value):
    name = clean(value).replace("−", "-").replace("–", "-")
    return UNITS.get(name)


def condition(value):
    text = clean(value)
    hit = re.fullmatch(r"(" + NUMBER + r")\s*(\S+)", text)
    unit = measurement_unit(hit[2]) if hit else None
    if not unit:
        return text
    return str((Decimal(hit[1]) * Decimal(unit[1])).normalize()) + " " + unit[0]


def cell(ref, doc, field):
    docid = doc["source_document_id"]
    c = {"source_document_id": docid, "version": doc["version"]}
    if ref is None:
        return dict(c, state="not_checked")
    if isinstance(ref, dict) and ref.get("missing") in MISSING:
        return dict(c, state=ref["missing"], detail=ref.get("detail", ""))
    if not isinstance(ref, list) or len(ref) not in (2, 3) or not all(
            isinstance(v, str) and v.strip() for v in ref):
        return dict(c, state="invalid_reference")
    raw, pid = ref[:2]
    c.update(paragraph_id=pid, raw=raw)
    text = doc["paragraphs"].get(pid)
    if not text:
        return dict(c, state="missing_paragraph")
    literal = clean(raw)
    if literal.casefold() in {"n/a", "unknown", "not reported", "未报告", "不详", "待核"}:
        return dict(c, state="unresolved")
    source = clean(text)
    if field == "value":
        literal = literal.replace("−", "-")
        source = source.replace("−", "-")
        if not re.fullmatch(NUMBER, literal) or len(literal) > 48:
            return dict(c, state="unresolved_numeric")
        matches = [m for m in re.finditer(re.escape(literal), source)
                   if not re.search(r"[\w.+\-±<>≤≥≈~]", source[m.start()-1:m.start()])
                   and not re.search(r"(?:[+−\-±<>≤≥≈~]|\d,|\d ) *$", source[:m.start()])
                   and not re.match(r"(?:\w|[.,]\d)", source[m.end():])]
    else:
        edge = r"[a-zA-Z0-9_]"
        before = r"(?<![a-zA-Z0-9_])" if re.fullmatch(edge, literal[0]) else ""
        after = r"(?![a-zA-Z0-9_])" if re.fullmatch(edge, literal[-1]) else ""
        matches = list(re.finditer(before + re.escape(literal) + after, source))
    if not matches:
        return dict(c, state="anchor_mismatch")
    if len(matches) != 1:
        return dict(c, state="ambiguous_anchor")
    if len(ref) == 3 and field in {"value", "units"}:
        return dict(c, state="numeric_override")
    c.update(state="located", offset=matches[0].start(), normalized=clean(ref[2]) if len(ref) == 3 else literal)
    return c


def row_for(item, doc, fields):
    cells = {k: cell(item["cells"].get(k), doc, k) for k in fields}
    unresolved = [k for k, c in cells.items() if c["state"] != "located"]
    row = {"id":item["id"], "source_document_id":doc["source_document_id"],
           "version":doc["version"], "study":doc["study"], "cells":cells,
           "issues":unresolved, "conflicts":[], "unit":None, "value":None}
    if not {"units", "value"}.intersection(unresolved):
        unit = measurement_unit(cells["units"]["normalized"])
        if not unit:
            row["issues"].append("unmapped_unit")
        else:
            row["unit"] = unit[0]
            row["value"] = str(Decimal(cells["value"]["normalized"]) * Decimal(unit[1]))
            row["factor"] = unit[1]
    return row


def differences(a, b, fields):
    diff = []
    for key in fields:
        if key == "value":
            continue
        if key == "units":
            if a["unit"] != b["unit"]:
                diff.append(key)
            continue
        u, v = a["cells"][key], b["cells"][key]
        if u["state"] == v["state"] == "located" and condition(u["normalized"]) != condition(v["normalized"]):
            diff.append(key)
    return diff


def contrast(a, b, fields, variable):
    diff = differences(a, b, fields)
    same_source = a["source_document_id"] == b["source_document_id"]
    blocked = list(diff)
    if same_source and variable and variable in blocked:
        blocked.remove(variable)
    reasons = ["different:"+k for k in blocked]
    if not same_source and a["study"] == b["study"]:
        reasons.append("same_study_or_revision")
    reasons += [r["id"]+":"+issue for r in (a, b) for issue in r["issues"]]
    p = {"left":a["id"], "right":b["id"], "different":diff,
         "reasons":reasons, "scope":"within_document" if same_source else "between_documents"}
    if not reasons:
        p["arithmetic"] = {"left_minus_right":str(Decimal(a["value"]) - Decimal(b["value"])),
                           "unit":"percentage points" if a["unit"] == "%" else a["unit"]}
    issues = sorted(set(a["conflicts"] + b["conflicts"]))
    if issues:
        delta = p.pop("arithmetic", None)
        if same_source and delta is not None:
            p["audit_only"] = delta
        p["reasons"] += ["conflict:"+k for k in issues]
    p["status"] = ("separate" if blocked else "review" if p["reasons"] else "aligned")
    return p


def unique(rows, field):
    obj = {}
    for r in rows:
        key = r[field]
        if not isinstance(key, str) or not key.strip() or key in obj:
            raise ValueError("Expected unique nonempty "+field)
        obj[key] = r
    return obj


def validate_pairs(rows, pairs, fields, variable):
    """Check complete coverage and forbid numerical use of excluded pairs."""
    index = unique(rows, "id")
    remaining = set(combinations(index, 2))
    unit_pairs = 0
    for pair in pairs:
        ids = (pair["left"], pair["right"])
        if ids not in remaining:
            raise ValueError("Unknown, reversed or repeated pair")
        remaining.remove(ids)
        a, b = (index[k] for k in ids)
        local = a["source_document_id"] == b["source_document_id"]
        blocked = set(differences(a, b, fields))
        if local and variable:
            blocked.discard(variable)
        issues = a["issues"] or b["issues"] or (not local and a["study"] == b["study"])
        dispute = a["conflicts"] or b["conflicts"]
        expected = "separate" if blocked else "review" if issues or dispute else "aligned"
        if pair["status"] != expected or (pair["scope"] == "within_document") != local:
            raise ValueError("Incorrect pair classification")
        allowed = {"left", "right", "different", "scope", "reasons", "status"}
        delta = ("arithmetic" if expected == "aligned" else
                 "audit_only" if local and dispute and not blocked and not issues else None)
        if delta:
            allowed.add(delta)
        if set(pair) != allowed:
            raise ValueError("Unexpected or missing pair arithmetic")
        if a["unit"] and a["unit"] == b["unit"]:
            unit_pairs += 1
        if delta:
            raw = [Decimal(r["cells"]["value"]["normalized"]) * Decimal(r["factor"]) for r in (a, b)]
            unit = "percentage points" if a["unit"] == "%" else a["unit"]
            if pair[delta] != {"left_minus_right": str(raw[0] - raw[1]), "unit": unit}:
                raise ValueError("Pair calculation differs from raw operands")
    if remaining:
        raise ValueError("Missing pair")
    return dict(rows=len(rows), scaled=sum(r.get("factor", "1") != "1" for r in rows),
                pairs=len(pairs), common_unit=unit_pairs, audit_only=sum("audit_only" in p for p in pairs),
                **{s:sum(p["status"] == s for p in pairs) for s in ("aligned", "review", "separate")})


def compare(packet):
    fields = list(dict.fromkeys([*BASE, *packet.get("conditions", [])]))
    unlisted = {k for r in packet["observations"] for k in r["cells"] if k not in fields}
    if unlisted:
        raise ValueError("Declare extra conditions before comparing: " + str(sorted(unlisted)))
    docs = unique(packet["documents"], "source_document_id")
    rows = unique(packet["observations"], "id")
    variable = packet.get("contrast_field")
    if variable and variable not in ("material", *[k for k in fields if k not in BASE]):
        raise ValueError("Select material or an explicit extra condition as the within-document contrast")
    for doc in docs.values():
        if not doc.get("study") or not doc.get("version"):
            raise ValueError("Specify a study key and a source revision label")
    for claim in packet.get("claims", []):
        if claim["left"] == claim["right"]:
            raise ValueError("Cannot compare a row to itself")
    with localcontext() as context:
        context.prec = 64
        matrix = {key:row_for(item, docs[item["source_document_id"]], fields) for key, item in rows.items()}
        checks = []
        claims = unique(packet.get("claims", []), "id")
        for key, rule in claims.items():
            a, b = matrix[rule["left"]], matrix[rule["right"]]
            src = docs[rule["source_document_id"]]
            relation = rule["relation"]
            quote = cell(rule["evidence"], src, "claim")
            status = "unresolved"
            if relation not in {"same_measurement", "gt", "lt"}:
                raise ValueError("Unknown claim relation")
            if quote["state"] == "located" and a["value"] is not None and b["value"] is not None:
                da, db = Decimal(a["value"]), Decimal(b["value"])
                if relation == "same_measurement":
                    if not (set(differences(a, b, fields)) - {"units"}):
                        status = "unit_conflict" if a["unit"] != b["unit"] else (
                            "value_conflict" if da != db else "same_displayed_value")
                elif relation in {"gt","lt"}:
                    p = contrast(a, b, fields, variable)
                    if p.get("arithmetic"):
                        yes = da > db if relation == "gt" else da < db
                        status = "matches" if yes else "order_conflict"
            checks.append(dict(id=key, left=a["id"], right=b["id"], evidence=quote,
                               relation=relation, status=status))
        # Apply holds only after all independent checks. A disagreement in
        # one claim must not hide another disagreement tested later.
        for check in sorted(checks, key=lambda item: item["id"]):
            if check["status"].endswith("conflict") or check["status"] == "unresolved":
                for side in ("left", "right"):
                    matrix[check[side]]["conflicts"].append(check["id"])
        pairs = [contrast(l, r, fields, variable) for l, r in combinations(matrix.values(), 2)]
        coverage = validate_pairs(list(matrix.values()), pairs, fields, variable)
        coverage.update(order_checks=sum(c["relation"] in {"gt","lt"} and c["status"] != "unresolved" for c in checks),
                        order_conflicts=sum(c["status"] == "order_conflict" for c in checks),
                        unit_conflicts=sum(c["status"] == "unit_conflict" for c in checks))
    absent = sorted(set(docs) - {r["source_document_id"] for r in matrix.values()})
    partial = bool(absent or len(docs)<2 or any(r["issues"] or r["conflicts"] for r in matrix.values()))
    return dict(case_id=packet.get("case_id"), question=packet["question"],
                status="partial" if partial else "checked", conditions=fields,
                contrast_field=variable, documents_without_rows=absent,
                sources={k:{"study":d["study"],"version":d["version"],"source":d.get("source")} for k,d in docs.items()},
                observations=list(matrix.values()), comparisons=pairs, claims=checks, coverage=coverage,
                limits="Exact anchors within supplied paragraphs, not proof of interpretation or a causal effect. No pooling.")


def write(packet_path, destination):
    data = packet_path.read_bytes()
    report = compare(json.loads(data.decode("utf-8-sig")))
    report["input_sha256"] = sha256(data).hexdigest()
    destination.mkdir(exist_ok=False, parents=True)
    (destination / "comparison.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    report = write(args.packet, args.destination)
    print(report["status"], len(report["observations"]), "rows", len(report["comparisons"]), "pairs")

