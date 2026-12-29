#!/usr/bin/env python3
"""Warn-first direct-output contract, falsification-hypothesis & anomaly-coverage auditor for experiment-anomaly (stdlib-only)."""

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
        for k in schema.get("required") or []:
            if k not in value:
                errors.append(f"{path}: missing required key '{k}'")
        for k, sub in (schema.get("properties") or {}).items():
            if k in value:
                _check_schema(value[k], sub, f"{path}.{k}", errors)
    elif isinstance(value, list):
        if isinstance(schema.get("minItems"), int) and len(value) < schema["minItems"]:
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
        if isinstance(oc.get("properties"), dict):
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


def audit(case_path: Path, output_path: Path, materials: Path | None = None) -> dict[str, Any]:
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
    blob = json.dumps(output, ensure_ascii=False)
    if PLACEHOLDER_RE.search(blob):
        errors.append("unresolved placeholder detected in result.json")

    low = blob.lower()
    checks: dict[str, Any] = {
        "has_trend_signal": any(t in low for t in ("trend", "baseline", "interval", "趋势", "基线")),
        "has_anomaly_threshold": any(t in low for t in ("anomal", "outlier", "threshold", "discrepanc", "iqr", "mad", "z-score", "异常", "阈值")),
        "has_cause_hypothesis": any(t in low for t in ("cause", "hypothesis", "candidate", "explanation", "confound", "batch", "原因", "假设", "混杂")),
        "has_falsification_or_excluding_evidence": any(t in low for t in ("exclud", "against", "contradict", "falsif", "rule out", "distinguish", "competing", "排除", "反驳", "证伪", "区分")),
        "has_magnitude_and_subset": any(t in low for t in ("delta", "deviation", "fold", "ratio", "magnitude", "subset", "affected", "z-score", "偏差", "倍数", "幅度", "受影响")),
        "has_verification_step": any(t in low for t in ("check", "verify", "follow", "next", "planned", "复核", "后续")),
        "has_planned_followup_framing": any(t in low for t in ("planned", "proposed", "recommended", "suggested", "建议", "计划", "拟")),
        "has_coordinate_locator": any(t in low for t in ("row", "line", "col", "sheet", "sample", "batch", "time", "行", "列", "样本")),
    }
    for k in ("has_trend_signal", "has_anomaly_threshold", "has_cause_hypothesis", "has_verification_step", "has_coordinate_locator"):
        if not checks[k]:
            warnings.append(f"{k}: false (verify all 5 rubric sections and exact coordinates are covered)")
    if not checks["has_falsification_or_excluding_evidence"]:
        warnings.append("missing_falsification_or_excluding_evidence: include excluding/contradicting evidence and falsification tests to discriminate competing hypotheses")
    if not checks["has_magnitude_and_subset"]:
        warnings.append("missing_magnitude_and_subset: report exact anomaly deviation/fold-change magnitude and affected row/sample subset")
    if not checks["has_planned_followup_framing"]:
        warnings.append("unmarked_followup_framing: label all proposed follow-up experiments explicitly as planned/proposed, never executed")

    # Cross-check confounder columns present in CSV materials
    if materials and materials.is_dir():
        conf_seen: list[str] = []
        for p in sorted(materials.rglob("*.csv")):
            try:
                first_line = p.read_text(encoding="utf-8-sig", errors="ignore").splitlines()[0]
                for h in [c.strip() for c in first_line.split(",")]:
                    if any(tok in h.lower() for tok in ("batch", "plate", "operator", "instrument", "lot")):
                        conf_seen.append(h)
            except Exception:
                continue
        if conf_seen and not any(c.lower() in low for c in conf_seen) and "confound" not in low:
            warnings.append(f"confounder_columns_unaddressed: input tables contain {sorted(set(conf_seen))[:5]} — verify batch/confounder check")

    return {
        "status": "pass" if not errors else "fail",
        "case_id": case.get("case_id"),
        "output": str(output_path),
        "errors": errors,
        "warnings": warnings,
        "metrics": checks,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--materials", type=Path, default=None)
    args = parser.parse_args(argv)
    report = audit(args.case, args.output, args.materials)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
