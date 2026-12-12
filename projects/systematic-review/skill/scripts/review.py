"""Replay a systematic review ledger and build a source-linked synthesis."""

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path


def insist(condition, message):
    if not condition:
        raise ValueError(message)


def written(record, *fields):
    for field in fields:
        value = record[field]
        insist(isinstance(value, str) and value.strip(), f"Missing text: {field}")


def index(rows):
    result = {}
    insist(isinstance(rows, list), "Expected an array of records")
    for row in rows:
        written(row, "id")
        key = row["id"]
        insist(key not in result, f"Duplicate ID {key}")
        result[key] = row
    return result


def protocol_index(protocol):
    written(protocol, "version", "question", "scope", "stop_rule")
    rules = index(protocol["rules"])
    for rule in rules.values():
        written(rule, "reason")
        insist(rule["stage"] in {"title", "full"} and
                rule["decision"] in {"retain", "include", "exclude", "pending"},
                f'Invalid eligibility rule {rule["id"]}')
    queries = index(protocol["searches"])
    for query in queries.values():
        written(query, "database", "date", "query", "filters", "status")
    quality = protocol["quality_dimensions"]
    insist(isinstance(quality, list) and quality and all(isinstance(k, str) and k.strip() for k in quality),
            "Quality dimensions must be a nonempty array of labels")
    insist(len(quality) == len(set(quality)), "Duplicate quality dimension")
    return rules, queries


def screening(packet, rules, queries):
    records = index(packet["records"])
    reports = index(packet["reports"])
    by_report = defaultdict(list)
    flow = defaultdict(list)
    for record_id, row in records.items():
        written(row, "report_id", "search_id", "title", "version", "url")
        insist(row["report_id"] in reports and row["search_id"] in queries, f"{record_id} lost provenance")
        by_report[row["report_id"]].append(record_id)
        flow["retrieved_records"].append(record_id)
        if duplicate := row.get("duplicate_of"):
            insist(duplicate in records and duplicate != record_id, f"{record_id} duplicate target missing")
            original = records[duplicate]
            insist((original["report_id"], original["version"]) == (row["report_id"], row["version"])
                    and not original.get("duplicate_of"), f"{record_id} duplicate target must be same version")
            flow["duplicate_records"].append(record_id)
    for report_id, report in reports.items():
        written(report, "study_id", "primary_record", "label")
        primary = report["primary_record"]
        insist(primary in by_report[report_id] and not records[primary].get("duplicate_of"),
                f"{report_id} primary record must be one of its distinct versions")
        flow["reports_screened"].append(report_id)
        for record_id in by_report[report_id]:
            if record_id != primary and not records[record_id].get("duplicate_of"):
                flow["alternate_version_records"].append(record_id)
        title = report["title_screen"]
        require_decision(title, "title", rules, {"retain", "exclude", "pending"})
        full = report.get("full_screen")
        if title["decision"] != "retain":
            insist(full is None, f"{report_id} full screening after title exclusion/pending")
            flow["title_excluded_reports" if title["decision"] == "exclude" else "title_pending_reports"].append(report_id)
            continue
        flow["full_reports_sought"].append(report_id)
        insist(full is not None, f"{report_id} needs explicit full-text status")
        require_decision(full, "full", rules, {"include", "exclude", "pending"})
        access = full["access"]
        insist(access in {"read", "partial", "unavailable", "not_fetched"}, f"{report_id} access invalid")
        insist(access == "read" or full["decision"] == "pending",
                f"{report_id} only verified full text can resolve eligibility")
        if access == "read":
            flow["full_reports_read"].append(report_id)
        flow[{"include": "included_reports", "exclude": "full_excluded_reports",
              "pending": "full_pending_reports"}[full["decision"]]].append(report_id)
    return records, reports, flow


def require_decision(item, stage, rules, allowed):
    written(item, "decision", "rule_id", "reason", "reviewer", "locator")
    rule = rules.get(item["rule_id"])
    insist(rule and rule["stage"] == stage and rule["decision"] == item["decision"]
           and item["decision"] in allowed, f"Decision disagrees with frozen protocol: {item}")


