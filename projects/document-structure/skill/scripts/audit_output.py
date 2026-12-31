#!/usr/bin/env python3
"""Warn-first direct-output contract, page/section/table/caption/equation/chrome-leakage auditor for document-structure (Lesson #13)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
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
CAPTION_RE = re.compile(r"\b((?:Table|Tab\.|Fig(?:ure)?\.?)\s*\d+[A-Za-z]?)\b", re.IGNORECASE)
CONTINUED_TABLE_RE = re.compile(r"\b(?:Table|Tab\.)\s*\d+[A-Za-z]?\s*(?:\(?\s*cont(?:inued|\.)\s*\)?)", re.IGNORECASE)
EQ_NUM_RE = re.compile(r"(?m)(?:^|\s)\((\d{1,3})\)\s*$")
GARBLED_RE = re.compile(r"\ufffd|\(cid:\d+\)|[\uE000-\uF8FF]")
ABSTRACT_RE = re.compile(r"(?m)^\s*(?:abstract|摘\s*要)\b", re.IGNORECASE)
REFERENCES_RE = re.compile(r"(?m)^\s*(?:references|bibliography|参考文献)\b", re.IGNORECASE)


def _import_pymupdf():
    try:
        import pymupdf  # type: ignore
        return pymupdf
    except ImportError:
        import fitz  # type: ignore
        return fitz


def _caption_variants(cap: str) -> list[str]:
    low = re.sub(r"\s+", " ", cap).strip().lower()
    m = re.match(r"^(fig\.?|figure|tab\.?|table)\s*(\d+[a-z]?)$", low)
    if not m:
        return [low]
    kind, num = m.group(1), m.group(2)
    if kind.startswith("fig"):
        return [f"fig. {num}", f"fig {num}", f"figure {num}"]
    return [f"tab. {num}", f"tab {num}", f"table {num}"]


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
    extra: dict[str, Any] = {
        "section_order_regressions": 0,
        "empty_tables": 0,
        "garbled_tokens_in_output": 0,
        "running_chrome_leakage": 0,
    }
    blob_low = blob.lower()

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

    # 3. Unflagged garbled encoding check (\ufffd / (cid:XX) / PUA glyphs)
    garbles = GARBLED_RE.findall(blob)
    if garbles:
        extra["garbled_tokens_in_output"] = len(garbles)
        if not any(tok in blob_low for tok in ("garbled", "unreadable", "mojibake", "scanned", "encoding", "乱码")):
            warnings.append(f"unflagged_garbled_encoding: {len(garbles)} garbled/CID/PUA token(s) in output without explicit garbled/unreadable disclosure")

    # 4. PDF page-count, caption, equation-number, front/back-matter & running-chrome cross-check
    if materials and materials.is_dir():
        pdf_pages_total = 0
        src_captions: set[str] = set()
        src_eqs: set[str] = set()
        has_src_abstract = False
        has_src_refs = False
        has_continued_tables = False
        scanned_like_pages = 0
        chrome_counts: Counter[str] = Counter()
        for pdf_p in sorted(materials.rglob("*.pdf")):
            try:
                fitz = _import_pymupdf()
                with fitz.open(str(pdf_p)) as doc:
                    pdf_pages_total += len(doc)
                    for pg in doc:
                        ph = float(pg.rect.height)
                        txt = pg.get_text("text") or ""
                        if len(txt.strip()) < 40 and len(pg.get_images()) > 0:
                            scanned_like_pages += 1
                        if ABSTRACT_RE.search(txt):
                            has_src_abstract = True
                        if REFERENCES_RE.search(txt):
                            has_src_refs = True
                        if CONTINUED_TABLE_RE.search(txt):
                            has_continued_tables = True
                        for m in CAPTION_RE.finditer(txt):
                            src_captions.add(re.sub(r"\s+", " ", m.group(1)).strip())
                        src_eqs.update(EQ_NUM_RE.findall(txt))
                        for b in (pg.get_text("blocks") or []):
                            if len(b) >= 5 and isinstance(b[4], str) and b[4].strip() and ph > 0:
                                y0, y1, line = float(b[1]), float(b[3]), b[4].strip().splitlines()[0].strip()
                                if len(line) >= 12 and (y1 <= 0.08 * ph or y0 >= 0.92 * ph):
                                    chrome_counts[line] += 1
            except Exception:
                continue

        if pdf_pages_total > 0:
            extra["material_pdf_pages"] = pdf_pages_total
            out_pages = output.get("page_count") or (len(output["pages"]) if isinstance(output.get("pages"), list) else None)
            if isinstance(out_pages, int) and out_pages != pdf_pages_total:
                warnings.append(f"page_count_mismatch: output reports {out_pages} page(s) vs material PDF {pdf_pages_total} page(s)")
        if src_captions:
            missing_caps = sorted(
                c for c in src_captions if not any(v in blob_low for v in _caption_variants(c))
            )
            extra["source_captions"] = len(src_captions)
            extra["missing_captions"] = len(missing_caps)
            if missing_caps:
                warnings.append(f"missing_pdf_captions: {missing_caps[:8]} found in PDF but not referenced in output")
        if src_eqs:
            missing_eqs = sorted(
                (
                    e
                    for e in src_eqs
                    if not any(
                        tok in blob_low
                        for tok in (f"({e})", f"eq. {e}", f"eq.{e}", f"eq {e}", f"equation {e}", f"equation ({e})")
                    )
                ),
                key=lambda x: int(x),
            )
            extra["source_equations"] = len(src_eqs)
            extra["missing_equations"] = len(missing_eqs)
            if missing_eqs:
                warnings.append(f"missing_equation_numbers: {['(' + e + ')' for e in missing_eqs[:8]]} found in PDF but not referenced in output")
        if has_src_abstract and not any(t in blob_low for t in ("abstract", "摘要")):
            warnings.append("missing_front_matter: PDF contains Abstract but output has no abstract section/field")
        if has_src_refs and not any(t in blob_low for t in ("reference", "bibliography", "参考文献")):
            warnings.append("missing_back_matter: PDF contains References but output has no references section/field")
        if has_continued_tables and not any(t in blob_low for t in ("continu", "cont.", "续表", "split_table")):
            warnings.append("unlinked_continued_table: PDF has continued table cue(s) but output has no continuation linkage")
        if scanned_like_pages > 0 and not any(t in blob_low for t in ("scan", "ocr", "unreadable", "low_text", "no_text_layer", "扫描", "无文字层")):
            warnings.append(f"unflagged_scanned_pages: {scanned_like_pages} low-text/image page(s) in PDF not explicitly disclosed")

        repeating_chrome = [ln for ln, cnt in chrome_counts.items() if cnt >= 3]
        if repeating_chrome:
            body_chunks: list[str] = []
            for bk in ("blocks", "paragraphs", "body", "sections"):
                arr = output.get(bk)
                if isinstance(arr, list):
                    for it in arr:
                        if isinstance(it, dict) and str(it.get("type") or it.get("role") or "").lower() not in {"header", "footer", "chrome", "running_matter", "folio"}:
                            body_chunks.append(str(it.get("text") or it.get("content") or ""))
            pages_arr = output.get("pages")
            if isinstance(pages_arr, list):
                for pg_obj in pages_arr:
                    if isinstance(pg_obj, dict):
                        for bk in ("blocks", "paragraphs", "body"):
                            arr = pg_obj.get(bk)
                            if isinstance(arr, list):
                                for it in arr:
                                    if isinstance(it, dict) and str(it.get("type") or it.get("role") or "").lower() not in {"header", "footer", "chrome", "running_matter", "folio"}:
                                        body_chunks.append(str(it.get("text") or it.get("content") or ""))
            body_blob = "\n".join(body_chunks)
            leaked = [ln for ln in repeating_chrome if ln in body_blob]
            if leaked:
                extra["running_chrome_leakage"] = len(leaked)
                warnings.append(f"running_chrome_leakage_in_body: repeating header/footer {leaked[:3]} leaked into body blocks")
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
