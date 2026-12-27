#!/usr/bin/env python3
"""Direct-output contract and formula-evidence auditor (stdlib-only, exit 1 on errors)."""

from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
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
FULL_REPRO_CLAIM_RE = re.compile(r"\b(?:fully reproduced|exact reproduction|verified reproduction)\b|完全复现", re.IGNORECASE)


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
        req = schema.get("required")
        if isinstance(req, list):
            for k in req:
                if k not in value:
                    errors.append(f"{path}: missing required key '{k}'")
        props = schema.get("properties")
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


def _scan_xml_formula_ids(materials: Path | None) -> tuple[int, set[str]]:
    if not materials or not materials.is_dir():
        return 0, set()
    math_nodes = 0
    ids: set[str] = set()
    for p in sorted(materials.rglob("*.xml")):
        raw = p.read_text(encoding="utf-8", errors="replace")
        if "<!ENTITY" in raw:
            continue
        try:
            root = ET.fromstring(raw)
        except Exception:
            continue
        for el in root.iter():
            local = el.tag.split("}")[-1]
            if local == "math":
                math_nodes += 1
            if local in {"disp-formula", "inline-formula", "math"} and el.attrib.get("id"):
                ids.add(el.attrib["id"])
    return math_nodes, ids


def _check_domain_formula(output: dict[str, Any], materials: Path | None, errors: list[str], warnings: list[str]) -> dict[str, Any]:
    blob = json.dumps(output, ensure_ascii=False)
    if PLACEHOLDER_RE.search(blob):
        errors.append("unresolved placeholder detected in output JSON")

    math_nodes, xml_ids = _scan_xml_formula_ids(materials)
    status = str(output.get("status", "")).lower()

    # Check missing-formula branch honesty
    if materials and materials.is_dir() and math_nodes == 0:
        if status in {"complete", "completed", "verified", "reproduced"}:
            warnings.append(
                f"no_mathml_in_materials_but_status={status!r}: verify whether missing-formula case requires 'partial' or 'insufficient_evidence'"
            )
        if FULL_REPRO_CLAIM_RE.search(blob):
            errors.append("no MathML found in materials, yet output claims full/verified reproduction")

    # Check symbol table / formula items for source locator & unit hygiene
    symbol_count = 0
    unanchored_symbols = 0
    for key in ("symbols", "symbol_table", "variables"):
        items = output.get(key)
        if isinstance(items, list):
            for idx, item in enumerate(items[:100]):
                if not isinstance(item, dict):
                    continue
                symbol_count += 1
                has_loc = any(item.get(k) not in (None, "", [], {}) for k in ("locator", "source", "definition_locator", "equation", "formula_id", "ref"))
                if not has_loc:
                    unanchored_symbols += 1
                    warnings.append(f"output.{key}[{idx}]: symbol lacks source/equation locator")
                if "unit" not in item and "units" not in item and "dimension" not in item:
                    warnings.append(f"output.{key}[{idx}]: symbol lacks unit/dimension field (mark unknown/dimensionless explicitly)")

    # Cross-check referenced source_id against XML formula IDs when provided
    formulas = output.get("formulas")
    bad_ids: list[str] = []
    if isinstance(formulas, list) and xml_ids:
        for idx, f in enumerate(formulas[:100]):
            if isinstance(f, dict) and f.get("source_id") and f["source_id"] not in xml_ids:
                bad_ids.append(f"formulas[{idx}].source_id={f['source_id']!r}")
        if bad_ids:
            warnings.append(f"formula_ids_not_in_xml_attributes: {bad_ids[:8]} (verify against XML path/label)")

    # Check unknown vs zero warning in numeric checks
    for key in ("numeric_check", "numeric_checks", "replay", "replays"):
        val = output.get(key)
        if isinstance(val, dict) and val.get("status") == "insufficient_evidence" and val.get("computed_si") in (0, "0", 0.0):
            errors.append(f"output.{key}: status is insufficient_evidence but computed_si is zero — do not zero-fill unknowns")

    low = blob.lower()
    if not any(tok in low for tok in ("dimension", "unit", "si", "量纲", "单位")):
        warnings.append("missing_dimensional_check_signal: include SI unit or dimensional consistency check")
    if not any(tok in low for tok in ("assumption", "boundary", "domain", "limit", "uncertaint", "missing", "假设", "边界", "缺失")):
        warnings.append("missing_boundary_or_assumption_signal: record assumptions, domain restrictions, and missing evidence")

    return {
        "material_math_nodes": math_nodes,
        "material_formula_ids": len(xml_ids),
        "symbol_count": symbol_count,
        "unanchored_symbols": unanchored_symbols,
    }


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
    metrics = _check_domain_formula(output, materials, errors, warnings) if isinstance(output, dict) else {}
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
    parser.add_argument("--case", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--materials", type=Path, default=None)
    args = parser.parse_args(argv)
    report = audit(args.case, args.output, args.materials)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