def extract(packet, records, reports, flow):
    evidence = index(packet["evidence"])
    quality = {report_id: [] for report_id in flow["included_reports"]}
    for row in packet["quality"]:
        written(row, "report_id", "dimension", "judgment", "record_id", "location", "rationale")
        report_id = row["report_id"]
        insist(report_id in quality and row["record_id"] in records and
                records[row["record_id"]]["report_id"] == report_id, "Quality judgment provenance invalid")
        insist(row["judgment"] in {"met", "concern", "unclear"}, "Invalid quality judgment")
        quality[report_id].append(row)
    dimensions = packet["protocol"]["quality_dimensions"]
    for report_id, items in quality.items():
        insist(sorted(item["dimension"] for item in items) == sorted(dimensions),
                f"{report_id} missing or repeated quality assessment")
    groups = defaultdict(list)
    observed_reports = set()
    for key, row in evidence.items():
        written(row, "report_id", "record_id", "origin_study", "outcome", "metric", "design",
                "unit", "conditions", "location", "origin_type")
        report = reports.get(row["report_id"])
        record = records.get(row["record_id"])
        insist(report and row["report_id"] in quality and record and
                record["report_id"] == row["report_id"] and not record.get("duplicate_of"),
                f"{key} evidence is not from an included report version")
        origin_type = row["origin_type"]
        insist(origin_type in {"original", "reused"}, f"{key} invalid origin type")
        if origin_type == "original":
            insist(row["origin_study"] == report["study_id"], f"{key} origin disagrees with report")
        else:
            written(row, "original_locator")
        if row.get("kind", "numeric") == "numeric":
            written(row, "intervention", "comparator")
            for field in ("intervention_value", "comparator_value"):
                value = row[field]
                insist(type(value) in (int, float) and math.isfinite(value), f"{key} invalid {field}")
        else:
            insist(row["kind"] == "narrative", f"{key} invalid evidence kind")
            written(row, "observation")
        groups[(row["outcome"], row["metric"], row["design"], row["unit"])].append(key)
        observed_reports.add(row["report_id"])
    insist(observed_reports == set(quality), "Each included report must contribute an eligible extraction")
    synthesis = []
    for (outcome, metric, design, unit), ids in sorted(groups.items()):
        origins = {evidence[key]["origin_study"] for key in ids}
        original = {evidence[key]["origin_study"] for key in ids if evidence[key]["origin_type"] == "original"}
        synthesis.append({"outcome": outcome, "metric": metric, "design": design, "unit": unit,
                          "evidence_ids": ids, "origin_studies": sorted(origins),
                          "original_studies": sorted(original), "aggregation": "descriptive_only"})
    return evidence, quality, synthesis


def check_summaries(packet, evidence):
    summaries = index(packet["summaries"])
    for key, row in summaries.items():
        written(row, "scope", "finding", "kind")
        insist(row["kind"] in {"supported", "inference", "uncertain", "conflict"}, f"{key} invalid summary kind")
        refs = row["evidence_ids"]
        insist(isinstance(refs, list) and len(refs) == len(set(refs)) and all(ref in evidence for ref in refs),
                f"{key} unknown or repeated evidence")
        insist(refs or row["kind"] == "uncertain", f"{key} missing evidence")
        if row["kind"] == "conflict":
            insist(len({(evidence[ref]["outcome"], evidence[ref]["metric"], evidence[ref]["design"],
                         evidence[ref]["unit"]) for ref in refs}) == 1
                   and len({evidence[ref]["origin_study"] for ref in refs}) >= 2,
                   f"{key} conflict requires comparable groups and independent studies")
    return list(summaries.values())


