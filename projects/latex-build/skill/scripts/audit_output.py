#!/usr/bin/env python3
"""Direct-output contract, LaTeX source/log & PDF auditor (stdlib-only, exit 1 on errors)."""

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
LABEL_RE = re.compile(r"\\label\{([^}]+)\}")
REF_RE = re.compile(r"\\(?:eq|page|auto|c|C)?ref\{([^}]+)\}")
CITE_RE = re.compile(r"\\(?:cite|citep|citet|parencite|textcite)(?:\[[^\]]*\])*\{([^}]+)\}")
BIB_KEY_RE = re.compile(r"@\w+\s*\{\s*([^,\s]+)\s*,")
BIBITEM_RE = re.compile(r"\\bibitem(?:\[[^\]]*\])?\{([^}]+)\}")
OVERFULL_RE = re.compile(r"Overfull \\[hv]box \([^\)]+\)")
LOG_ERR_RE = re.compile(r"^! .*|LaTeX Error:.*|Emergency stop\.|Undefined control sequence\.", re.MULTILINE)
UNDEF_REF_LOG_RE = re.compile(r"Reference `([^']+)' on page \d+ undefined|Citation `([^']+)' on page \d+ undefined")
RERUN_LOG_RE = re.compile(r"Rerun to get (?:cross-references|citations|the outlines) right|Label\(s\) may have changed", re.IGNORECASE)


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


def audit_tex_dir(tex_dir: Path, errors: list[str], warnings: list[str]) -> dict[str, Any]:
    if not tex_dir.is_dir():
        errors.append(f"tex-dir missing: {tex_dir}")
        return {}
    labels: list[str] = []
    refs: list[str] = []
    cites: list[str] = []
    bib_keys: list[str] = []
    tex_files = sorted(tex_dir.rglob("*.tex"))
    bib_files = sorted(tex_dir.rglob("*.bib"))
    for p in tex_files:
        txt = p.read_text(encoding="utf-8", errors="replace")
        # Strip line comments cleanly (ignoring escaped \%)
        clean = "\n".join(re.sub(r"(?<!\\)%.*$", "", line) for line in txt.splitlines())
        if PLACEHOLDER_RE.search(clean):
            errors.append(f"{p.relative_to(tex_dir)}: unresolved placeholder found in TeX source")
        labels.extend(LABEL_RE.findall(clean))
        refs.extend(REF_RE.findall(clean))
        cites.extend(k.strip() for grp in CITE_RE.findall(clean) for k in grp.split(",") if k.strip())
        bib_keys.extend(BIBITEM_RE.findall(clean))
    for p in bib_files:
        bib_keys.extend(BIB_KEY_RE.findall(p.read_text(encoding="utf-8", errors="replace")))
    missing_refs = sorted(set(refs) - set(labels))
    dup_labels = sorted({x for x in labels if labels.count(x) > 1})
    missing_cites = sorted(set(cites) - set(bib_keys)) if (bib_files or bib_keys) else []
    if dup_labels:
        errors.append(f"duplicate \\label definitions: {dup_labels[:10]}")
    if missing_refs:
        errors.append(f"undefined \\ref targets: {missing_refs[:10]}")
    if missing_cites:
        errors.append(f"undefined \\cite keys: {missing_cites[:10]}")
    return {
        "tex_files": len(tex_files),
        "bib_files": len(bib_files),
        "undefined_refs": len(missing_refs),
        "undefined_cites": len(missing_cites),
        "duplicate_labels": len(dup_labels),
    }


def audit_log(log_path: Path, errors: list[str], warnings: list[str]) -> dict[str, Any]:
    if not log_path.exists():
        errors.append(f"compile log missing: {log_path}")
        return {}
    txt = log_path.read_text(encoding="utf-8", errors="replace")
    fatal = [m.group(0).strip() for m in LOG_ERR_RE.finditer(txt)]
    undefs = [m.group(1) or m.group(2) for m in UNDEF_REF_LOG_RE.finditer(txt)]
    overfull = OVERFULL_RE.findall(txt)
    needs_rerun = bool(RERUN_LOG_RE.search(txt))
    if fatal:
        errors.append(f"fatal LaTeX log error(s): {fatal[:6]}")
    if undefs:
        errors.append(f"log reports undefined reference/citation(s): {sorted(set(undefs))[:8]}")
    if needs_rerun:
        warnings.append("log_requests_rerun: run an extra TeX pass so refs/citations converge")
    if overfull:
        warnings.append(f"overfull_boxes: {len(overfull)} overfull box warning(s) — check table/margin clipping ({overfull[:3]})")
    return {"log_errors": len(fatal), "log_undefs": len(undefs), "overfull_boxes": len(overfull), "needs_rerun": needs_rerun}


def audit(case_path: Path, output_path: Path, tex_dir: Path | None = None, log_path: Path | None = None, pdf_path: Path | None = None) -> dict[str, Any]:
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
    if PLACEHOLDER_RE.search(json.dumps(output, ensure_ascii=False)):
        errors.append("unresolved placeholder detected in result.json")

    metrics: dict[str, Any] = {}
    if tex_dir is not None:
        metrics.update(audit_tex_dir(tex_dir, errors, warnings))
    if log_path is not None:
        metrics.update(audit_log(log_path, errors, warnings))
    if pdf_path is not None:
        if not pdf_path.exists():
            errors.append(f"compiled PDF missing: {pdf_path}")
            metrics["pdf_verified"] = False
        else:
            raw = pdf_path.read_bytes()
            if not raw.startswith(b"%PDF-") or len(raw) < 200:
                errors.append(f"invalid or truncated PDF: {pdf_path}")
                metrics["pdf_verified"] = False
            else:
                metrics["pdf_verified"] = True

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
    parser.add_argument("--tex-dir", type=Path, default=None)
    parser.add_argument("--log", type=Path, default=None)
    parser.add_argument("--pdf", type=Path, default=None)
    args = parser.parse_args(argv)
    report = audit(args.case, args.output, args.tex_dir, args.log, args.pdf)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
