"""Check provenance and render a bounded novelty assessment."""

import argparse
import json
import sys
import unicodedata
from pathlib import Path


DIMENSIONS = ("object", "target", "method", "comparison", "evaluation")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def text(value, label):
    require(isinstance(value, str) and value.strip(), f"{label} must be nonempty text")
    return value


def keyed(records, label):
    require(isinstance(records, list), f"{label} must be an array")
    index = {}
    for record in records:
        key = text(record["id"], f"{label} ID")
        require(key not in index, f"Duplicate {label} ID: {key}")
        index[key] = record
    return index


def norm(value):
    return " ".join(unicodedata.normalize("NFC", value).split())


def source_index(packet, root):
    records = keyed(packet["sources"], "source")
    evidence = {}
    work_dois = {}
    for source_id, source in records.items():
        alias = text(source["work_id"], "work_id").strip().casefold()
        doi = source.get("doi", "").strip().lower().removeprefix("https://doi.org/").removeprefix("doi:")
        if doi:
            require(alias not in work_dois or work_dois[alias] == doi,
                    f"{source_id} groups two distinct DOIs")
            work_dois[alias] = doi
        for key in ("title", "version", "pointer", "reason"):
            text(source[key], f"{source_id} {key}")
        require(source["access"] in {"verified", "metadata_only", "unavailable"}, f"{source_id} access")
        require(source["screen"] in {"include", "exclude", "pending"}, f"{source_id} screening")
        included = source["screen"] == "include"
        require(not included or source["access"] == "verified", f"{source_id} included before verification")
        for item_id, item in keyed(source["evidence"], f"{source_id} evidence").items():
            ref = f"{source_id}/{item_id}"
            require(included, f"{ref} is from an excluded or pending source")
            text(item["locator"], f"{ref} locator")
            quote = text(item["quote"], f"{ref} quote")
            matched = False
            if item.get("excerpt_file"):
                require(root is not None, "An excerpt file requires --source-root")
                path = (root / item["excerpt_file"]).resolve()
                require(path.is_relative_to(root), f"{ref} excerpt outside source root")
                require(norm(quote) in norm(path.read_text(encoding="utf-8-sig")),
                        f"{ref} quotation missing from local source")
                matched = True
            evidence[ref] = {"source_id": source_id, "locator": item["locator"],
                             "quote": quote, "checked_against_local_text": matched}
    records = {key: {**value, "canonical_work": work_dois.get(
        value["work_id"].strip().casefold(), value["work_id"].strip().casefold())}
        for key, value in records.items()}
    return records, evidence


def check_refs(refs, evidence, label, required=False):
    require(isinstance(refs, list) and all(isinstance(ref, str) for ref in refs),
            f"{label} needs an array of evidence IDs")
    require(len(refs) == len(set(refs)), f"{label} has duplicate evidence IDs")
    require(not required or refs, f"{label} needs evidence")
    require(all(ref in evidence for ref in refs), f"{label} cites unknown or excluded evidence")
    return refs


def compare(packet, records, evidence):
    claims = keyed(packet["claims"], "claim")
    for claim_id, claim in claims.items():
        text(claim["statement"], f"{claim_id} statement")
        text(claim["falsifier"], f"{claim_id} falsifier")
        require(set(claim["scope"]) == set(DIMENSIONS), f"{claim_id} scope incomplete")
        for name, value in claim["scope"].items():
            text(value, f"{claim_id} {name}")
    same = {key: set() for key in claims}
    partial = {key: set() for key in claims}
    observed = {key: set() for key in claims}
    for row in packet["matrix"]:
        claim_id, source_id = row["claim_id"], row["source_id"]
        require(claim_id in claims and source_id in records, "Unknown claim or source in matrix")
        source = records[source_id]
        require(source["screen"] == "include", f"{source_id} cannot support a comparison")
        require(source_id not in observed[claim_id], f"Duplicate comparison {claim_id}/{source_id}")
        observed[claim_id].add(source_id)
        dims = row["dimensions"]
        require(set(dims) == set(DIMENSIONS), f"{claim_id}/{source_id} scope incomplete")
        for name, cell in dims.items():
            label = f"{claim_id}/{source_id}/{name}"
            relation = cell["relation"]
            require(relation in {"same", "different", "unknown"}, f"{label} invalid comparison")
            text(cell["reason"], f"{label} reason")
            refs = check_refs(cell["refs"], evidence, label, relation != "unknown")
            require(all(evidence[ref]["source_id"] == source_id for ref in refs),
                    f"{label} must cite evidence from that source")
        work = source["canonical_work"]
        if all(cell["relation"] == "same" for cell in dims.values()):
            same[claim_id].add(work)
        elif any(dims[name]["relation"] == "same" for name in ("target", "method")):
            partial[claim_id].add(work)
    result = []
    for key, claim in claims.items():
        require(observed[key] or packet["status"] != "completed", f"{key} missing comparison")
        overlaps = partial[key] - same[key]
        decision = "prior_in_scope" if same[key] else "partially_overlaps" if overlaps else "undetermined"
        result.append({**claim, "decision": decision, "same_work_ids": sorted(same[key]),
                       "overlapping_work_ids": sorted(overlaps)})
    return result


