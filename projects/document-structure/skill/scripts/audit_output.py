#!/usr/bin/env python3
"""Warn-first direct-output contract, page/section/table/caption coverage auditor for document-structure."""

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
CAPTION_RE = re.compile(r"\b((?:Table|Fig(?:ure)?\.?)\s*\d+[A-Za-z]?)\b", re.IGNORECASE)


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


def _audit_structure_soft(output: dict[str, Any], materials: Path | None, blob: str, warnings: list[str]) -> dict[str, Any]:
    extra: dict[str, Any] = {"section_order_regressions": 0, "empty_tables": 0}
    # 1. Section page-order monotonicity check
    for sk in ("sections", "headings", "blocks", "outline"):
        items = output.get(sk)
        if not isinstance(items, list):
            continue
        pages = [it.get("page") for it in items if isinstance(it, dict) and isinstance(it.get("page"), int)]
        regressions = sum(1 for i in range(1, len(pages)) if pages[i] < pages[i - 1])
        if regressions:
            extra["section_order_regressions"] += regressions
            warnings.append(f"output.{sk}: {regressions} page-order regression(s) detected (check reading order)")

    # 2. Table row completeness check
    tables = output.get("tables")
    if isinstance(tables, list):
        extra["tables_reported"] = len(tables)
        for idx, tbl in enumerate(tables):
            if isinstance(tbl, dict):
                rows = tbl["rows"] if "rows" in tbl else tbl.get("data")
                if isinstance(rows, list) and len(rows) == 0:
                    extra["empty_tables"] += 1
                    warnings.append(f"output.tables[{idx}]: table entry has 0 rows")

    # 3. PDF page-count & caption-coverage cross-check against materials
    if materials and materials.is_dir():
        pdf_pages_total = 0
        src_captions: set[str] = set()
        for pdf_p in sorted(materials.rglob("*.pdf")):
            try:
                import fitz  # type: ignore
                with fitz.open(str(pdf_p)) as doc:
                    pdf_pages_total += len(doc)
                    for pg in doc:
                        txt = pg.get_text("text") or ""
                        for m in CAPTION_RE.finditer(txt):
                            src_captions.add(re.sub(r"\s+", " ", m.group(1)).strip())
            except Exception:
                continue
        if pdf_pages_total > 0:
            extra["material_pdf_pages"] = pdf_pages_total
            out_pages = output.get("page_count") or (len(output["pages"]) if isinstance(output.get("pages"), list) else None)
            if isinstance(out_pages, int) and out_pages != pdf_pages_total:
                warnings.append(f"page_count_mismatch: output reports {out_pages} page(s) vs material PDF {pdf_pages_total} page(s)")
        if src_captions:
            blob_low = blob.lower()
            missing_caps = sorted(c for c in src_captions if c.lower() not in blob_low)
            extra["source_captions"] = len(src_captions)
            extra["missing_captions"] = len(missing_caps)
            if missing_caps:
                warnings.append(f"missing_pdf_captions: {missing_caps[:8]} found in PDF but not referenced in output")
    return extra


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
        "has_page_or_block_anchor": any(t in low for t in ("page", "bbox", "block", "locator", "页", "区块")),
        "has_structure_signal": any(t in low for t in ("section", "heading", "table", "column", "order", "章节", "表格", "栏")),
        "has_uncertainty_or_gap": any(t in low for t in ("uncertaint", "scan", "garbled", "missing", "unreadable", "limit", "扫描", "乱码", "缺失")),
    }
    for k, ok in checks.items():
        if not ok:
            warnings.append(f"{k}: false (verify page/block anchors, structure, and unreadable-span reporting)")

    soft_metrics = _audit_structure_soft(output, materials, blob, warnings) if isinstance(output, dict) else {}
    return {
        "status": "pass" if not errors else "fail",
        "case_id": case.get("case_id"),
        "output": str(output_path),
        "errors": errors,
        "warnings": warnings,
        "metrics": {**checks, **soft_metrics},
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
