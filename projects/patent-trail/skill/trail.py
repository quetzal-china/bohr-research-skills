"""Find identifier hits, direct document links and topic evidence in an approved index."""
import argparse
from itertools import combinations
from pathlib import Path
import hashlib
import json
import re
import unicodedata


def folded(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def number(text):
    """Formatting variants only. Keep country, kind code, year and leading zeros."""
    return re.sub(r"[\s,./-]", "", unicodedata.normalize("NFKC", text).upper())


def matches(text, phrase):
    phrase = folded(phrase)
    if not phrase:
        return False
    left = r"(?<![a-z0-9])" if phrase[0].isascii() else ""
    right = r"(?![a-z0-9])" if phrase[-1].isascii() else ""
    return bool(re.search(left + re.escape(phrase) + right, folded(text)))


def evidence(record, groups):
    hits = []
    for i, terms in enumerate(groups):
        if not terms or not isinstance(terms, list):
            raise ValueError("Provide non-empty arrays of synonyms")
        for field in ("title", "terms"):
            text = record.get(field, "")
            words = [t for t in terms if matches(text, t)]
            if words:
                hits.append(dict(group=i, field=field, phrases=words,
                                 locator=record["locator"]))
                break
    return hits


def keys(row):
    for field in ("publication", "application", "pct"):
        if row.get(field):
            yield field, number(row[field])
    for value in row.get("priorities", []):
        yield "priority", number(value)


def correction_audit(row):
    """Surface text affected by a supplied certificate, never infer live status."""
    refs = row.get("claim_parents", {})
    direct, affected, alerts = set(), set(), []
    notes = row.get("corrections", [])
    if row.get("certificate_page") and not notes:
        alerts.append("missing_certificate_annotation")
    for note in notes:
        claims = note.get("claims", [])
        if (not note.get("locator") or not note.get("issued")
                or note.get("section") not in ("abstract", "claims")
                or (note["section"] == "claims") != bool(claims)
                or (note.get("publication") and number(note["publication"]) != number(row["publication"]))
                or (row.get("certificate_page") and note.get("page") != row["certificate_page"])
                or any(type(x) is not int or not 0 < x <= row.get("claim_count", 0) for x in claims)):
            alerts.append("verify_correction_target")
            continue
        direct.update(claims)
    if direct and not refs:
        alerts.append("dependencies_unchecked")
    if not all(str(n).isdigit() and 0 < int(n) <= row.get("claim_count", 0)
               and isinstance(parents, list)
               and all(type(x) is int and 0 < x < int(n) for x in parents)
               for n, parents in refs.items()):
        alerts.append("verify_dependency_graph")
        refs = {}
    affected.update(direct)
    while True:
        other = {int(n) for n, parents in refs.items() if affected.intersection(parents)}
        if other <= affected:
            break
        affected.update(other)
    return sorted(direct), sorted(affected - direct), alerts


def search(payload):
    query = payload["query"]
    kind = query.get("field", "any")
    if kind not in {"any", "publication", "application", "priority", "pct"}:
        raise ValueError("Unknown identifier field")
    needle = number(query.get("number", ""))
    if query.get("number") and not re.fullmatch(r"[A-Z]{2,5}\d[A-Z0-9]*", needle):
        raise ValueError("Supply a country or PCT prefix and an unambiguous identifier")
    groups = query.get("patent_groups", [])
    paper_groups = query.get("paper_groups", [])
    if not (needle or groups or paper_groups):
        raise ValueError("Supply a number or topic")
    patents, papers, skipped, review = [], [], [], []
    for pos, row in enumerate(payload["records"]):
        # No reuse of an undeclared or restricted record, including its identifier.
        if row.get("access") != "shareable_metadata":
            skipped.append({"row": pos, "reason": "access_not_confirmed"})
            continue
        if not all(row.get(k) for k in ("title", "source", "locator", "checked", "version")):
            skipped.append({"row": pos, "reason": "source_incomplete"})
            continue
        item = {f: row[f] for f in ("title", "source", "locator", "checked", "version")}
        item["row"] = pos
        if row.get("type") == "paper":
            item.update(doi=row.get("doi"), hits=evidence(row, paper_groups))
            papers.append(item)
            continue
        if row.get("type") != "patent" or not row.get("publication"):
            skipped.append({"row": pos, "reason": "missing_document_identity"})
            continue
        pub = number(row["publication"])
        if not re.fullmatch(r"[A-Z]{2}\d{4,14}[A-Z]\d?", pub):
            skipped.append({"row": pos, "reason": "check_publication_and_kind"})
            continue
        item.update(publication=pub, current_legal_status="unknown",
                    publication_as_read=row["publication"],
                    exact_fields=[k for k, v in keys(row) if needle and v == needle and kind in ("any", k)],
                    hits=evidence(row, groups))
        for f in ("application", "pct", "priorities", "publication_date", "filing_date",
                  "priority_dates", "prior_publication", "wo_reference", "claim_locator",
                  "claim_count", "corrections", "authority"):
            if f in row:
                item[f] = row[f]
        changed, indirect, alerts = correction_audit(row)
        item.update(corrected_claims=changed, check_references=indirect)
        if alerts:
            item["correction_review"] = alerts
        if row.get("claim_parents"):
            item["claim_parents"] = row["claim_parents"]
        for alert in alerts:
            review.append({"row": pos, "reason": alert})
        if row.get("claim_boundary") == "merged":
            review.append({"row": pos, "reason": "verify_claim_boundaries_on_original"})
        patents.append(item)

    # Pairwise edges only. No transitive expansion through a shared priority.
    edges, candidates = [], []
    direct = {p["row"] for p in patents if p["exact_fields"]}
    for a, b in combinations(patents, 2):
        pa, pb = a["publication"], b["publication"]
        pair = [a["row"], b["row"]]
        if pa == pb:
            review.append({"rows": pair, "reason": "duplicate_publication_compare_sources"})
            continue
        reasons = []
        for field in ("application", "pct"):
            left, right = number(a.get(field, "")), number(b.get(field, ""))
            if left and left == right:
                if field == "pct" and re.fullmatch(r"PCT[A-Z]{2}\d{10}", left):
                    reasons.append([field, left])
                if field == "application" and pa[:2] == pb[:2] == left[:2] and re.fullmatch(r"[A-Z]{2}\d{6,14}", left):
                    reasons.append([field, left])
        for x, y in ((a, pb), (b, pa)):
            if x["publication"][:2] == y[:2] and number(x.get("prior_publication", "")) == y:
                reasons.append(["prior_publication", y])
            ref = number(x.get("wo_reference", ""))
            if re.fullmatch(r"WO\d{10}", ref) and re.fullmatch(ref + r"A\d", y):
                reasons.append(["wo_base_only", ref])
        overlap = sorted({number(p) for p in a.get("priorities", []) if p} &
                         {number(p) for p in b.get("priorities", []) if p})
        official = all(r.get("authority") in ("facsimile", "official_xml") for r in (a, b))
        strong = official and any(reason[0] != "wo_base_only" for reason in reasons)
        if strong and pa[:2] == pb[:2] and any(k == "prior_publication" for k,v in reasons):
            if all(r.get("application") for r in (a,b)) and number(a["application"]) != number(b["application"]):
                review.append({"rows": pair, "reason": "application_conflict"})
                strong = False
        if strong and all(r.get("pct") for r in (a, b)) and number(a["pct"]) != number(b["pct"]):
            review.append({"rows": pair, "reason": "pct_conflict"})
            strong = False
        if not (overlap or reasons):
            continue
        edges.append({"rows": pair, "keys": reasons, "common_priorities": overlap,
                      "direct_document_link": strong,
                      "sources": [a["locator"], b["locator"]]})
        if strong and direct.intersection(pair):
            candidates.extend(pair)
        if not strong:
            review.append({"rows": pair, "reason": "unconfirmed_relation"})
        if strong and any(k == "application" for k, v in reasons):
            counts = [r.get("claim_count") for r in (a, b)]
            if None not in counts and counts[0] != counts[1]:
                review.append({"rows": pair, "reason": "version_claim_count_differs", "counts": counts})

    def rank(x):
        if x.get("exact_fields"):
            return 0
        if x["row"] in candidates:
            return 1
        if x["hits"]:
            return 2
        return 3

    for x in patents:
        x["route"] = ["number", "direct_link", "topic", "no_hit"][rank(x)]
    for x in papers:
        x["route"] = "topic" if x["hits"] else "no_hit"
    patents.sort(key=lambda r: (rank(r), -len(r["hits"]), r["row"]))
    papers.sort(key=lambda r: (-len(r["hits"]), r["row"]))
    selected = [x for x in patents + papers if x["route"] != "no_hit"]
    status = "partial" if (skipped or review or (needle and not direct) or query.get("current_status")
                            or not selected) else "completed"
    return dict(case_id=payload.get("case_id"), status=status, query=query,
                number_hit_rows=sorted(direct), selected_rows=[x["row"] for x in selected],
                patents=patents, technical_literature=papers, edges=edges, review=review,
                skipped=skipped, scope="Approved supplied records only. No inference of family completeness, claim equivalence or live legal status.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("index", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    raw = args.index.read_bytes()
    report = search(json.loads(raw.decode("utf-8-sig")))
    report["index_sha256"] = hashlib.sha256(raw).hexdigest()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    print(report["status"], "direct", report["number_hit_rows"], "selected", report["selected_rows"])


if __name__ == "__main__":
    main()

