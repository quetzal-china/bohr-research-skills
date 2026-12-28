#!/usr/bin/env python3
"""Direct-output contract, PPTX narrative/notes/overflow & PDF auditor (stdlib-only)."""

from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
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
PLACEHOLDER_RE = re.compile(r"\b(?:TODO|TBD|FIXME|XXX|PLACEHOLDER)\b|\[\[[^\]]+\]\]|\{\{[^}]+\}\}|\[(?:插入|待补|TBD|TODO)\]", re.IGNORECASE)
NS = {
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
}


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


def audit(case_path: Path, output_path: Path, pptx_path: Path | None = None, pdf_path: Path | None = None, budget_seconds: int | None = None) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    metrics: dict[str, Any] = {"slides": 0, "notes_slides": 0, "off_canvas_shapes": 0, "dense_slides": 0, "pdf_verified": False}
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
    if PLACEHOLDER_RE.search(json.dumps(output, ensure_ascii=False)):
        errors.append("unresolved placeholder or [[marker]] detected in result.json")

    if budget_seconds is not None and isinstance(output.get("pages") or output.get("slides"), list):
        pages = output.get("pages") or output.get("slides")
        secs = [p.get("seconds") for p in pages if isinstance(p, dict) and isinstance(p.get("seconds"), (int, float))]
        if secs and abs(sum(secs) - budget_seconds) > 1e-6:
            errors.append(f"time budget mismatch: slide seconds sum to {sum(secs)}, expected {budget_seconds}")

    if pptx_path is not None:
        if not pptx_path.exists():
            errors.append(f"pptx file missing: {pptx_path}")
        else:
            try:
                with zipfile.ZipFile(pptx_path) as zf:
                    names = set(zf.namelist())
                    pres = ET.fromstring(zf.read("ppt/presentation.xml"))
                    sz = pres.find(".//p:sldSz", NS)
                    cx_max = int(sz.attrib.get("cx", 0)) if sz is not None else 0
                    cy_max = int(sz.attrib.get("cy", 0)) if sz is not None else 0
                    slides = sorted(n for n in names if n.startswith("ppt/slides/slide") and n.endswith(".xml"))
                    notes = sorted(n for n in names if n.startswith("ppt/notesSlides/notesSlide") and n.endswith(".xml"))
                    metrics["slides"] = len(slides)
                    metrics["notes_slides"] = len(notes)
                    if not slides:
                        errors.append("pptx contains zero slides")
                    if slides and len(notes) < len(slides):
                        warnings.append(f"missing_speaker_notes: {len(notes)} notes slide(s) for {len(slides)} content slide(s)")
                    for sname in slides:
                        root = ET.fromstring(zf.read(sname))
                        joined = " ".join(el.text for el in root.iter() if el.tag.endswith("}t") and el.text)
                        if PLACEHOLDER_RE.search(joined):
                            errors.append(f"{sname}: unresolved placeholder text found")
                        if len(joined) > 1100:
                            metrics["dense_slides"] += 1
                            warnings.append(f"{sname}: high text density ({len(joined)} chars) — avoid pasting paper paragraphs")
                        if cx_max > 0 and cy_max > 0:
                            for sp in root.findall(".//p:sp", NS):
                                xfrm = sp.find(".//a:xfrm", NS)
                                if xfrm is None:
                                    continue
                                off, ext = xfrm.find("a:off", NS), xfrm.find("a:ext", NS)
                                if off is None or ext is None:
                                    continue
                                x, y = int(off.attrib.get("x", 0)), int(off.attrib.get("y", 0))
                                w, h = int(ext.attrib.get("cx", 0)), int(ext.attrib.get("cy", 0))
                                if x < -cx_max * 0.01 or y < -cy_max * 0.01 or x + w > cx_max * 1.02 or y + h > cy_max * 1.02:
                                    metrics["off_canvas_shapes"] += 1
                                    warnings.append(f"{sname}: shape extends outside slide canvas")
            except Exception as exc:
                errors.append(f"corrupt pptx archive {pptx_path}: {exc}")

    if pdf_path is not None:
        if not pdf_path.exists():
            errors.append(f"preview PDF missing: {pdf_path}")
        else:
            raw = pdf_path.read_bytes()
            if not raw.startswith(b"%PDF-") or len(raw) < 200:
                errors.append(f"invalid or truncated preview PDF: {pdf_path}")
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
    parser.add_argument("--pptx", type=Path, default=None)
    parser.add_argument("--pdf", type=Path, default=None)
    parser.add_argument("--budget-seconds", type=int, default=None)
    args = parser.parse_args(argv)
    report = audit(args.case, args.output, args.pptx, args.pdf, args.budget_seconds)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
