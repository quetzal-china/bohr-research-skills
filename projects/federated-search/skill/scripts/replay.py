"""Reconcile retained scholarly search responses with field-level evidence."""

import argparse
import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import unquote


FIELDS = ("doi", "pmid", "pmcid", "title", "authors", "journal", "year", "url", "type")
PRIORITY = {
    "doi": ("crossref", "publisher", "europepmc"),
    "pmid": ("europepmc", "publisher"),
    "pmcid": ("europepmc", "publisher"),
}
DEFAULT_PRIORITY = ("publisher", "crossref", "europepmc", "normalized")
CITATION_FIELDS = {
    "doi": "citation_doi", "pmid": "citation_pmid", "title": "citation_title",
    "authors": "citation_author", "journal": "citation_journal_title",
    "year": "citation_publication_date", "url": "citation_public_url",
}
DOI = re.compile(r"10\.\d{4,9}/[^\s]+", re.I)
ARXIV_REVISION = re.compile(
    r"https?://(?:www\.)?arxiv\.org/(?:abs|pdf|html)/"
    r"((?:\d{4}\.\d{4,5}|[a-z.-]+/\d{7})v[1-9]\d*)(?:\.pdf)?/?(?:[?#].*)?", re.I
)


def normalize_doi(value):
    if not isinstance(value, str):
        return None
    value = unquote(value.strip())
    value = re.sub(r"^(?:doi:\s*|https?://(?:dx\.)?doi\.org/)", "", value, flags=re.I)
    return value.lower() if DOI.fullmatch(value) else None


def get_path(obj, path):
    for part in path.split("/"):
        if isinstance(obj, dict):
            obj = obj.get(part)
        elif isinstance(obj, list) and part.isdigit() and int(part) < len(obj):
            obj = obj[int(part)]
        else:
            return None
    return obj


def source_items(data, source):
    if source == "crossref":
        message = data["message"]
        if "items" in message:
            return message["items"], "/message/items", True
        if "DOI" in message:
            return [message], "/message", False
        raise ValueError("Crossref response has neither items nor a DOI record")
    if source == "europepmc":
        return data["resultList"]["result"], "/resultList/result", True
    if source == "publisher":
        if not any(key in data for key in CITATION_FIELDS.values()):
            raise ValueError("Publisher metadata has no citation fields")
        return [data], "", False
    if source == "normalized":
        return data["records"], "/records", True
    raise ValueError(f"Unsupported source adapter {source!r}")


def map_record(item, source):
    if source == "crossref":
        mapping = {
            "doi": "DOI", "title": "title/0", "authors": "author",
            "journal": "container-title/0", "year": "published/date-parts/0/0",
            "url": "URL", "type": "type",
        }
        if get_path(item, mapping["year"]) is None:
            mapping["year"] = "issued/date-parts/0/0"
    elif source == "europepmc":
        mapping = {
            "doi": "doi", "pmid": "pmid", "pmcid": "pmcid", "title": "title",
            "authors": "authorString", "journal": "journalTitle", "year": "pubYear",
            "type": "pubTypeList/pubType",
        }
        if not item.get("journalTitle"):
            mapping["journal"] = "journalInfo/journal/title"
        if get_path(item, mapping["type"]) is None:
            mapping["type"] = "pubType"
    elif source == "publisher":
        mapping = {
            field: (key if field == "authors" else f"{key}/0")
            for field, key in CITATION_FIELDS.items()
        }
        if not get_path(item, mapping["year"]):
            mapping["year"] = "citation_date/0"
    else:
        mapping = {field: field for field in FIELDS}

    fields = {}
    for field, path in mapping.items():
        raw_value = get_path(item, path)
        value = raw_value
        if field == "doi":
            value = normalize_doi(raw_value)
        elif field == "pmid":
            value = str(raw_value) if str(raw_value).isdigit() else None
        elif field == "pmcid":
            value = str(raw_value).upper() if re.fullmatch(r"PMC\d+", str(raw_value), re.I) else None
        elif field == "year":
            match = re.match(r"^(\d{4})(?:\D|$)", str(raw_value))
            if not match and source == "publisher":
                match = re.fullmatch(r"[A-Za-z]+ \d{1,2}, (\d{4})", str(raw_value))
            value = int(match.group(1)) if match else None
        elif field == "authors" and isinstance(raw_value, list):
            value = []
            for author in raw_value:
                if isinstance(author, dict):
                    parts = [author.get("given"), author.get("family")]
                    author = " ".join(part for part in parts if isinstance(part, str)) or author.get("name")
                value.append(author)
            value = [name for name in value if isinstance(name, str) and name.strip()]
        if isinstance(value, str):
            value = value.strip()
        if value:
            fields[field] = {"value": value, "raw": raw_value, "path": "/" + path}
    return fields