def assess(packet, source_root=None):
    case_id = text(packet["case_id"], "case_id")
    status = packet["status"]
    require(status in {"completed", "partial", "missing_material", "failed"}, "Invalid status")
    question = text(packet["question"], "research question")
    protocol = packet["protocol"]
    for key in ("scope", "include", "exclude", "stop"):
        text(protocol[key], f"protocol {key}")
    require(isinstance(protocol["search_log"], list), "search_log must be an array")
    for entry in protocol["search_log"]:
        for key in ("source", "query", "date", "outcome"):
            text(entry[key], f"search log {key}")
    records, evidence = source_index(packet, source_root)
    claims = compare(packet, records, evidence)
    feasibility = keyed(packet["feasibility"], "feasibility")
    for identifier, item in feasibility.items():
        state = item["state"]
        require(state in {"verified", "assumption", "blocked", "unknown"}, f"{identifier} invalid state")
        text(item["condition"], f"{identifier} condition")
        text(item["test"], f"{identifier} test")
        check_refs(item["refs"], evidence, identifier, state == "verified")
    if status == "completed":
        require(protocol["search_log"] and claims and feasibility,
                "Completed assessment needs a search log, claims and feasibility")
    uncertainty = packet["uncertainty"]
    for kind in ("conflicts", "biases", "gaps", "unknowns"):
        require(isinstance(uncertainty[kind], list), f"{kind} must be an array")
        for item in uncertainty[kind]:
            text(item["statement"], f"{kind} statement")
            refs = check_refs(item["refs"], evidence, kind, kind == "conflicts")
            if kind == "conflicts":
                works = {records[evidence[ref]["source_id"]]["canonical_work"] for ref in refs}
                require(len(works) >= 2, "A cross-source conflict needs two independent works")
    require(uncertainty["gaps"] or uncertainty["unknowns"], "Record the assessment boundary")
    changes = packet.get("change_records", [])
    require(isinstance(changes, list), "change_records must be an array")
    for change in changes:
        text(change["change"], "change record")
        text(change["reason"], "change reason")
        check_refs(change.get("refs", []), evidence, "change record")
    return {
        "case_id": case_id, "status": status,
        "main_result": {
            "question": question, "claims": claims, "feasibility": list(feasibility.values()),
            "recommendation": text(packet["recommendation"], "recommendation"),
        },
        "protocol": protocol, "evidence_matrix": packet["matrix"], "sources": list(records.values()),
        "evidence": evidence, "uncertainty": uncertainty, "change_records": changes,
    }


def markdown(result):
    main = result["main_result"]
    lines = [f'# 选题评估 · {result["case_id"]}', "", f'状态 {result["status"]}', "", main["question"],
             "", main["recommendation"], "", "## 创新陈述", ""]
    labels = {"prior_in_scope": "有同范围先例", "partially_overlaps": "存在近邻或部分重合",
              "undetermined": "当前证据不足以判断"}
    for claim in main["claims"]:
        lines.extend([f'- {claim["id"]} · {labels[claim["decision"]]} · {claim["statement"]}',
                      f'  - 证伪条件 · {claim["falsifier"]}',
                      f'  - 同范围先例 {", ".join(claim["same_work_ids"]) or "未确认"}',
                      f'  - 相邻工作 {", ".join(claim["overlapping_work_ids"]) or "未确认"}'])
    lines.extend(["", "## 来源与比较", ""])
    for source in result["sources"]:
        lines.append(f'- {source["id"]} · {source["screen"]} · {source["reason"]} [{source["title"]}]({source["pointer"]})')
    for row in result["evidence_matrix"]:
        lines.extend(["", f'### {row["claim_id"]} × {row["source_id"]}', ""])
        for name, cell in row["dimensions"].items():
            refs = ", ".join(f'{ref} ({result["evidence"][ref]["locator"]})' for ref in cell["refs"])
            lines.append(f'- {name} · {cell["relation"]} · {cell["reason"]}' + (f' [{refs}]' if refs else ""))
    lines.extend(["", "## 可行性", ""])
    for item in main["feasibility"]:
        refs = ", ".join(item["refs"])
        lines.append(f'- {item["condition"]} · {item["state"]} · {item["test"]}' + (f' [{refs}]' if refs else ""))
    lines.extend(["", "## 不确定性", ""])
    for kind, items in result["uncertainty"].items():
        for item in items:
            refs = ", ".join(item["refs"])
            lines.append(f'- {kind} · {item["statement"]}' + (f' [{refs}]' if refs else ""))
    if result["evidence"]:
        lines.extend(["", "## 原文摘录", ""])
        for ref, item in result["evidence"].items():
            lines.append(f'- {ref} · {item["locator"]} · “{item["quote"]}”')
    if result["change_records"]:
        lines.extend(["", "## 变更记录", ""])
        for change in result["change_records"]:
            refs = ", ".join(change.get("refs", []))
            lines.append(f'- {change["change"]} {change["reason"]}' + (f' [{refs}]' if refs else ""))
    lines.extend(["", "## 检索与筛选", ""])
    protocol = result["protocol"]
    for key in ("scope", "include", "exclude", "stop"):
        lines.append(f'- {key} · {protocol[key]}')
    for entry in protocol["search_log"]:
        lines.append(f'- {entry["date"]} · {entry["source"]} · {entry["query"]} · {entry["outcome"]}')
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path)
    parser.add_argument("--source-root", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        packet = json.loads(args.packet.read_text(encoding="utf-8-sig"))
        result = assess(packet, args.source_root.resolve() if args.source_root else None)
        rendered = markdown(result)
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "assessment.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (args.out / "assessment.md").write_text(rendered, encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(f"Invalid assessment: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
