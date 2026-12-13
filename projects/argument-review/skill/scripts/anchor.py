"""Resolve review quotations against named, version-specific UTF-8 sources."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re


def load_source(root, source):
    """Keep unavailable evidence explicit; do not mistake a broken file for a blank study."""
    meta = {"file": source["file"], "origin": source.get("origin")}
    try:
        raw = (root / source["file"]).read_bytes()
        meta["sha256"] = sha256(raw).hexdigest()
        if source.get("sha256") and source["sha256"] != meta["sha256"]:
            return {**meta, "state": "source_changed"}, ""
        text = raw.decode("utf-8-sig")
    except (OSError, UnicodeError) as exc:
        return {**meta, "state": "unreadable", "reason": type(exc).__name__}, ""
    if not text.strip() or "\x00" in text or text.startswith("%PDF-"):
        return {**meta, "state": "requires_extraction"}, ""
    return {**meta, "state": "available", "characters": len(text)}, text


def locate(text, quote, line=None):
    """Allow reflow, but never silently change signs, wording, or capitalization."""
    words = quote.split()
    if not words:
        return {"state": "empty_quote"}
    pattern = r"\s+".join(map(re.escape, words))
    # Avoid interpreting 6.5 as evidence inside 16.5 or 6.52.
    if words[0][0].isascii() and words[0][0].isalnum():
        pattern = r"(?<![A-Za-z0-9_])" + pattern
    if words[0][0].isdigit():
        pattern = r"(?<![-−+.])" + pattern
    if words[-1][-1].isascii() and words[-1][-1].isalnum():
        pattern += r"(?![A-Za-z0-9_])"
    if words[-1][-1].isdigit():
        pattern += r"(?!\.\d)"
    hits = []
    for match in re.finditer("(?=(" + pattern + "))", text):
        i, j = match.span(1)
        # A separated sign or digit-group separator can change a quoted magnitude.
        # Ask for a wider excerpt rather than confirming a numeric fragment.
        if words[0][0].isdigit() and re.search(
                r"(?:[-−+]\s*|\d[,.\u00a0\u202f])$", text[:i]):
            continue
        if words[-1][-1].isdigit() and re.match(r"[,\u00a0\u202f]\d", text[j:]):
            continue
        first = text.count("\n", 0, i) + 1
        if line is not None and first != line:
            continue
        hits.append({
            "chars": [i, j], "lines": [first, text.count("\n", 0, j) + 1],
            "segment": text.count("\f", 0, i) + 1,
            "verbatim": text[i:j],
            "before": text[max(0, i - 60):i], "after": text[j:j + 60],
        })
        if len(hits) == 2:
            return {"state": "ambiguous", "first_two": hits}
    return {"state": "located", **hits[0]} if hits else {"state": "no_match"}


def audit(spec, root):
    sources = {name: load_source(root, src) for name, src in spec["sources"].items()}
    rows = []
    ids = set()
    for row in spec["checks"]:
        if row["id"] in ids:
            raise ValueError("Duplicate check ID: " + str(row["id"]))
        ids.add(row["id"])
        anchors = []
        for item in row.get("anchors", []):
            meta, text = sources.get(item["source"], ({"state": "unknown_source"}, ""))
            result = {"state": meta["state"]}
            if meta["state"] == "available":
                result = locate(text, item["quote"], item.get("line"))
            anchors.append({**item, **result})
        verified = bool(anchors) and all(a["state"] == "located" for a in anchors)
        status = row["status"]
        if status not in {"issue", "pass", "pending", "unchecked"}:
            raise ValueError("Unrecognized status: " + str(status))
        if status in {"pass", "issue"} and not verified:
            status = "pending"
        rows.append({**row, "anchors": anchors, "proposed": row["status"], "status": status,
                     "all_located": verified})
    return {
        "case_id": spec["case_id"], "scope": spec["scope"],
        "sources": {k: v[0] for k, v in sources.items()}, "checks": rows,
        "needs_review": [r["id"] for r in rows if r["status"] in {"pending", "unchecked"}],
        "notice": "Quotation presence only. Assess support, scope and severity against context.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path, help="New JSON file")
    args = parser.parse_args()
    try:
        plan = json.loads(args.plan.read_text(encoding="utf-8-sig"))
        data = audit(plan, args.plan.parent)
        with args.output.open("x", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2, allow_nan=False)
            handle.write("\n")
    except (ValueError, TypeError, KeyError, OSError, AttributeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