def read_query(query, base):
    report = dict(query)
    report["rows"] = 0
    if query.get("status", "retained") != "retained":
        report["outcome"] = "unavailable"
        return report, []
    try:
        relative_path = Path(query["path"])
        path = (base / relative_path).resolve()
        path.relative_to(base)
        if relative_path.is_absolute():
            raise ValueError("Snapshot path must be relative to the manifest")
        raw = path.read_bytes()
        report["sha256"] = hashlib.sha256(raw).hexdigest()
        data = json.loads(raw.decode("utf-8-sig"))
        items, prefix, indexed = source_items(data, query.get("adapter", query["source"]))
        if not isinstance(items, list):
            raise ValueError("Response items must be a list")
    except (OSError, KeyError, ValueError, TypeError) as error:
        report.update(outcome="invalid_snapshot", detail=str(error))
        return report, []
    rows = []
    invalid = []
    for index, item in enumerate(items):
        pointer = f"{prefix}/{index}" if indexed else prefix
        if not isinstance(item, dict):
            invalid.append(pointer)
            continue
        try:
            fields = map_record(item, query.get("adapter", query["source"]))
        except (AttributeError, TypeError):
            invalid.append(pointer)
            continue
        row_id = f"{query['id']}:{index + 1}"
        locators = item.get("original_field_locators")
        if isinstance(locators, dict):
            for name, field in fields.items():
                if name in locators:
                    field["original_field_locator"] = locators[name]
        revision = ARXIV_REVISION.fullmatch(str(fields.get("url", {}).get("value", "")))
        rows.append({
            "row_id": row_id, "query_id": query["id"], "source": query["source"],
            "path": query["path"], "pointer": pointer,
            "fields": fields, "original_locator": item.get("original_locator"),
            "revision": revision[1].lower() if revision else None,
        })
    if invalid:
        report["invalid_record_pointers"] = invalid
    partial = bool(invalid) or query.get("complete") is False
    report.update(outcome="partial_snapshot" if partial else ("read" if rows else "empty"), rows=len(rows))
    return report, rows


def identity(row):
    return {
        field: row["fields"][field]["value"]
        for field in ("doi", "pmid", "pmcid") if field in row["fields"]
    }


def normalized_title(row):
    title = row["fields"].get("title", {}).get("value", "")
    return "".join(c for c in unicodedata.normalize("NFKC", str(title)).casefold() if c.isalnum())


def groups_for(rows):
    groups = [[row] for row in rows]
    events = []
    # DOI groups are established before weaker identifiers can link them.
    for field in ("doi", "pmid", "pmcid"):
        partitions = defaultdict(lambda: defaultdict(list))
        for group in groups:
            for item_value in sorted({identity(row)[field] for row in group if field in identity(row)}):
                revision = group[0]["revision"]
                partitions[item_value][revision].append(group)
        repeated = []
        for value, parts in partitions.items():
            repeated.extend((value, rev) for rev, matches in parts.items() if len(matches) > 1)
            if len(parts) > 1:
                split = [{"arxiv_revision": key, "rows": [r["row_id"] for g in matches for r in g]}
                         for key, matches in parts.items()]
                events.append({
                    "action": "review_revision", "matching_field": field, "matching_value": value,
                    "rows": [row for part in split for row in part["rows"]], "partitions": split,
                })
        for value, revision in repeated:
            current = [
                group for group in groups
                if group[0]["revision"] == revision and any(identity(row).get(field) == value for row in group)
            ]
            if len(current) < 2:
                continue
            joined = [row for group in current for row in group]
            contradicts = sorted({
                key for key in ("doi", "pmid", "pmcid")
                if len({identity(row)[key] for row in joined if key in identity(row)}) > 1
            })
            action = "review_identifier_conflict" if contradicts and field != "doi" else "merge"
            events.append({
                "action": action, "matching_field": field, "matching_value": value,
                "rows": [row["row_id"] for row in joined], "conflicting_identifiers": contradicts,
            })
            if action == "merge":
                groups = [group for group in groups if group not in current] + [joined]
    title_groups = defaultdict(list)
    for group in groups:
        for title in {normalized_title(row) for row in group} - {""}:
            title_groups[title].append(group)
    revision_reviews = {frozenset(e["rows"]) for e in events if e["action"] == "review_revision"}
    for title, matches in sorted(title_groups.items()):
        if len(matches) > 1:
            # Don't request a second review for the exact same set of rows.
            row_ids = [row["row_id"] for group in matches for row in group]
            if frozenset(row_ids) in revision_reviews:
                continue
            events.append({
                "action": "review_title_only", "matching_field": "title", "matching_value": title,
                "rows": row_ids,
            })
    return groups, events


