"""Direct-output contract and trend-arithmetic auditor for trend-audit."""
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


def audit_output(case_path: Path | None, output_path: Path, materials_dir: Path | None = None) -> dict:
    """Hard-FAIL only on provable contract/JSON/placeholder/slice-arithmetic errors; soft-WARN on heuristics."""
    del materials_dir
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
                        f"Add top-level key '{name}' per /input/case.json.")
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

    # 2. Scan placeholders & provable time-slice arithmetic errors
    def _scan(obj, path: str):
        if isinstance(obj, dict):
            tc = obj.get("topic_count") if "topic_count" in obj else obj.get("matched_count")
            tot = obj.get("total_count") if "total_count" in obj else obj.get("denominator")
            if type(tc) is int and type(tot) is int and (tc < 0 or tot < 0 or tc > tot):
                add_err("topic_exceeds_denominator", path,
                        f"Topic count ({tc}) invalid against denominator ({tot}).",
                        "Ensure 0 <= topic_count <= total_count in every time slice.")
            share = obj.get("share")
            if isinstance(share, (int, float)) and not isinstance(share, bool) and not (0.0 <= share <= 1.0 + 1e-6):
                add_err("share_out_of_range", f"{path}.share", f"Share {share} outside [0, 1].",
                        "Express share as a proportion in [0, 1] (or use share_pct in [0, 100]).")
            pct = obj.get("share_pct") if "share_pct" in obj else obj.get("percentage")
            if isinstance(pct, (int, float)) and not isinstance(pct, bool) and not (0.0 <= pct <= 100.0 + 1e-6):
                add_err("percentage_out_of_range", f"{path}.share_pct", f"Percentage {pct} outside [0, 100].",
                        "Express percentage within [0, 100].")
            prev = obj.get("previous_count")
            gr = obj.get("growth_rate")
            if prev == 0 and isinstance(gr, (int, float)) and not isinstance(gr, bool):
                add_err("zero_baseline_growth_rate", f"{path}.growth_rate",
                        f"Finite growth_rate={gr} reported from previous_count=0.",
                        "Set growth_rate=null when baseline count is 0 and report raw count change instead.")
            for k, v in obj.items():
                _scan(v, f"{path}.{k}")
        elif isinstance(obj, list):
            for idx, it in enumerate(obj):
                _scan(it, f"{path}[{idx}]")
        elif isinstance(obj, str):
            if PLACEHOLDER_RE.search(obj):
                add_err("literal_placeholder", path, f"Unresolved placeholder text detected: {obj[:60]!r}",
                        "Replace placeholder with verified figures or explicit uncertainty.")

    _scan(result, "$")

    # Soft warnings
    flat = json.dumps(result, ensure_ascii=False).lower()
    if not any(tok in flat for tok in ("sensitivity", "denominator", "alias", "口径", "分母", "敏感")):
        add_warn("missing_sensitivity_mention", "$",
                 "No denominator/terminology sensitivity keyword found; verify whether alternative definitions reverse the trend.")
    slices = result.get("slices") or result.get("timeline") or result.get("years") or []
    multi_year = isinstance(slices, list) and len(slices) >= 3
    if multi_year and not any(tok in flat for tok in ("lag", "truncat", "partial", "incomplete", "cutoff", "滞后", "截断", "不完整")):
        add_warn("missing_indexing_lag_check", "$",
                 "Multi-year trend lacks indexing-lag/truncation caveat; verify final-year completeness before declaring a decline.")
    if multi_year and not any(tok in flat for tok in ("hhi", "concentrat", "venue", "lab", "group", "集中度", "期刊", "团队")):
        add_warn("missing_concentration_or_venue_scope_check", "$",
                 "Multi-year trend lacks single-lab concentration (HHI) or venue-scope shift check; verify surge is field-wide.")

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
    parser.add_argument("--materials", type=Path, help="Optional directory with trend corpus files")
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
