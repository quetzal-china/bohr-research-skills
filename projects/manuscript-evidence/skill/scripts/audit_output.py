#!/usr/bin/env python3
"""Direct-output contract and manuscript-evidence auditor (stdlib-only, exit 1 on errors)."""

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
DOI_RE = re.compile(r"\b10\.\d{4,9}/[^\s\"'<>),;]+", re.IGNORECASE)
PLACEHOLDER_RE = re.compile(
    r"\b(?:TODO|TBD|FIXME|XXX|PLACEHOLDER)\b|\{\{[^}]+\}\}|\[(?:插入|待补|TBD|TODO|citation needed)\]",
    re.IGNORECASE,
)
NUM_UNIT_RE = re.compile(
    r"[-−+]?\d+(?:,\d{3})*(?:\.\d+)?\s*(?:%|ppb|ppm|ppt|km/s|m/s|mg/L|µg/mL|ug/mL|mV|V|mM|µM|nM|nm|µm|mm|cm|kg|mg)\b"
)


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


def _norm_doi(doi: str) -> str:
    return doi.lower().rstrip(".,;:)]}>")


def _collect_material_text(materials: Path | None) -> str:
    if not materials or not materials.exists():
        return ""
    chunks: list[str] = []
    paths = [materials] if materials.is_file() else sorted(p for p in materials.rglob("*") if p.is_file())
    for p in paths:
        if p.suffix.lower() in {".md", ".txt", ".csv", ".tsv", ".json", ".xml", ".bib", ".tex", ".yaml", ".yml"}:
            try:
                chunks.append(p.read_text(encoding="utf-8", errors="replace"))
            except Exception:
                continue
    return "\n".join(chunks)


def audit(case_path: Path, output_path: Path, materials: Path | None = None, draft_path: Path | None = None) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    metrics: dict[str, Any] = {"placeholders": 0, "unverified_dois": 0, "unmatched_numeric_units": 0}
    try:
        case = load_strict_json(case_path)
    except Exception as exc:
        return {"status": "fail", "errors": [f"invalid case.json: {exc}"], "warnings": [], "metrics": metrics}
    if not output_path.exists():
        return {"status": "fail", "errors": [f"output file missing: {output_path}"], "warnings": [], "metrics": metrics}
    try:
        output = load_strict_json(output_path)
    except Exception as exc:
        return {"status": "fail", "errors": [f"invalid strict JSON in {output_path}: {exc}"], "warnings": [], "metrics": metrics}

    check_contract(case, output, errors)

    blobs: list[tuple[str, str]] = [("output", json.dumps(output, ensure_ascii=False))]
    if draft_path is not None:
        if not draft_path.exists():
            errors.append(f"draft file missing: {draft_path}")
        else:
            blobs.append((str(draft_path), draft_path.read_text(encoding="utf-8", errors="replace")))

    mat_text = _collect_material_text(materials)
    mat_dois = {_norm_doi(d) for d in DOI_RE.findall(mat_text)} if mat_text else set()
    mat_nums_norm = {re.sub(r"\s+", "", x).replace("\u2212", "-") for x in NUM_UNIT_RE.findall(mat_text)} if mat_text else set()

    for label, text in blobs:
        hits = PLACEHOLDER_RE.findall(text)
        if hits:
            metrics["placeholders"] += len(hits)
            errors.append(f"{label}: unresolved placeholder(s) found: {sorted(set(hits))[:8]}")
        if mat_text:
            out_dois = sorted({_norm_doi(d) for d in DOI_RE.findall(text)})
            bad_dois = [d for d in out_dois if d not in mat_dois]
            if bad_dois:
                metrics["unverified_dois"] += len(bad_dois)
                errors.append(f"{label}: DOI(s) not present in supplied materials (possible fabrication): {bad_dois[:8]}")
            out_nums = sorted({re.sub(r"\s+", "", x).replace("\u2212", "-") for x in NUM_UNIT_RE.findall(text)})
            novel_nums = [n for n in out_nums if n not in mat_nums_norm]
            if novel_nums:
                metrics["unmatched_numeric_units"] += len(novel_nums)
                warnings.append(
                    f"{label}: numeric-with-unit values not verbatim in materials (confirm derived or recomputed): {novel_nums[:12]}"
                )

    combined_lower = "\n".join(t for _, t in blobs).lower()
    if not any(tok in combined_lower for tok in ("source", "locator", "evidence", "change", "diff", "limitation", "uncertaint", "来源", "证据", "修改")):
        warnings.append("missing_provenance_or_change_signal: include source locators, uncertainty, or change records")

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
    parser.add_argument("--draft", type=Path, default=None)
    args = parser.parse_args(argv)
    report = audit(args.case, args.output, args.materials, args.draft)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