def merge(group):
    fields = {}
    conflicts = {}
    for field in FIELDS:
        options = [
            {
                **row["fields"][field], "source": row["source"], "row_id": row["row_id"],
                "pointer": row["pointer"] + row["fields"][field]["path"],
                "snapshot_path": row["path"], "query_id": row["query_id"],
                "original_locator": row["original_locator"],
            }
            for row in group if field in row["fields"]
        ]
        if not options:
            continue
        order = PRIORITY.get(field, DEFAULT_PRIORITY)
        options.sort(key=lambda option: (
            order.index(option["source"]) if option["source"] in order else len(order),
            option["row_id"],
        ))
        fields[field] = {"value": options[0]["value"], "selected": options[0], "observations": options}
        if len({json.dumps(option["value"], ensure_ascii=False, sort_keys=True) for option in options}) > 1:
            conflicts[field] = options
    ids = {name: fields[name]["value"] for name in ("doi", "pmid", "pmcid") if name in fields}
    fallback = min(row["row_id"] for row in group)
    work_id = next((f"{key}:{value}" for key, value in ids.items()), f"unresolved:{fallback}")
    if group[0]["revision"]:
        work_id += "#arxiv:" + group[0]["revision"]
    return {
        "work_id": work_id, "identifiers": ids, "fields": fields,
        "field_differences": conflicts, "missing_fields": sorted(set(FIELDS) - fields.keys()),
        "sources": sorted({row["source"] for row in group}),
        "row_ids": sorted(row["row_id"] for row in group),
    }


def replay(manifest_path):
    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    queries = manifest["queries"]
    if not isinstance(queries, list):
        raise ValueError("queries must be a list")
    ids = [query["id"] for query in queries]
    if len(set(ids)) != len(ids) or any(not isinstance(ident, str) or not ident.strip() for ident in ids):
        raise ValueError("Query IDs must be nonempty and unique")
    rows, reports = [], []
    for query in queries:
        report, observed = read_query(query, manifest_path.resolve().parent)
        reports.append(report)
        rows.extend(observed)
    groups, events = groups_for(rows)
    works = sorted((merge(group) for group in groups), key=lambda work: (work["work_id"], work["row_ids"]))
    duplicate_ids = Counter(work["work_id"] for work in works)
    for work in works:
        if duplicate_ids[work["work_id"]] > 1:
            work["work_id"] += "#" + work["row_ids"][0]
    source_rows = Counter(row["source"] for row in rows)
    source_works = Counter(source for work in works for source in work["sources"])
    by_source = {}
    for source in sorted({query["source"] for query in queries}):
        present = [work for work in works if source in work["sources"]]
        by_source[source] = {
            "rows": source_rows[source], "unique_works": source_works[source],
            "exclusive_works": [work["work_id"] for work in present if len(work["sources"]) == 1],
            "works_with_field": {
                field: sum(
                    any(observation["source"] == source for observation in work["fields"].get(field, {}).get("observations", []))
                    for work in present
                ) for field in FIELDS
            },
            "query_outcomes": Counter(report["outcome"] for report in reports if report["source"] == source),
        }
    gaps = [report["id"] for report in reports if report["outcome"] not in ("read", "empty")]
    review_count = sum(
        event["action"].startswith("review") or bool(event.get("conflicting_identifiers"))
        for event in events
    )
    return {
        "schema": "federated-replay/v1",
        "case_id": manifest["case_id"], "question": manifest.get("question"),
        "status": "partial" if gaps or review_count else ("complete" if works else "empty"),
        "scope": "retained_responses_only",
        "query_log": reports, "works": works, "deduplication": events,
        "coverage": {
            "input_rows": len(rows), "unique_works": len(works), "merged_rows": len(rows) - len(works),
            "per_source": by_source,
        },
        "uncertainty": {
            "incomplete_query_ids": gaps,
            "identity_review_count": review_count,
            "source_universe": "The query responses represent only the supplied pages and sources.",
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = replay(args.manifest)
    except (KeyError, OSError, TypeError, ValueError) as error:
        parser.exit(2, f"Invalid manifest: {error}\n")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
