"""Render an editable manuscript, with explicit links to each fact and earlier revision."""
from __future__ import annotations

import argparse
import csv
from difflib import unified_diff
from hashlib import sha256
import json
from pathlib import Path
import re

KEY = re.compile(r"[A-Za-z][A-Za-z0-9_.-]*")
TOKEN = re.compile(r"\{\{(@?)([A-Za-z][A-Za-z0-9_.-]*)\}\}")


def digest(data):
    return sha256(data).hexdigest()


def read_facts(path):
    rows = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        for number, row in enumerate(csv.DictReader(f), 1):
            if None in row or not all(row.get(k) and row[k].strip() for k in ("key", "value", "source", "locator")):
                raise ValueError(f"Fact {number} needs key, value, source, locator")
            k = row["key"]
            if not KEY.fullmatch(k) or k in rows:
                raise ValueError(f"Invalid or duplicate key at fact {number}: {k}")
            if "\n" in row["value"] or "\r" in row["value"] or TOKEN.search(row["value"]):
                raise ValueError(f"Use one literal line per value: {k}")
            rows[k] = {**row, "fact_record": number}
    return rows


def compose(template, facts):
    text, occurrences, review = [], [], []
    for i, line in enumerate(template.splitlines(), 1):
        parts, offset, cursor = [], 0, 0
        for match in TOKEN.finditer(line):
            literal = line[cursor:match.start()]
            parts.append(literal)
            offset += len(literal)
            hidden, key = match.groups()
            if key not in facts:
                raise ValueError(f"Unknown key {key} on line {i}")
            value = "" if hidden else facts[key]["value"]
            occurrences.append(dict(key=key, line=i, start=offset, end=offset + len(value),
                                    use="context" if hidden else "literal"))
            parts.append(value)
            cursor = match.end()
            offset += len(value)
        parts.append(line[cursor:])
        visible = {k for hidden, k in TOKEN.findall(line) if not hidden}
        for key in sorted(visible):
            required = set((facts[key].get("requires") or "").split())
            if required - visible:
                review.append(dict(line=i, kind="inspect_scope", key=key, missing=sorted(required - visible)))
        residue = TOKEN.sub("", line)
        if "{{" in residue or "}}" in residue:
            review.append(dict(line=i, kind="check_literal_braces"))
        if re.search(r"\d", residue):
            review.append(dict(line=i, kind="inspect_unbound_numbers"))
        text.append("".join(parts))
    return "\n".join(text) + "\n", occurrences, review


def render(template, facts_path, output, previous=None):
    facts = read_facts(facts_path)
    draft, links, review = compose(template.read_text(encoding="utf-8-sig"), facts)
    lines = draft.splitlines()
    used = {link["key"] for link in links}
    for x in links:
        if x["use"] == "literal" and lines[x["line"]-1][x["start"]:x["end"]] != facts[x["key"]]["value"]:
            raise ValueError(f"Misplaced anchor {x['key']}")
    result = dict(
        template_sha256=digest(template.read_bytes()), ledger_sha256=digest(facts_path.read_bytes()),
        draft_sha256=digest(draft.encode("utf8")), facts=facts, occurrences=links,
        unused=sorted(facts.keys() - used), review=review,
        scope="Literal mapping only. Review meaning, citations, missing evidence and all unbound text."
    )
    if previous:
        old = json.loads((previous / "evidence.json").read_text(encoding="utf8"))
        old_bytes = (previous / "draft.md").read_bytes()
        if old["draft_sha256"] != digest(old_bytes):
            raise ValueError("Previous draft changed after export. Reconcile edits into its template first.")
        keys = {link["key"] for link in old["occurrences"]} | used
        changes = []
        for key in sorted(keys):
            a, b = old["facts"].get(key, {}), facts.get(key, {})
            changeset = sorted(k for k in a.keys() | b.keys()
                               if k != "fact_record" and a.get(k) != b.get(k))
            def places(seq):
                return [(x["line"], x["use"]) for x in seq if x["key"] == key]
            before, after = places(old["occurrences"]), places(links)
            if changeset or before != after:
                changes.append(dict(key=key, old_uses=before, new_uses=after, fields=changeset,
                                    old_fact=a, new_fact=b))
        result["previous_draft_sha256"] = old["draft_sha256"]
        result["changes"] = changes
        result["changed_value_keys"] = [c["key"] for c in changes if "value" in c["fields"]]
        result["changed_scope_keys"] = [c["key"] for c in changes if any(
            k in c["fields"] for k in ("requires", "qualifier", "basis"))]
        diff = "".join(unified_diff(old_bytes.decode("utf8").splitlines(True),
                                    draft.splitlines(True), fromfile="previous/draft.md", tofile="draft.md"))
    output.mkdir(parents=True, exist_ok=False)
    (output / "draft.md").write_bytes(draft.encode("utf8"))
    (output / "evidence.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf8", newline="\n")
    if previous:
        (output / "changes.diff").write_bytes(diff.encode("utf8"))
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("template", "facts", "out"):
        p.add_argument(name, type=Path)
    p.add_argument("--previous", type=Path)
    args = p.parse_args()
    try:
        report = render(args.template, args.facts, args.out, args.previous)
    except (ValueError, OSError, KeyError, csv.Error) as exc:
        p.exit(2, f"{exc}\n")
    print("mapped", len(report["occurrences"]), "review", len(report["review"]),
          "changed keys", len(report.get("changes", [])))


if __name__ == "__main__":
    main()
