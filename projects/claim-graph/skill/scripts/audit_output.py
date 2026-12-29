#!/usr/bin/env python3
"""Warn-first direct-output contract & claim-graph advisory auditor (stdlib-only).

Hard-FAIL (exit 1) ONLY on provable contract errors:
- missing/unreadable output or invalid strict JSON (NaN/Infinity)
- case_id mismatch
- missing required output_contract keys or wrong declared JSON-Schema types/enums
- literal unresolved placeholders (TODO/TBD/FIXME/{{...}}/[插入])
All graph-structure, quote, conflict, and query-count checks emit warnings (exit 0)
so valid alternate output_contract schemas are never blocked.
"""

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
FAKE_PDF_PAGE_RE = re.compile(r"\bPDF\s*(?:page|p\.?)\s*\d+\b", re.IGNORECASE)


def _norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"').replace("\u2212", "-")).strip()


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


def _as_items(container: Any) -> list[dict[str, Any]]:
    if isinstance(container, list):
        return [x for x in container if isinstance(x, dict)]
    if isinstance(container, dict):
        out = []
        for k, v in container.items():
            if isinstance(v, dict):
                item = dict(v)
                item.setdefault("id", k)
                out.append(item)
        return out
    return []


def _load_source_paragraphs(materials: Path | None) -> dict[tuple[str, str], str]:
    lookup: dict[tuple[str, str], str] = {}
    if not materials or not materials.is_dir():
        return lookup
    for p in sorted(materials.rglob("*.json")):
        try:
            obj = json.loads(p.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue
        buckets = obj.get("sources") if isinstance(obj.get("sources"), list) else ([obj] if isinstance(obj.get("paragraphs"), list) else [])
        for s in buckets:
            if not isinstance(s, dict):
                continue
            sid = str(s.get("source_id") or s.get("id") or "")
            for para in s.get("paragraphs") or []:
                if isinstance(para, dict):
                    pid = str(para.get("paragraph_id") or para.get("id") or "")
                    txt = str(para.get("text") or para.get("content") or "")
                    if sid and pid and txt:
                        lookup[(sid, pid)] = _norm_ws(txt)
    return lookup


def _check_graph_advisory(output: dict[str, Any], materials: Path | None, warnings: list[str]) -> dict[str, Any]:
    graph = output.get("graph") if isinstance(output.get("graph"), dict) else output
    nodes = _as_items(graph.get("nodes") or graph.get("entities"))
    edges = _as_items(graph.get("edges") or graph.get("claims") or graph.get("relations"))
    links = _as_items(graph.get("links") or graph.get("alignments"))
    queries = output.get("queries") if output.get("queries") is not None else graph.get("queries")
    q_count = len(queries) if isinstance(queries, (list, dict)) else 0

    node_ids: set[str] = set()
    for n in nodes:
        for idk in ("id", "node_id", "entity_id"):
            if n.get(idk) is not None:
                node_ids.add(str(n[idk]))
    for lk in links:
        if lk.get("id") is not None:
            node_ids.add(str(lk["id"]))

    dangling = 0
    orphan_edges = 0
    quote_warnings = 0
    source_para = _load_source_paragraphs(materials)

    def check_evidence(ev: Any, label: str) -> bool:
        nonlocal quote_warnings
        if not isinstance(ev, dict):
            return False
        sid = ev.get("source_id")
        pid = ev.get("paragraph_id")
        quote = ev.get("quote")
        has_anchor = bool(sid or pid or ev.get("locator") or quote)
        if source_para and sid and pid and isinstance(quote, str) and quote.strip():
            key = (str(sid), str(pid))
            if key not in source_para:
                quote_warnings += 1
                warnings.append(f"{label}: anchor (source_id={sid!r}, paragraph_id={pid!r}) not found in materials JSON")
            elif _norm_ws(quote) not in source_para[key]:
                quote_warnings += 1
                warnings.append(f"{label}: quote differs from normalized text in ({sid!r}, {pid!r}): {quote[:60]!r}")
        return has_anchor

    for idx, n in enumerate(nodes[:200]):
        ev = n.get("evidence")
        if isinstance(ev, list):
            for j, e in enumerate(ev[:10]):
                check_evidence(e, f"nodes[{idx}].evidence[{j}]")
        elif isinstance(ev, dict):
            check_evidence(ev, f"nodes[{idx}].evidence")

    for idx, e in enumerate(edges[:300]):
        src = e.get("from") or e.get("source") or e.get("subject")
        dst = e.get("to") or e.get("target") or e.get("object")
        if node_ids:
            if src is not None and str(src) not in node_ids:
                dangling += 1
                warnings.append(f"edge[{idx}] ({e.get('id')}): endpoint {src!r} not in primary node ID set")
            if dst is not None and str(dst) not in node_ids:
                dangling += 1
                warnings.append(f"edge[{idx}] ({e.get('id')}): endpoint {dst!r} not in primary node ID set")
        ev = e.get("evidence")
        anchored = False
        if isinstance(ev, list) and ev:
            anchored = any(check_evidence(x, f"edge[{idx}].evidence[{j}]") for j, x in enumerate(ev[:10]))
        elif isinstance(ev, dict):
            anchored = check_evidence(ev, f"edge[{idx}].evidence")
        elif e.get("source_id") or e.get("locator") or e.get("quote"):
            anchored = True
        if not anchored:
            orphan_edges += 1
            warnings.append(f"edge[{idx}] ({e.get('id')}): relation/claim lacks explicit evidence anchor")

    polarity_map: dict[tuple[str, str], set[str]] = {}
    flagged_pairs: set[tuple[str, str]] = set()
    for e in edges:
        src = str(e.get("from") or e.get("source") or e.get("subject") or "")
        dst = str(e.get("to") or e.get("target") or e.get("object") or "")
        pol = str(e.get("polarity") or "").lower()
        pred = str(e.get("predicate") or e.get("relation") or "").lower()
        if src and dst:
            if pol in {"positive", "supports", "true", "affirmative"}:
                polarity_map.setdefault((src, dst), set()).add("pos")
            elif pol in {"negative", "contradicts", "refutes", "false"}:
                polarity_map.setdefault((src, dst), set()).add("neg")
            if pol == "conflict" or "conflict" in pred or e.get("conflict") is True:
                flagged_pairs.add((src, dst))
    for pair, pols in polarity_map.items():
        if pols == {"pos", "neg"} and pair not in flagged_pairs:
            warnings.append(f"potential_unflagged_contradiction: {pair} has both positive and negative polarity without conflict flag")

    if nodes and q_count < 3:
        warnings.append(f"fewer_than_3_queries: detected {q_count} executed query entry/entries (rubric asks for >= 3)")

    blob = json.dumps(output, ensure_ascii=False)
    if FAKE_PDF_PAGE_RE.search(blob) and source_para:
        warnings.append("pdf_page_label_check: verify JATS paragraph_id values are NOT mislabeled as original PDF page numbers")

    return {
        "node_count": len(nodes),
        "edge_count": len(edges),
        "link_count": len(links),
        "query_count": q_count,
        "dangling_warnings": dangling,
        "orphan_edges": orphan_edges,
        "quote_warnings": quote_warnings,
        "source_paragraphs_indexed": len(source_para),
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
    if PLACEHOLDER_RE.search(json.dumps(output, ensure_ascii=False)):
        errors.append("unresolved placeholder detected in output JSON")

    metrics = _check_graph_advisory(output, materials, warnings) if isinstance(output, dict) else {}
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
