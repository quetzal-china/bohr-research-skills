"""Direct-output contract and claim-evidence link auditor for research-inquiry."""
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
    """Hard-FAIL only on provable contract/JSON/placeholder/dangling-internal-ID errors; soft-WARN on heuristics."""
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

    # 2. Placeholder scan + internal evidence_id link integrity (when explicit evidence list with IDs exists)
    evidence_ids: set[str] = set()
    for key in ("evidence", "evidence_matrix"):
        ev_list = result.get(key)
        if isinstance(ev_list, list):
            for row in ev_list:
                if isinstance(row, dict) and isinstance(row.get("id"), str) and row["id"].strip():
                    evidence_ids.add(row["id"].strip())

    def _scan(obj, path: str):
        if isinstance(obj, dict):
            if evidence_ids:
                for ref_key in ("evidence_ids", "support_ids", "counter_ids", "supporting_evidence_ids", "counterevidence_ids"):
                    refs = obj.get(ref_key)
                    if isinstance(refs, list):
                        for r in refs:
                            if isinstance(r, str) and r.strip() and r.strip() not in evidence_ids:
                                add_err("dangling_evidence_id", f"{path}.{ref_key}",
                                        f"Referenced evidence ID {r!r} not defined in output's evidence list.",
                                        f"Add {r!r} to evidence_matrix or fix the referenced ID.")
            for k, v in obj.items():
                _scan(v, f"{path}.{k}")
        elif isinstance(obj, list):
            for idx, it in enumerate(obj):
                _scan(it, f"{path}[{idx}]")
        elif isinstance(obj, str):
            if PLACEHOLDER_RE.search(obj):
                add_err("literal_placeholder", path, f"Unresolved placeholder text detected: {obj[:60]!r}",
                        "Replace placeholder with verified evidence or explicit unknown/limitation.")

    _scan(result, "$")

    # Soft warnings for deep-research discipline
    flat = json.dumps(result, ensure_ascii=False).lower()
    if not any(tok in flat for tok in ("counter", "conflict", "falsif", "反证", "冲突", "推翻", "矛盾")):
        add_warn("missing_counterevidence_mention", "$",
                 "No counterevidence/conflict keyword found; confirm rival hypotheses and limitations were checked.")
    if not any(tok in flat for tok in ("sensitivity", "ablat", "family", "撤", "敏感", "稳健", "依赖")):
        add_warn("missing_robustness_mention", "$",
                 "No source-family sensitivity/robustness check keyword found; confirm single-source dependence was inspected.")
    has_gap = any(tok in flat for tok in ("gap", "limitation", "unknown", "unresolved", "空白", "局限", "未决"))
    if has_gap and not any(tok in flat for tok in ("next_step", "next step", "falsifi", "trigger", "planned", "下一步", "可证伪", "计划")):
        add_warn("missing_gap_and_next_step_separation", "$",
                 "Output reports evidence gaps/limitations without explicit falsifiable next steps or decision triggers.")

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
    parser.add_argument("--materials", type=Path, help="Optional directory with input materials")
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
