#!/usr/bin/env python3
"""Warn-first direct-output contract, claim-hierarchy, prior-art cutoff, NPL-track & FTO/legal-status auditor for patent-trail (stdlib-only)."""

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
OVERCLAIM_RE = re.compile(
    r"\b(?:exhaustive family|freedom to operate guaranteed|clear FTO|legally valid today|does not infringe|no infringement risk|confirmed active)\b|保证无侵权|绝对有效|确认有效",
    re.IGNORECASE,
)
ISO_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
PATENT_NO_RE = re.compile(r"\b(?:US|WO|EP|CN|JP|KR|GB|DE)[-\s]?\d{4,12}(?:[-\s]?[A-Z]\d?)?\b")
DOI_RE = re.compile(r"\b10\.\d{4,9}/[^\s\"'<>),;]+", re.IGNORECASE)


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


def _walk_dicts(obj: Any):
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from _walk_dicts(v)
    elif isinstance(obj, list):
        for item in obj:
            yield from _walk_dicts(item)


def _extract_iso_date(val: Any) -> str | None:
    if not isinstance(val, str):
        return None
    m = ISO_DATE_RE.search(val)
    return m.group(1) if m else None


def _check_prior_art_cutoff(output: dict[str, Any], warnings: list[str]) -> int:
    """Soft-WARN detector for prior-art items dated strictly after target priority/filing date."""
    target_cutoffs: list[str] = []
    for key in ("priority_date", "earliest_priority_date", "filing_date", "cutoff_date"):
        dt = _extract_iso_date(output.get(key))
        if dt:
            target_cutoffs.append(dt)
    for d in _walk_dicts(output):
        if isinstance(d.get("target_patent"), dict):
            for key in ("priority_date", "filing_date"):
                dt = _extract_iso_date(d["target_patent"].get(key))
                if dt:
                    target_cutoffs.append(dt)
    if not target_cutoffs:
        return 0
    cutoff = min(target_cutoffs)
    leakages = 0
    for d in _walk_dicts(output):
        for list_key in ("prior_art", "prior_art_references", "cited_prior_art"):
            items = d.get(list_key)
            if not isinstance(items, list):
                continue
            for item in items:
                if not isinstance(item, dict):
                    continue
                pub_dt = _extract_iso_date(item.get("publication_date") or item.get("pub_date") or item.get("date"))
                if pub_dt and pub_dt > cutoff:
                    ref_id = item.get("id") or item.get("patent_number") or item.get("doi") or "ref"
                    leakages += 1
                    warnings.append(
                        f"post_filing_prior_art_leakage: {ref_id} dated {pub_dt} is after target priority/filing cutoff {cutoff}"
                    )
    return leakages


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
    blob = json.dumps(output, ensure_ascii=False)
    if PLACEHOLDER_RE.search(blob):
        errors.append("unresolved placeholder detected in result.json")

    hits = sorted({m.group(0) for m in OVERCLAIM_RE.finditer(blob)})
    if hits:
        warnings.append(f"legal_or_family_overclaim_warning: {hits[:6]} (keep observed links, FTO, and legal status bounded)")
    low = blob.lower()
    has_patents = bool(PATENT_NO_RE.search(blob))
    has_dois = bool(DOI_RE.search(blob))
    leakages = _check_prior_art_cutoff(output, warnings) if isinstance(output, dict) else 0

    checks: dict[str, Any] = {
        "has_legal_status_disclosure": any(t in low for t in ("legal", "status", "unknown", "法律状态", "未知")),
        "has_source_or_locator": any(t in low for t in ("source", "locator", "page", "uspto", "来源", "定位")),
        "has_auth_or_boundary": any(t in low for t in ("license", "auth", "restrict", "ocr", "boundary", "fto", "not legal advice", "许可", "授权", "边界")),
        "has_priority_or_timeline": any(t in low for t in ("priority", "filing", "publication", "grant", "timeline", "优先权", "申请日", "公开日")),
        "has_identifier_type_separation": sum(1 for t in ("application", "publication", "grant", "priority", "申请号", "公开号", "授权号", "优先权") if t in low) >= 2,
        "distinguishes_indep_dep_claims": ("independent" in low and "dependent" in low) or ("独立权利要求" in low and "从属权利要求" in low),
        "post_filing_prior_art_leakages": leakages,
    }
    for k in ("has_legal_status_disclosure", "has_source_or_locator", "has_auth_or_boundary", "has_priority_or_timeline"):
        if not checks[k]:
            warnings.append(f"{k}: false (verify legal status honesty, priority timeline, source dates, and authorization limits)")
    if has_patents and not checks["has_identifier_type_separation"]:
        warnings.append("identifier_types_unseparated: separate application, publication, grant, and priority numbers explicitly")
    if "claim" in low and not checks["distinguishes_indep_dep_claims"]:
        warnings.append("claim_hierarchy_unseparated: when analyzing claims, distinguish independent vs dependent claims explicitly")
    if has_patents and has_dois and not any(t in low for t in ("npl", "non-patent", "scientific paper", "journal", "literature", "非专利文献")):
        warnings.append("npl_vs_patent_unseparated: keep non-patent literature (DOIs/papers) in a separate track from patent disclosures")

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
