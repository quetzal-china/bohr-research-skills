#!/usr/bin/env python3
"""Warn-first direct-output contract and novelty-assessment auditor (stdlib-first, optional PyMuPDF)."""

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
PLACEHOLDER_RE = re.compile(r"\b(?:TODO|TBD|FIXME|XXX|PLACEHOLDER)\b|\{\{[^}]+\}\}|\[(?:插入|待补|TBD|TODO)\]", re.IGNORECASE)
OVERCLAIM_RE = re.compile(
    r"\b(?:nobody has ever studied|first in the world|globally novel|proven novel|100% novel|complete global coverage|"
    r"no prior work exists|unprecedented globally|has never been attempted|we conducted the experiment|our experimental results confirm)\b|"
    r"(?:全球首创|尚无人研究过|已证明全球新颖|实验已完成验证|实验已证实|填补国际空白)",
    re.IGNORECASE,
)


def _import_pymupdf():
    try:
        import pymupdf  # type: ignore
        return pymupdf
    except ImportError:
        import fitz  # type: ignore
        return fitz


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


def _norm_doi(doi: str) -> str:
    return doi.lower().rstrip(".,;:)]}>")


def _collect_material_text(materials: Path | None) -> str:
    if not materials or not materials.exists():
        return ""
    chunks: list[str] = []
    paths = [materials] if materials.is_file() else sorted(p for p in materials.rglob("*") if p.is_file())
    for p in paths:
        ext = p.suffix.lower()
        if ext in {".md", ".txt", ".json", ".csv", ".tsv", ".yaml", ".yml", ".bib"}:
            try:
                chunks.append(p.read_text(encoding="utf-8", errors="replace"))
            except Exception:
                continue
        elif ext == ".pdf":
            try:
                fitz = _import_pymupdf()

                with fitz.open(str(p)) as doc:
                    if not doc.is_encrypted:
                        chunks.append("\n".join((doc[i].get_text("text") or "") for i in range(min(len(doc), 25))))
            except Exception:
                continue
    return "\n".join(chunks)


def _check_domain_novelty(output: dict[str, Any], materials: Path | None, errors: list[str], warnings: list[str]) -> dict[str, Any]:
    blob = json.dumps(output, ensure_ascii=False)
    if PLACEHOLDER_RE.search(blob):
        errors.append("unresolved placeholder detected in output JSON")

    overclaims = sorted({m.group(0) for m in OVERCLAIM_RE.finditer(blob)})
    if overclaims:
        warnings.append(f"global_novelty_overclaim_warning: {overclaims[:6]} — restrict claims strictly to supplied corpus")

    unverified_dois: list[str] = []
    mat_text = _collect_material_text(materials)
    if mat_text:
        mat_dois = {_norm_doi(d) for d in DOI_RE.findall(mat_text)}
        out_dois = sorted({_norm_doi(d) for d in DOI_RE.findall(blob)})
        unverified_dois = [d for d in out_dois if d not in mat_dois]
        if unverified_dois:
            warnings.append(f"dois_not_verbatim_in_materials: {unverified_dois[:8]} — verify against source PDFs/records")

    low = blob.lower()
    checks = {
        "has_falsifiable_hypothesis": any(t in low for t in ("falsif", "hypothes", "testable", "disprov", "threshold", "证伪", "假设")),
        "has_baseline_completeness": any(t in low for t in ("baseline", "comparator", "control", "sota", "ablation", "基线", "对照")),
        "has_steelman_or_closest_prior": any(t in low for t in ("closest", "steelman", "strongest prior", "incremental", "prior_in_scope", "最近先例", "增量")),
        "has_prior_art_matrix_signal": any(t in low for t in ("matrix", "prior", "overlap", "comparison", "矩阵", "先例", "比较")),
        "has_feasibility_signal": any(t in low for t in ("feasib", "constraint", "pilot", "trigger", "assumption", "go/no-go", "可行性", "约束", "小试")),
        "has_uncertainty_or_boundary_signal": any(t in low for t in ("uncertaint", "conflict", "gap", "bound", "limit", "missing", "flip", "不确定", "冲突", "缺口", "边界")),
        "has_protocol_and_search_log": any(t in low for t in ("protocol", "inclusion", "exclusion", "search_log", "screen", "query", "纳排", "检索")),
        "has_locator_or_quote_traceability": any(t in low for t in ("locator", "quote", "excerpt", "page", "p.", "section", "摘录", "原文", "定位")),
    }
    for name, ok in checks.items():
        if not ok:
            warnings.append(f"{name}: false — verify rubric pillar coverage")

    if mat_text:
        mat_doi_list = [_norm_doi(d) for d in DOI_RE.findall(mat_text)]
        if len(mat_doi_list) > len(set(mat_doi_list)) and not any(
            t in low for t in ("dedup", "canonical", "duplicate", "preprint", "version", "merge", "去重", "归并", "同源")
        ):
            warnings.append("dedup_accounting_missing_warning: repeated DOI(s) in materials without explicit deduplication/version accounting")

    return {"overclaim_count": len(overclaims), "unverified_doi_count": len(unverified_dois), **checks}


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
    metrics = _check_domain_novelty(output, materials, errors, warnings) if isinstance(output, dict) else {}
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