def assemble(packet):
    written(packet, "case_id", "status")
    insist(packet["status"] in {"completed", "partial", "missing_material", "failed"}, "Invalid run status")
    rules, queries = protocol_index(packet["protocol"])
    records, reports, flow = screening(packet, rules, queries)
    evidence, quality, synthesis = extract(packet, records, reports, flow)
    summaries = check_summaries(packet, evidence)
    if flow["full_pending_reports"] or flow["title_pending_reports"]:
        insist(packet["status"] != "completed", "Pending screening needs an honest partial status")
    uncertainty = packet["uncertainty"]
    written(uncertainty, "coverage", "bias", "gaps")
    flow["included_studies"] = sorted({reports[k]["study_id"] for k in flow["included_reports"]})
    paths = ("retrieved_records", "duplicate_records", "alternate_version_records", "reports_screened",
             "title_excluded_reports", "title_pending_reports", "full_reports_sought", "full_reports_read",
             "full_excluded_reports", "full_pending_reports", "included_reports", "included_studies")
    return {"case_id": packet["case_id"], "status": packet["status"], "protocol": packet["protocol"],
            "flow": {key: {"count": len(flow[key]), "ids": flow[key]} for key in paths},
            "records": records, "reports": reports, "quality": quality,
            "evidence_matrix": evidence, "synthesis_groups": synthesis, "main_result": summaries,
            "uncertainty": uncertainty, "change_records": packet.get("change_records", [])}


def render(result):
    lines = [f'# 系统性文献综述 · {result["case_id"]}', "", result["protocol"]["question"],
             "", f'处理状态 {result["status"]}', "", "## 证据结论", ""]
    for row in result["main_result"]:
        refs = ", ".join(row["evidence_ids"])
        lines.append(f'- {row["scope"]} · {row["finding"]}' + (f' [{refs}]' if refs else ""))
    lines.extend(["", "## 检索范围", "", result["protocol"]["scope"], "", result["protocol"]["stop_rule"], ""])
    for row in result["protocol"]["searches"]:
        lines.append(f'- {row["id"]} · {row["database"]} · {row["date"]} · {row["query"]} · {row["filters"]}')
    lines.extend(["", "## 筛选流转", ""])
    for key, row in result["flow"].items():
        ids = ", ".join(row["ids"])
        lines.append(f'- {key} · {row["count"]}' + (f' · {ids}' if ids else ""))
    lines.extend(["", "## 逐报告判定", ""])
    for item in result["reports"].values():
        record = result["records"][item["primary_record"]]
        lines.append(f'- {item["id"]} · {item["label"]} · 题录 {item["title_screen"]["reason"]}')
        if full := item.get("full_screen"):
            lines.append(f'  - 全文 {full["reason"]} · {full["locator"]}。 [原文]({record["url"]})')
    lines.extend(["", "## 按结局与研究设计保留的证据", ""])
    for group in result["synthesis_groups"]:
        lines.extend([f'### {group["outcome"]} · {group["metric"]} · {group["design"]}', ""])
        for ref in group["evidence_ids"]:
            row = result["evidence_matrix"][ref]
            record = result["records"][row["record_id"]]
            observation = row.get("observation")
            if row.get("kind", "numeric") == "numeric":
                observation = (f'{row["intervention"]} {row["intervention_value"]}，'
                               f'{row["comparator"]} {row["comparator_value"]} {row["unit"]}')
            lines.append(f'- {ref} · {observation}。{row["conditions"]} · {row["location"]}。 [原文]({record["url"]})')
        lines.append("")
    lines.extend(["## 证据质量与适用范围", ""])
    for report, rows in result["quality"].items():
        for row in rows:
            lines.append(f'- {report} · {row["dimension"]} · {row["judgment"]} · {row["rationale"]} · {row["location"]}')
    for key, note in result["uncertainty"].items():
        lines.append(f'- {key} · {note}')
    if result["change_records"]:
        lines.extend(["", "## 变更记录", ""])
        for change in result["change_records"]:
            context = " · ".join(str(change[k]) for k in ("version", "report_id", "previous", "current", "locator") if k in change)
            lines.append(f'- {context} · {change["reason"]}')
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        packet = json.loads(args.packet.read_text(encoding="utf-8-sig"))
        result = assemble(packet)
        report = render(result)
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "review.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (args.out / "review.md").write_text(report, encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        parser.exit(1, f"Invalid review: {error}\n")


if __name__ == "__main__":
    main()
