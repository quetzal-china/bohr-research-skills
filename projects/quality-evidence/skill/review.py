"""Replay claim-specific evidence checks. Does not infer scientific validity from phrase matches."""
from pathlib import Path
import argparse
import json
import hashlib
import re
import unicodedata

STATUS = {"supported", "possible", "observed", "unknown", "na"}


def normalize(text):
    # Preserve signs, units, digits and case. Don't delete end-of-line hyphens.
    return " ".join(unicodedata.normalize("NFC", text).split())


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()


def anchor(document, claim):
    locator = claim.get("locator")
    quote = normalize(claim.get("quote", ""))
    result = {"locator": locator, "quote": quote}
    if claim.get("doc") != document["id"] or claim.get("version") != document["version"]:
        return dict(result, issue="source_or_version")
    if not locator or locator not in document["units"]:
        return dict(result, issue="unavailable")
    text = normalize(document["units"][locator])
    if not quote:
        return dict(result, issue="empty_quote")
    pattern = re.escape(quote)
    if quote[0].isdigit():
        pattern = r"(?<![\d.,+\-−])" + pattern
    if quote[-1].isdigit():
        pattern += r"(?!\d|[.,]\d)"
    hits = []
    for match in re.finditer("(?=" + pattern + ")", text):
        start = match.start()
        if quote[0].isdigit() and re.search(r"[+\-−]\s*$|\d[,\u202f]\s*$", text[:start]):
            continue
        hits.append(start)
    if len(hits) != 1:
        return dict(result, issue="ambiguous" if hits else "unlocated")
    start = hits[0]
    return dict(result, normalized_span=[start, start + len(quote)],
                unit_sha256=hashlib.sha256(text.encode()).hexdigest())


def assess(document, vote):
    original = vote.get("status")
    if original not in STATUS:
        raise ValueError("Use the documented status labels")
    anchors = [anchor(document, a) for a in vote.get("anchors", [])]
    missing = [a["issue"] for a in anchors if "issue" in a]
    if original not in {"unknown", "na"} and not anchors:
        missing.append("no_anchor")
    if not vote.get("why", "").strip():
        missing.append("no_reason")
    if original == "unknown" and not vote.get("need", "").strip():
        missing.append("no_recovery_step")
    available = not missing
    return {"reviewer": vote["reviewer"], "requested": original,
            "status": original if available else "unknown",
            "why": vote.get("why") if available else "Evidence check pending. Inspect omitted or ambiguous units.",
            "need": vote.get("need") if available else "Recover the cited version and inspect its context.",
            "anchors": anchors, "issues": missing}


def review(bundle):
    doc = bundle["document"]
    if not all(doc.get(k) for k in ("id", "version", "source")) or not isinstance(doc["units"], dict):
        raise ValueError("Provide document identity, source, version and a unit map")
    checks = bundle["checks"]
    ids = [r["id"] for r in checks]
    if not ids or len(set(ids)) != len(ids):
        raise ValueError("Use unique check IDs")
    votes = {key: {} for key in ids}
    for v in bundle["votes"]:
        if not v.get("reviewer") or v["check"] not in votes or v["reviewer"] in votes[v["check"]]:
            raise ValueError("Bad check ID or duplicate reviewer for a check")
        votes[v["check"]][v["reviewer"]] = assess(doc, v)
    decisions = {}
    for d in bundle.get("decisions", []):
        if d["check"] not in ids or d["check"] in decisions:
            raise ValueError("Unknown or duplicate adjudication")
        decisions[d["check"]] = d
    rows = []
    for check in checks:
        k = check["id"]
        reviews = list(votes[k].values())
        statuses = {r["status"] for r in reviews}
        flags = []
        if len(statuses) == 1:
            status = next(iter(statuses))
        else:
            status = "unknown"
            flags.append("disagreement" if reviews else "not_reviewed")
        decision = decisions.get(k)
        if decision:
            if len(statuses) < 2 or not decision.get("by") or not decision.get("reason", "").strip():
                raise ValueError("Only adjudicate a documented disagreement, with identity and rationale")
            status = votes[k][decision["select"]]["status"]
            flags.append("adjudicated")
        rows.append({"check": check, "status": status, "flags": flags,
                     "reviews": reviews, "decision": decision})
    relevant = [r["status"] for r in rows if r["check"].get("critical", True) and r["status"] != "na"]
    if "observed" in relevant:
        grade = "direct_limitation"
    elif not relevant or "unknown" in relevant:
        grade = "undetermined"
    elif "possible" in relevant:
        grade = "conditional"
    else:
        grade = "supported_within_scope"
    return {"claim": bundle["claim"], "source": {k: v for k, v in doc.items() if k != "units"},
            "document_sha256": digest(doc), "protocol_sha256": digest([bundle["claim"], checks]),
            "input_sha256": digest(bundle), "rows": rows, "grade": grade,
            "critical_limits": [r["check"]["id"] for r in rows
                                if r["check"].get("critical", True) and r["status"] in ("possible", "observed", "unknown")],
            "needs_review": [r["check"]["id"] for r in rows
                             if r["status"] in ("unknown", "possible", "observed") or any(v["issues"] for v in r["reviews"])],
            "partial": any(r["status"] == "unknown" for r in rows) or not relevant,
            "scope_note": "Grades concern only the declared claim. A located phrase is not a semantic verdict."}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", type=Path)
    ap.add_argument("output", type=Path, nargs="?")
    ap.add_argument("--out", dest="out_opt", type=Path, help="Output JSON path (alternative to positional output)")
    args = ap.parse_args()
    out_path = args.out_opt or args.output
    if out_path is None:
        ap.error("Provide an output path positionally or via --out")
    try:
        data = json.loads(args.input.read_text(encoding="utf-8-sig"))
        result = review(data)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open("x", encoding="utf8") as f:
            json.dump(result, f, indent=2, ensure_ascii=False)
        print(result["grade"], "review", result["needs_review"])
    except (TypeError, KeyError, ValueError, OSError) as err:
        ap.exit(2, f"{err}\n")


if __name__ == "__main__":
    main()

