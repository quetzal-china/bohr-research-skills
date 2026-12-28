"""Warn-first direct-output contract, provenance, and field-gap auditor for federated-search (stdlib-only)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit_federated_provenance as afp  # noqa: E402

TYPE_MAP = {
    "string": str, "str": str,
    "integer": int, "int": int,
    "number": (int, float), "float": (int, float),
    "boolean": bool, "bool": bool,
    "array": list, "list": list,
    "object": dict, "dict": dict,
}
DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s,;)}\]\"'<>]+)", re.I)
PMCID_RE = re.compile(r"\b(PMC\d{5,10})\b", re.I)
OPENALEX_RE = re.compile(r"\b(W\d{7,12})\b")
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


def _harvest_ids_from_dir(materials_dir: Path) -> tuple[set[str], set[str], set[str], bool]:
    dois, pmcids, oas = set(), set(), set()
    has_error_or_truncated = False
    for p in sorted(materials_dir.rglob("*")):
        if not p.is_file() or p.is_symlink():
            continue
        raw = p.read_bytes()
        if b"\x00" in raw[:4096]:
            continue
        text = raw.decode("utf-8-sig", errors="replace")
        for m in DOI_RE.finditer(text):
            dois.add(m.group(1).rstrip(".,;)\"'").lower())
        for m in PMCID_RE.finditer(text):
            pmcids.add(m.group(1).upper())
        for m in OPENALEX_RE.finditer(text):
            oas.add(m.group(1).upper())
        if p.suffix.lower() == ".json":
            try:
                obj = json.loads(text)
                if isinstance(obj, dict):
                    msg = obj.get("message")
                    if isinstance(msg, dict) and isinstance(msg.get("items"), list):
                        tot = msg.get("total-results")
                        if isinstance(tot, int) and tot > len(msg["items"]):
                            has_error_or_truncated = True
                    if isinstance(obj.get("resultList"), dict) and isinstance(obj["resultList"].get("result"), list):
                        hc = obj.get("hitCount")
                        if isinstance(hc, int) and hc > len(obj["resultList"]["result"]):
                            has_error_or_truncated = True
                    if any(k in obj for k in ("error", "http_status", "status_code")) and not any(k in obj for k in ("message", "resultList", "results", "records")):
                        has_error_or_truncated = True
            except json.JSONDecodeError:
                has_error_or_truncated = True
    return dois, pmcids, oas, has_error_or_truncated


def _extract_output_ids(obj, dois: set[str], pmcids: set[str]):
    if isinstance(obj, dict):
        for k, v in obj.items():
            kl = k.lower()
            if kl == "doi" and isinstance(v, str):
                s = re.sub(r"^(?:doi:\s*|https?://(?:dx\.)?doi\.org/)", "", v.strip(), flags=re.I)
                if DOI_RE.fullmatch(s):
                    dois.add(s.lower())
            elif kl == "pmcid" and isinstance(v, str) and PMCID_RE.fullmatch(v.strip()):
                pmcids.add(v.strip().upper())
            else:
                _extract_output_ids(v, dois, pmcids)
    elif isinstance(obj, list):
        for item in obj:
            _extract_output_ids(item, dois, pmcids)


def audit_output(case_path: Path | None, output_path: Path, materials_dir: Path | None = None) -> dict:
    """Strictly warn-first: hard-FAIL (exit 1) ONLY on provable contract/JSON/placeholder errors; all domain checks are soft warnings (exit 0)."""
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
        blob = json.dumps(result, ensure_ascii=False, allow_nan=False)
    except Exception as exc:
        add_err("invalid_json", str(output_path), f"Strict JSON parse/serialize failed: {exc}",
                "Rewrite valid UTF-8 JSON without NaN/Infinity.")
        return {"status": "FAIL", "error_count": len(errors), "warning_count": 0, "fix_items": errors, "warnings": []}

    if not isinstance(result, dict):
        add_err("root_not_object", "$", "Top-level JSON must be an object.", "Wrap output in a JSON object.")
        return {"status": "FAIL", "error_count": len(errors), "warning_count": 0, "fix_items": errors, "warnings": []}

    if PLACEHOLDER_RE.search(blob):
        add_err("literal_placeholder", "$", "Unresolved placeholder text detected in output JSON.",
                "Replace placeholder text with verified snapshot observations or explicit uncertainty.")

    # 1. Provable contract checks (hard-FAIL)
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
                        f"Add top-level key '{name}' per /input/case.json.")
                continue
            if name in result:
                val = result[name]
                if val is None and spec.get("required", True):
                    add_err("null_contract_field", name, f"Required field '{name}' is null.",
                            f"Fill '{name}' with observed data or explicit structure.")
                elif val is not None and not _type_matches(val, spec.get("type")):
                    add_err("wrong_field_type", name,
                            f"Field '{name}' expected {spec.get('type')}, got {type(val).__name__}.",
                            f"Convert '{name}' to {spec.get('type')}.")
                if spec.get("enum") and val not in spec["enum"]:
                    add_err("invalid_enum_value", name,
                            f"Field '{name}'={val!r} not in {spec['enum']}.",
                            f"Use one of {spec['enum']}.")

    # 2. Domain checks (ALL soft-WARN so valid agent outputs are never blocked!)
    cov = result.get("coverage") if isinstance(result.get("coverage"), dict) else {}
    inp_rows = cov.get("input_rows")
    uniq_works = cov.get("unique_works")
    merged_rows = cov.get("merged_rows")
    if isinstance(inp_rows, int) and isinstance(uniq_works, int):
        if uniq_works > inp_rows:
            add_warn("dedup_count_violation", "coverage",
                     f"unique_works ({uniq_works}) exceeds input_rows ({inp_rows}); verify deduplication counts.")
        if isinstance(merged_rows, int) and inp_rows - uniq_works != merged_rows:
            add_warn("dedup_arithmetic_mismatch", "coverage.merged_rows",
                     f"input_rows ({inp_rows}) - unique_works ({uniq_works}) != merged_rows ({merged_rows}).")

    qlog = result.get("query_log")
    if isinstance(qlog, list):
        bad_q = [q.get("id") for q in qlog if isinstance(q, dict) and q.get("outcome") not in (None, "read", "empty")]
        if bad_q and result.get("status") in {"complete", "completed", "success"}:
            add_warn("status_hides_source_gap", "status",
                     f"Query log has incomplete/failed queries {bad_q} while status={result.get('status')!r}; consider status='partial'.")

    if materials_dir is not None and materials_dir.is_dir():
        src_dois, src_pmcids, _src_oas, has_trunc_or_err = _harvest_ids_from_dir(materials_dir)
        out_dois: set[str] = set()
        out_pmcids: set[str] = set()
        _extract_output_ids(result, out_dois, out_pmcids)
        if src_dois:
            unseen_dois = sorted(out_dois - src_dois)
            if unseen_dois:
                add_warn("unverified_doi", "doi",
                         f"DOI(s) not matched verbatim in plain-text snapshots (verify against PDFs/originals): {unseen_dois[:5]}")
        if src_pmcids:
            unseen_pmcids = sorted(out_pmcids - src_pmcids)
            if unseen_pmcids:
                add_warn("unverified_pmcid", "pmcid",
                         f"PMCID(s) not matched verbatim in plain-text snapshots (verify against originals): {unseen_pmcids[:5]}")
        if has_trunc_or_err and result.get("status") in {"complete", "completed", "success"}:
            has_unc = bool(result.get("uncertainty") or result.get("uncertainties") or result.get("gaps"))
            if not has_unc:
                add_warn("truncated_or_error_source_unflagged", "status",
                         "Supplied materials contain a truncated or error snapshot, yet status is complete with no uncertainty disclosure.")

    # 3. Soft-WARN query-equivalence, 6-link provenance trace & systematic field-gap summary
    prov_summary = None
    if isinstance(result.get("query_log"), list) or isinstance(result.get("works"), list):
        prov_summary = afp.audit_provenance_and_gaps(result)
        for w in prov_summary["warnings"]:
            add_warn("federated_provenance", "provenance", w)

    report = {
        "status": "PASS" if not errors else "FAIL",
        "error_count": len(errors),
        "warning_count": len(warnings),
        "fix_items": errors,
        "warnings": warnings,
    }
    if prov_summary is not None:
        report["provenance_summary"] = {
            "trace_completeness_rate": prov_summary["provenance_trace"]["trace_completeness_rate"],
            "exclusive_works_by_source": prov_summary["source_coverage"]["exclusive_works_by_source"],
            "systematic_field_gaps": prov_summary["source_coverage"]["systematic_field_gaps"],
        }
    return report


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
