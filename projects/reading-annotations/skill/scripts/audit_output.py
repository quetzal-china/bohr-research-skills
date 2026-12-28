#!/usr/bin/env python3
"""Warn-first direct-output contract, quote-to-page/span & cross-paper concept auditor for reading-annotations."""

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


def _walk_dicts(obj: Any, path: str = "output"):
    if isinstance(obj, dict):
        yield path, obj
        for k, v in obj.items():
            yield from _walk_dicts(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _walk_dicts(v, f"{path}[{i}]")


def _load_material_corpus(materials: Path) -> tuple[str, dict[str, list[str]]]:
    """Return (normalized full corpus, filename -> per-page normalized strings)."""
    full_parts: list[str] = []
    page_map: dict[str, list[str]] = {}
    for p in sorted(materials.rglob("*")):
        if not p.is_file() or p.name in {"case.json", "task.md"}:
            continue
        ext = p.suffix.lower()
        if ext in {".txt", ".md", ".csv", ".tsv", ".json", ".yaml", ".yml", ".bib"}:
            txt = p.read_text(encoding="utf-8-sig", errors="ignore")
            norm = re.sub(r"\s+", " ", txt).lower()
            full_parts.append(norm)
            page_map[p.name] = [norm]
        elif ext == ".pdf":
            try:
                import fitz  # type: ignore
                with fitz.open(str(p)) as doc:
                    pages = [re.sub(r"\s+", " ", pg.get_text("text") or "").lower() for pg in doc]
                    page_map[p.name] = pages
                    full_parts.extend(pages)
            except Exception:
                pass
    return "\n".join(full_parts), page_map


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
        "has_locator_or_page": any(t in low for t in ("locator", "page", "anchor", "path", "定位", "页")),
        "has_version_or_hash": any(t in low for t in ("sha256", "hash", "version", "alias", "版本", "哈希")),
        "has_recovery_or_gap": any(t in low for t in ("recover", "missing", "skip", "conflict", "uncertaint", "恢复", "缺失", "冲突")),
        "has_concept_or_link": any(t in low for t in ("concept", "tag", "topic", "link", "cluster", "cross", "主题", "关联", "概念")),
        "quotes_checked": 0,
        "quotes_verified": 0,
        "quotes_unmatched": 0,
    }
    for k in ("has_locator_or_page", "has_version_or_hash", "has_recovery_or_gap"):
        if not checks[k]:
            warnings.append(f"{k}: false (review whether task requires this element)")

    if materials and materials.is_dir():
        real_files = [p.name for p in sorted(materials.rglob("*")) if p.is_file() and p.name not in {"case.json", "task.md"}]
        unref = [n for n in real_files if n not in blob]
        if unref:
            warnings.append(f"unreferenced_material_files: {unref[:10]} (confirm every file in library was accounted for)")

        # Quote-to-page/span verifier (soft WARN; skip PDF corpus load if output contains no quotes)
        has_any_quote = any(
            isinstance(d.get("quote") or d.get("verbatim") or d.get("excerpt"), str)
            and len((d.get("quote") or d.get("verbatim") or d.get("excerpt")).strip()) >= 12
            for _, d in _walk_dicts(output)
        )
        corpus_norm, page_map = _load_material_corpus(materials) if has_any_quote else ("", {})
        if corpus_norm:
            for path, d in _walk_dicts(output):
                quote = d.get("quote") or d.get("verbatim") or d.get("excerpt")
                if not isinstance(quote, str) or len(quote.strip()) < 12:
                    continue
                checks["quotes_checked"] += 1
                q_norm = re.sub(r"\s+", " ", quote.strip()).lower()
                # Check specific file + page if provided
                f_ref = str(d.get("file") or d.get("source") or d.get("path") or "")
                pg_ref = d.get("page")
                matched = False
                if f_ref and Path(f_ref).name in page_map:
                    pages = page_map[Path(f_ref).name]
                    if isinstance(pg_ref, int) and 1 <= pg_ref <= len(pages):
                        if q_norm in pages[pg_ref - 1]:
                            matched = True
                        elif any(q_norm in ptxt for ptxt in pages):
                            matched = True
                            warnings.append(f"{path}: quote found in {Path(f_ref).name} but NOT on cited page {pg_ref}")
                    elif any(q_norm in ptxt for ptxt in pages):
                        matched = True
                if not matched and q_norm in corpus_norm:
                    matched = True
                if matched:
                    checks["quotes_verified"] += 1
                else:
                    checks["quotes_unmatched"] += 1
                    warnings.append(f"{path}: quote not matched verbatim in readable corpus ({quote[:60]!r})")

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
