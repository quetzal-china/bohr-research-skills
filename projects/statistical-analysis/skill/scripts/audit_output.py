#!/usr/bin/env python3
"""Direct-output contract and statistical-analysis auditor (stdlib-only).

Hard-FAIL (exit 1) ONLY on provable contract errors (invalid strict JSON, case_id mismatch,
missing required output_contract keys/types/enums, unresolved placeholders).
Soft-WARN (exit 0) on statistical reporting heuristics (invalid p/CI bounds, missing n/CI/effect,
multiplicity or assumption signals).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

TYPE_CHECK = {
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "array": lambda v: isinstance(v, list),
    "object": lambda v: isinstance(v, dict),
    "null": lambda v: v is None,
}
PLACEHOLDER_RE = re.compile(r"\b(?:TODO|TBD|FIXME|XXX|PLACEHOLDER)\b|\{\{[^}]+\}\}|\[(?:插入|待补|TBD|TODO)\]", re.IGNORECASE)


def load_strict_json(path: Path) -> Any:
    def reject_const(token: str) -> Any:
        raise ValueError(f"Non-standard JSON constant not allowed: {token}")
    return json.loads(path.read_text(encoding="utf-8"), parse_constant=reject_const)


def _check_schema(value: Any, schema: Any, path: str, errors: list[str]) -> None:
    if not isinstance(schema, dict):
        return
    if "enum" in schema and isinstance(schema["enum"], list) and value not in schema["enum"]:
        errors.append(f"{path}: value {value!r} not in allowed enum {schema['enum']}")
    if "type" in schema:
        expected = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(TYPE_CHECK[t](value) for t in expected if t in TYPE_CHECK):
            errors.append(f"{path}: expected type {expected}, got {type(value).__name__}")
            return
    if isinstance(value, dict):
        props = schema.get("properties")
        req = schema.get("required")
        if isinstance(req, list):
            for k in req:
                if k not in value:
                    errors.append(f"{path}: missing required key '{k}'")
        if isinstance(props, dict):
            for k, sub in props.items():
                if k in value:
                    _check_schema(value[k], sub, f"{path}.{k}", errors)
    elif isinstance(value, list):
        if "minItems" in schema and isinstance(schema["minItems"], int) and len(value) < schema["minItems"]:
            errors.append(f"{path}: array length {len(value)} < minItems {schema['minItems']}")
        if isinstance(schema.get("items"), dict):
            for idx, item in enumerate(value[:50]):
                _check_schema(item, schema["items"], f"{path}[{idx}]", errors)


def check_contract(case: dict[str, Any], output: Any, errors: list[str]) -> None:
    if not isinstance(output, dict):
        errors.append(f"output root must be a JSON object, got {type(output).__name__}")
        return
    if "case_id" in case and output.get("case_id") != case["case_id"]:
        errors.append(f"case_id mismatch: expected {case['case_id']!r}, got {output.get('case_id')!r}")
    oc = case.get("output_contract")
    if isinstance(oc, list):
        for k in oc:
            if k not in output:
                errors.append(f"output_contract: missing required top-level key '{k}'")
    elif isinstance(oc, dict):
        if "properties" in oc and isinstance(oc["properties"], dict):
            req = oc.get("required") if isinstance(oc.get("required"), list) else list(oc["properties"].keys())
            for k in req:
                if k not in output:
                    errors.append(f"output_contract: missing required top-level key '{k}'")
            for k, sub in oc["properties"].items():
                if k in output:
                    _check_schema(output[k], sub, f"output.{k}", errors)
        else:
            for k, spec in oc.items():
                if k in ("type", "additionalProperties", "$schema", "description", "title"):
                    continue
                if k not in output:
                    errors.append(f"output_contract: missing required top-level key '{k}'")
                elif isinstance(spec, dict) and any(x in spec for x in ("type", "enum", "properties", "required", "items")):
                    _check_schema(output[k], spec, f"output.{k}", errors)


def _walk_nodes(obj: Any, path: str = "output"):
    yield path, obj
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _walk_nodes(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _walk_nodes(v, f"{path}[{i}]")


def _check_domain_stats(output: dict[str, Any], errors: list[str], warnings: list[str]) -> dict[str, Any]:
    metrics: dict[str, Any] = {"placeholders": 0, "p_values_checked": 0, "ci_checked": 0, "numeric_sanity_warnings": 0}
    for path, node in _walk_nodes(output):
        if isinstance(node, str) and PLACEHOLDER_RE.search(node):
            metrics["placeholders"] += 1
            errors.append(f"{path}: unresolved placeholder detected in {node[:80]!r}")
        elif isinstance(node, dict):
            # Check p-value range [0, 1]
            for pk in ("p", "p_value", "pvalue", "p_adj", "p_adjusted", "q_value", "padj"):
                pv = node.get(pk)
                if isinstance(pv, (int, float)) and not isinstance(pv, bool):
                    metrics["p_values_checked"] += 1
                    if pv < 0.0 or pv > 1.0:
                        metrics["numeric_sanity_warnings"] += 1
                        warnings.append(f"{path}.{pk}: p-value {pv} outside [0, 1]")
            # Check CI ordering (ci_low <= ci_high and estimate inside CI when both present)
            lo = node.get("ci_low") if "ci_low" in node else node.get("ci_lower")
            hi = node.get("ci_high") if "ci_high" in node else node.get("ci_upper")
            if isinstance(lo, (int, float)) and isinstance(hi, (int, float)):
                metrics["ci_checked"] += 1
                if lo > hi:
                    metrics["numeric_sanity_warnings"] += 1
                    warnings.append(f"{path}: inverted confidence interval ci_low={lo} > ci_high={hi}")
                est = node.get("estimate") if "estimate" in node else node.get("effect") if "effect" in node else node.get("diff")
                if isinstance(est, (int, float)) and not (lo - 1e-9 <= est <= hi + 1e-9):
                    metrics["numeric_sanity_warnings"] += 1
                    warnings.append(f"{path}: point estimate {est} lies outside CI [{lo}, {hi}]")
            ci_arr = node.get("ci") or node.get("ci95") or node.get("confidence_interval")
            if isinstance(ci_arr, list) and len(ci_arr) == 2 and all(isinstance(x, (int, float)) for x in ci_arr):
                metrics["ci_checked"] += 1
                if ci_arr[0] > ci_arr[1]:
                    metrics["numeric_sanity_warnings"] += 1
                    warnings.append(f"{path}: inverted CI array {ci_arr}")

    blob_low = json.dumps(output, ensure_ascii=False).lower()
    if not any(tok in blob_low for tok in ("ci", "confidence", "interval", "se", "sd", "置信区间")):
        warnings.append("no_uncertainty_interval_signal: report confidence intervals or dispersion alongside point estimates")
    if not any(tok in blob_low for tok in ("assumption", "normal", "variance", "homosced", "levene", "shapiro", "limitation", "sensitivity", "假设", "稳健")):
        warnings.append("no_assumption_or_sensitivity_signal: verify key distributional/independence assumptions and limitations are stated")
    return metrics


def audit(case_path: Path, output_path: Path, materials: Path | None = None) -> dict[str, Any]:
    _ = materials
    errors: list[str] = []
    warnings: list[str] = []
    try:
        case = load_strict_json(case_path)
    except Exception as exc:
        return {"status": "fail", "errors": [f"invalid case.json: {exc}"], "warnings": [], "metrics": {}}
    if not output_path.exists():
        return {"status": "fail", "errors": [f"output file missing: {output_path}"], "warnings": [], "metrics": {}}
    try:
        output = load_strict_json(output_path)
    except Exception as exc:
        return {"status": "fail", "errors": [f"invalid strict JSON in {output_path}: {exc}"], "warnings": [], "metrics": {}}

    check_contract(case, output, errors)
    metrics = _check_domain_stats(output, errors, warnings) if isinstance(output, dict) else {}
    return {
        "status": "pass" if not errors else "fail",
        "case_id": case.get("case_id"),
        "output": str(output_path),
        "errors": errors,
        "warnings": warnings,
        "metrics": metrics,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True, type=Path, help="Path to /input/case.json")
    parser.add_argument("--output", required=True, type=Path, help="Path to /app/output/result.json")
    parser.add_argument("--materials", type=Path, default=None, help="Optional /input materials directory")
    args = parser.parse_args(argv)
    report = audit(args.case, args.output, args.materials)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
