"""Direct-output contract, PRISMA-2020 conservation, and evidence auditor for systematic-review."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

TYPE_MAP = {
    "string": str, "str": str,
    "integer": int, "int": int,
    "number": (int, float), "float": (int, float),
    "boolean": bool, "bool": bool,
    "array": list, "list": list,
    "object": dict, "dict": dict,
}
DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s,;)}\]\"'<>]+)", re.I)
PLACEHOLDER_RE = re.compile(r"(?:^|\b)(?:TODO|TBD|FIXME|PLACEHOLDER|XXX)(?:\b|$)|<\s*(?:fill|insert|todo)\b", re.I)


def _strict_loads(text: str):
    def _reject(val: str):
        raise ValueError(f"Non-standard JSON constant not allowed: {val}")
    return json.loads(text, parse_constant=_reject)


def _extract_contract_specs(case_data: dict) -> list[dict]:
    contract = case_data.get("output_contract")
    specs: list[dict] = []
    if not contract:
        return specs
    if isinstance(contract, list):
        for item in contract:
            if isinstance(item, str):
                specs.append({"name": item, "required": True})
            elif isinstance(item, dict) and item.get("name"):
                specs.append({"name": item["name"], "type": item.get("type"),
                              "enum": item.get("enum") or item.get("allowed"),
                              "required": item.get("required", True)})
        return specs
    if isinstance(contract, dict):
        if isinstance(contract.get("properties"), dict):
            req = set(contract.get("required") or [])
            for k, v in contract["properties"].items():
                if isinstance(v, dict):
                    specs.append({"name": k, "type": v.get("type"), "enum": v.get("enum"), "required": k in req or not req})
            return specs
        req_fields = contract.get("required_fields") or contract.get("required")
        if isinstance(req_fields, list):
            for item in req_fields:
                if isinstance(item, str):
                    specs.append({"name": item, "required": True})
                elif isinstance(item, dict) and item.get("name"):
                    specs.append({"name": item["name"], "type": item.get("type"), "enum": item.get("enum"), "required": True})
        fields = contract.get("fields")
        if isinstance(fields, dict):
            existing = {s["name"] for s in specs}
            for k, v in fields.items():
                if k in existing:
                    continue
                if isinstance(v, str):
                    specs.append({"name": k, "type": v, "required": True})
                elif isinstance(v, dict):
                    specs.append({"name": k, "type": v.get("type"), "enum": v.get("enum") or v.get("allowed"),
                                  "required": v.get("required", True)})
        if not specs:
            meta_keys = {"format", "path", "filename", "encoding", "description", "notes", "version", "strict"}
            for k, v in contract.items():
                if k in meta_keys:
                    continue
                if isinstance(v, str) and v.lower() in TYPE_MAP:
                    specs.append({"name": k, "type": v.lower(), "required": True})
                elif isinstance(v, dict) and any(x in v for x in ("type", "enum", "required", "description")):
                    specs.append({"name": k, "type": v.get("type"), "enum": v.get("enum"), "required": v.get("required", True)})
    return specs


def _type_matches(value, expected_type: str | None) -> bool:
    if not expected_type:
        return True
    t = expected_type.lower()
    if t in {"int", "integer"}:
        return type(value) is int
    if t in {"number", "float"}:
        return type(value) in (int, float)
    if t in {"bool", "boolean"}:
        return type(value) is bool
    py_t = TYPE_MAP.get(t)
    return isinstance(value, py_t) if py_t else True


def _get_count(node) -> int | None:
    if type(node) is int:
        return node
    if isinstance(node, dict) and type(node.get("count")) is int:
        return node["count"]
    if isinstance(node, list):
        return len(node)
    return None


def _get_ids(node) -> set[str]:
    if isinstance(node, dict) and isinstance(node.get("ids"), list):
        return {str(x) for x in node["ids"]}
    if isinstance(node, list):
        return {str(x["id"] if isinstance(x, dict) and "id" in x else x) for x in node}
    return set()


def _find_prisma_block(result: dict) -> dict | None:
    for cand in (
        result.get("prisma"), result.get("prisma_flow"), result.get("flow"),
        (result.get("prisma_audit") or {}).get("counts") if isinstance(result.get("prisma_audit"), dict) else None,
        (result.get("result") or {}).get("prisma") if isinstance(result.get("result"), dict) else None,
        (result.get("result") or {}).get("flow") if isinstance(result.get("result"), dict) else None,
    ):
        if isinstance(cand, dict) and cand:
            return cand
    return None


def _harvest_dois(materials_dir: Path) -> tuple[set[str], bool]:
    dois: set[str] = set()
    has_unparsed_bin = False
    for p in sorted(materials_dir.rglob("*")):
        if not p.is_file() or p.is_symlink():
            continue
        raw = p.read_bytes()
        if b"\x00" in raw[:4096]:
            has_unparsed_bin = True
            continue
        for m in DOI_RE.finditer(raw.decode("utf-8-sig", errors="replace")):
            dois.add(m.group(1).rstrip(".,;)\"'").lower())
    return dois, has_unparsed_bin


def _extract_output_dois(obj, out: set[str]):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k.lower() == "doi" and isinstance(v, str):
                s = re.sub(r"^(?:doi:\s*|https?://(?:dx\.)?doi\.org/)", "", v.strip(), flags=re.I)
                if DOI_RE.fullmatch(s):
                    out.add(s.lower())
            else:
                _extract_output_dois(v, out)
    elif isinstance(obj, list):
        for it in obj:
            _extract_output_dois(it, out)


def audit_output(case_path: Path | None, output_path: Path, materials_dir: Path | None = None) -> dict:
    errors: list[dict] = []
    warnings: list[dict] = []

    def add_err(code: str, field: str, message: str, fix: str):
        errors.append({"code": code, "field": field, "message": message, "fix": fix})

    def add_warn(code: str, field: str, message: str):
        warnings.append({"code": code, "field": field, "message": message})

    if not output_path.is_file():
        add_err("missing_output", str(output_path), "Output JSON file does not exist.", "Write /app/output/result.json.")
        return {"status": "FAIL", "error_count": len(errors), "warning_count": 0, "fix_items": errors, "warnings": []}

    try:
        result = _strict_loads(output_path.read_text(encoding="utf-8"))
        json.dumps(result, allow_nan=False)
    except Exception as exc:
        add_err("invalid_json", str(output_path), f"Strict JSON parse/serialize failed: {exc}",
                "Rewrite valid UTF-8 JSON without NaN/Infinity.")
        return {"status": "FAIL", "error_count": len(errors), "warning_count": 0, "fix_items": errors, "warnings": []}

    if not isinstance(result, dict):
        add_err("root_not_object", "$", "Top-level JSON must be an object.", "Wrap output in a JSON object.")
        return {"status": "FAIL", "error_count": len(errors), "warning_count": 0, "fix_items": errors, "warnings": []}

    # 1. Contract check
    if case_path is not None and case_path.is_file():
        try:
            case_data = json.loads(case_path.read_text(encoding="utf-8-sig"))
        except Exception as exc:
            add_err("invalid_case_json", str(case_path), f"Cannot parse case.json: {exc}", "Check case.json.")
            case_data = {}
        expected_cid = case_data.get("case_id")
        if expected_cid is not None and result.get("case_id") != expected_cid:
            add_err("case_id_mismatch", "case_id",
                    f"Expected case_id={expected_cid!r}, got {result.get('case_id')!r}.",
                    f"Set result['case_id'] = {expected_cid!r}.")
        for spec in _extract_contract_specs(case_data):
            name = spec["name"]
            if spec.get("required", True) and name not in result:
                add_err("missing_contract_field", name, f"Missing required output_contract field '{name}'.",
                        f"Populate top-level key '{name}' per /input/case.json.")
                continue
            if name in result:
                val = result[name]
                if val is None and spec.get("required", True):
                    add_err("null_contract_field", name, f"Required field '{name}' is null.",
                            f"Supply non-null value for '{name}'.")
                elif val is not None and not _type_matches(val, spec.get("type")):
                    add_err("wrong_field_type", name,
                            f"Field '{name}' expected {spec.get('type')}, got {type(val).__name__}.",
                            f"Convert '{name}' to {spec.get('type')}.")
                if spec.get("enum") and val not in spec["enum"]:
                    add_err("invalid_enum_value", name,
                            f"Field '{name}'={val!r} not in {spec['enum']}.",
                            f"Choose one of {spec['enum']}.")

    # 2. PRISMA-2020 flow conservation & record/report/study separation (Lesson #13 warn-first: soft-WARN exit 0)
    flow = _find_prisma_block(result)
    if flow:
        identified = _get_count(flow.get("identified") or flow.get("retrieved_records"))
        dups = _get_count(flow.get("duplicates_removed") or flow.get("duplicate_records"))
        alt_v = _get_count(flow.get("alternate_version_records") or flow.get("alternate_versions")) or 0
        screened = _get_count(flow.get("screened") or flow.get("screened_reports"))
        excl_tiab = _get_count(flow.get("excluded_tiab") or flow.get("title_excluded_reports"))
        pend_tiab = _get_count(flow.get("pending_tiab") or flow.get("title_pending_reports")) or 0
        sought = _get_count(flow.get("sought_for_retrieval") or flow.get("sought"))
        not_ret = _get_count(flow.get("not_retrieved") or flow.get("full_not_retrieved_reports")) or 0
        assessed = _get_count(flow.get("assessed") or flow.get("full_reports_read"))
        excl_full = _get_count(flow.get("excluded_fulltext") or flow.get("full_excluded_reports"))
        pend_full = _get_count(flow.get("pending_fulltext") or flow.get("full_pending_reports")) or 0
        inc_rep = _get_count(flow.get("included_reports"))
        inc_stu = _get_count(flow.get("included_studies"))

        if identified is not None and dups is not None and screened is not None:
            if identified - dups - alt_v != screened:
                add_warn("prisma_identification_mismatch", "prisma.screened",
                         f"identified({identified}) - duplicates({dups}) - alt_versions({alt_v}) != screened({screened}); reconcile PRISMA identification counts.")
        if screened is not None and excl_tiab is not None and sought is not None:
            if screened - excl_tiab - pend_tiab != sought:
                add_warn("prisma_tiab_mismatch", "prisma.sought",
                         f"screened({screened}) - excl_tiab({excl_tiab}) - pend_tiab({pend_tiab}) != sought({sought}); keep pending separate from excluded.")
        if assessed is not None and excl_full is not None and inc_rep is not None:
            if assessed - excl_full - pend_full != inc_rep and assessed - excl_full != inc_rep:
                add_warn("prisma_fulltext_mismatch", "prisma.included_reports",
                         f"assessed({assessed}) - excl_full({excl_full}) - pend_full({pend_full}) != included_reports({inc_rep}); reconcile full-text counts.")
        if inc_rep is not None and inc_stu is not None and inc_stu > inc_rep:
            add_warn("studies_exceed_reports", "prisma.included_studies",
                     f"included_studies ({inc_stu}) > included_reports ({inc_rep}); separate records, reports, and studies.")
        if sought is not None and assessed is not None and assessed + not_ret > sought:
            add_warn("assessed_exceeds_sought", "prisma.assessed",
                     f"assessed({assessed}) + not_retrieved({not_ret}) > sought({sought}); verify retrieval tally.")

        # Pending vs excluded disjointness
        excl_ids = _get_ids(flow.get("title_excluded_reports")) | _get_ids(flow.get("full_excluded_reports"))
        pend_ids = _get_ids(flow.get("title_pending_reports")) | _get_ids(flow.get("full_pending_reports"))
        overlap = sorted(excl_ids & pend_ids)
        if overlap:
            add_warn("pending_excluded_overlap", "prisma.pending",
                     f"Report(s) appear in both pending and excluded: {overlap}; keep pending disjoint from excluded.")
        if (pend_tiab > 0 or pend_full > 0 or pend_ids) and result.get("status") in {"completed", "complete", "success"}:
            add_warn("pending_masked_as_completed", "status",
                     f"Pending reports exist (tiab={pend_tiab}, full={pend_full}) yet status is {result.get('status')!r}; verify whether status='partial' is expected.")

    # 3. Placeholder scan (hard-FAIL) + comparability-gated pooling, full-text access & RoB-GRADE checks (soft-WARN)
    def _scan_records(obj, path: str = "$"):
        if isinstance(obj, dict):
            # Unavailable/partial full-text cannot be resolved as include/exclude
            acc = obj.get("access") or obj.get("full_text_access")
            dec = obj.get("decision")
            if acc in {"unavailable", "not_fetched", "partial", "scanned_no_text_layer"} and dec in {"include", "exclude"}:
                add_warn("unverified_fulltext_decision", str(obj.get("id") or obj.get("report_id") or path),
                         f"Full-text access={acc!r} with final decision={dec!r}; prefer decision='pending' when full text is unread.")
            # Pooled meta-analysis requires k >= 2 independent studies
            if obj.get("pooling_eligible") is True:
                pe = obj.get("pooled_estimate")
                if isinstance(pe, dict) and isinstance(pe.get("k_studies"), int) and pe["k_studies"] < 2:
                    add_warn("invalid_pooling_k", f"{path}.pooled_estimate",
                             f"Pooled estimate claimed with k_studies={pe['k_studies']} < 2; prefer narrative synthesis when k < 2.")
            for k, v in obj.items():
                _scan_records(v, f"{path}.{k}")
        elif isinstance(obj, list):
            for idx, it in enumerate(obj):
                _scan_records(it, f"{path}[{idx}]")
        elif isinstance(obj, str):
            if PLACEHOLDER_RE.search(obj):
                add_err("literal_placeholder", path, f"Unresolved placeholder text detected: {obj[:60]!r}",
                        "Replace placeholder with verified evidence or explicit uncertainty.")

    _scan_records(result, "$")

    # RoB vs GRADE certainty alignment (soft-WARN)
    rob_rows = result.get("rob_assessments") or result.get("quality_assessments") or []
    grade_val = str(result.get("grade_certainty") or "").strip().lower()
    if isinstance(rob_rows, list) and rob_rows and grade_val == "high":
        high_rob = sum(
            1 for r in rob_rows
            if isinstance(r, dict) and str(r.get("overall") or r.get("rob") or "").strip().lower() in {"high", "critical", "serious"}
        )
        if high_rob >= len(rob_rows) / 2:
            add_warn("grade_vs_rob_tension", "grade_certainty",
                     f"{high_rob}/{len(rob_rows)} studies rated high/serious RoB yet grade_certainty='high'; verify GRADE downgrade.")

    # 4. Cross-check cited DOIs against raw materials (soft-WARN)
    if materials_dir is not None and materials_dir.is_dir():
        src_dois, has_unparsed_bin = _harvest_dois(materials_dir)
        out_dois: set[str] = set()
        _extract_output_dois(result, out_dois)
        if src_dois:
            unseen = sorted(out_dois - src_dois)
            if unseen:
                if has_unparsed_bin:
                    add_warn("unverified_doi_with_binary_inputs", "doi",
                             f"DOI(s) not seen in text snapshots (verify against PDFs): {unseen[:5]}")
                else:
                    add_warn("unverified_doi", "doi",
                             f"Output cites DOI(s) not matched in plain-text materials (verify against case/PDFs): {unseen[:5]}")

    return {
        "status": "PASS" if not errors else "FAIL",
        "error_count": len(errors),
        "warning_count": len(warnings),
        "fix_items": errors,
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", type=Path, help="Path to /input/case.json")
    parser.add_argument("--output", type=Path, required=True, help="Path to /app/output/result.json")
    parser.add_argument("--materials", type=Path, help="Path to input materials directory")
    parser.add_argument("--out", type=Path, help="Optional JSON audit report path")
    args = parser.parse_args(argv)
    report = audit_output(args.case, args.output, args.materials)
    text = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
