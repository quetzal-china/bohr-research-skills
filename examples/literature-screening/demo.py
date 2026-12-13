"""Build a fresh, pending systematic-review ledger from a public replay."""

import argparse
import json
import subprocess
import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent
REVIEWER = "Codex demonstration annotation; human review pending"


def run(script, source, output):
    subprocess.run([sys.executable, str(script), str(source), "--out", str(output)], check=True)


def write_json(path, data):
    with path.open("x", encoding="utf-8") as output:
        json.dump(data, output, ensure_ascii=False, indent=2)
        output.write("\n")


def to_ledger(replay, protocol):
    if replay["status"] != "complete":
        raise ValueError("This demonstration requires the complete known-item replay")
    expected = protocol["records"]
    if {work["identifiers"].get("doi") for work in replay["works"]} != expected.keys():
        raise ValueError("The retained works differ from the frozen demonstration")

    records, reports = [], []
    for work in replay["works"]:
        doi = work["identifiers"]["doi"]
        identity = expected[doi]
        report_id = f"report:{doi}"
        primary_id = identity["primary_record"]
        title_by_row = {row["row_id"]: row for row in work["fields"]["title"]["observations"]}
        doi_by_row = {row["row_id"]: row for row in work["fields"]["doi"]["observations"]}
        if set(doi_by_row) != set(title_by_row) or set(doi_by_row) != set(work["row_ids"]):
            raise ValueError(f"Missing title or DOI evidence in {doi}")
        primary = title_by_row[primary_id]
        if identity["expected_title_fragment"] not in primary["value"]:
            raise ValueError(f"Source title changed for {doi}; re-check the annotation")
        title_locator = primary["snapshot_path"] + "#" + primary["pointer"]
        for row_id, title in title_by_row.items():
            doi_observation = doi_by_row[row_id]
            record = {
                "id": row_id, "report_id": report_id, "search_id": title["query_id"],
                "title": title["value"], "version": "same published article in this curated fixture",
                "url": f"https://doi.org/{doi}",
                "source_locator": title["snapshot_path"] + "#" + title["pointer"],
                "doi_locator": doi_observation["snapshot_path"] + "#" + doi_observation["pointer"],
            }
            if row_id != primary_id:
                record["duplicate_of"] = primary_id
            records.append(record)
        title_decision = identity["title_decision"]
        if title_decision not in {"retain", "pending"}:
            raise ValueError("Demonstration supports metadata-only pending or retain decisions")
        report = {
            "id": report_id, "study_id": f"unresolved:{report_id}", "study_identity": "unverified",
            "primary_record": primary_id, "label": primary["value"],
            "title_screen": {
                "decision": title_decision, "rule_id": identity["rule_id"],
                "reason": identity["reason"], "reviewer": REVIEWER, "locator": title_locator,
            },
        }
        if title_decision == "retain":
            report["full_screen"] = {
                "access": "not_fetched", "decision": "pending", "rule_id": "full-required",
                "reason": "No full-text methods were screened in this demonstration.",
                "reviewer": REVIEWER, "locator": f"https://doi.org/{doi}",
            }
        reports.append(report)

    searches = [{
        "id": query["id"], "database": query["source"], "date": query["captured_at"],
        "query": query["request"], "filters": "Public known-item lookup; one retained response",
        "status": query["outcome"],
    } for query in replay["query_log"]]
    return {
        "case_id": "bibliometrics-screening-demo", "status": "partial",
        "protocol": {
            "version": protocol["version"], "question": protocol["question"],
            "scope": "Two public articles in retained known-item responses",
            "stop_rule": "Inspect all retained records and record pending human decisions",
            "quality_dimensions": ["Source methods verified"],
            "searches": searches,
            "rules": [
                {"id": "title-direct", "stage": "title", "decision": "retain",
                 "reason": "Title explicitly combines open-access measurement and source comparison."},
                {"id": "title-unclear", "stage": "title", "decision": "pending",
                 "reason": "Title indicates database comparison but leaves outcome scope unclear."},
                {"id": "full-required", "stage": "full", "decision": "pending",
                 "reason": "Eligibility requires verified full-text methods."},
            ],
        },
        "records": records, "reports": reports, "quality": [], "evidence": [],
        "summaries": [{
            "id": "eligibility", "scope": "Two curated reports", "kind": "uncertain",
            "finding": "Eligibility remains pending; there are no verified eligible studies.",
            "evidence_ids": [],
        }],
        "uncertainty": {
            "coverage": "Known-item metadata snapshot; coverage of the research question is unknown.",
            "bias": "The example articles were deliberately selected to illustrate two screening states.",
            "gaps": "Full-text eligibility and study identity require human verification.",
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--projects", type=Path, required=True, help="Public monorepo projects directory")
    parser.add_argument("--out-dir", type=Path, required=True, help="A new directory for all outputs")
    args = parser.parse_args()
    search = args.projects / "federated-search"
    review = args.projects / "systematic-review"
    try:
        args.out_dir.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        parser.error(f"--out-dir already exists: {args.out_dir}")
    replay_path = args.out_dir / "replay.json"
    run(search / "skill/scripts/replay.py", search / "examples/manifest.json", replay_path)
    ledger = to_ledger(
        json.loads(replay_path.read_text(encoding="utf-8")),
        json.loads((HERE / "screening.json").read_text(encoding="utf-8")),
    )
    packet = args.out_dir / "ledger.json"
    write_json(packet, ledger)
    review_dir = args.out_dir / "review"
    run(review / "skill/scripts/review.py", packet, review_dir)
    reviewed = json.loads((review_dir / "review.json").read_text(encoding="utf-8"))
    flow = reviewed["flow"]
    expected = {
        "retrieved_records": 4, "duplicate_records": 2, "reports_screened": 2,
        "title_pending_reports": 1, "full_pending_reports": 1, "included_studies": 0,
    }
    if reviewed["status"] != "partial" or any(flow[key]["count"] != count for key, count in expected.items()):
        raise ValueError("Unexpected review flow")
    print(f"4 records → 2 reports; 2 duplicate records, 2 pending reports, 0 verified eligible studies. {review_dir}")


if __name__ == "__main__":
    main()
