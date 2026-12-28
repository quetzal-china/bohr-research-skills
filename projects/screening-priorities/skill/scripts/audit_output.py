#!/usr/bin/env python3
"""Direct-output contract and screening-priority auditor (stdlib-only).

Hard-FAIL (exit 1) ONLY on provable contract errors (invalid strict JSON, case_id mismatch,
missing required output_contract keys/types/enums, unresolved placeholders).
Soft-WARN (exit 0) on conservation math, rationale/evidence gaps, or tier-overlap heuristics.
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
EVIDENCE_KEYS = ("reason", "rationale", "evidence", "snippet", "quote", "criteria", "explanation", "justification", "why")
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


def _walk_strings(obj: Any, path: str = "output"):
    if isinstance(obj, str):
        yield path, obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from _walk_strings(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _walk_strings(v, f"{path}[{i}]")


def _extract_id(item: Any) -> str | None:
    if isinstance(item, str):
        return item.strip() or None
    if isinstance(item, dict):
        for k in ("id", "record_id", "candidate_id", "paper_id", "doc_id"):
            if item.get(k) not in (None, ""):
                return str(item[k]).strip()
    return None


def _check_domain_screening(output: dict[str, Any], errors: list[str], warnings: list[str]) -> dict[str, Any]:
    metrics: dict[str, Any] = {"placeholders": 0, "items_with_rationale": 0, "items_without_rationale": 0}
    for path, text in _walk_strings(output):
        if PLACEHOLDER_RE.search(text):
            metrics["placeholders"] += 1
            errors.append(f"{path}: unresolved placeholder detected in {text[:80]!r}")

    for key in ("ranked", "shortlist", "priority_queue", "candidates", "decisions", "included", "excluded", "borderline"):
        items = output.get(key)
        if not isinstance(items, list):
            continue
        for idx, item in enumerate(items[:200]):
            if not isinstance(item, dict):
                continue
            if any(item.get(ek) not in (None, "", [], {}) for ek in EVIDENCE_KEYS):
                metrics["items_with_rationale"] += 1
            else:
                metrics["items_without_rationale"] += 1
                warnings.append(f"output.{key}[{idx}]: candidate decision lacks explicit rationale/evidence field")

    # Soft-check overlap between mutually exclusive included vs excluded lists
    inc_ids = {i for i in (_extract_id(x) for x in (output.get("included") or [])) if i}
    exc_ids = {i for i in (_extract_id(x) for x in (output.get("excluded") or [])) if i}
    overlap = sorted(inc_ids & exc_ids)
    if overlap:
        warnings.append(f"included_excluded_overlap: candidate IDs appear in both included and excluded: {overlap[:10]}")

    # Soft-check conservation when explicit counts dict is present
    counts = output.get("counts") or output.get("summary")
    if isinstance(counts, dict):
        raw_n = counts.get("raw_total") or counts.get("total_raw")
        rep_n = counts.get("representatives") or counts.get("unique_representatives")
        alias_n = counts.get("aliases") or counts.get("duplicates")
        if all(isinstance(x, int) for x in (raw_n, rep_n, alias_n)):
            if raw_n != rep_n + alias_n:
                warnings.append(f"conservation_mismatch: raw_total ({raw_n}) != representatives ({rep_n}) + aliases ({alias_n})")

    blob_low = json.dumps(output, ensure_ascii=False).lower()
    if not any(tok in blob_low for tok in ("tie", "cutoff", "boundary", "borderline", "ambig", "missing", "uncert", "边界", "并列", "待核")):
        warnings.append("no_boundary_or_uncertainty_signal: consider documenting k-cutoff ties, borderline items, or missing-field limits")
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
    metrics = _check_domain_screening(output, errors, warnings) if isinstance(output, dict) else {}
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
