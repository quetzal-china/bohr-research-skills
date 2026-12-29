#!/usr/bin/env python3
"""Direct-input inspector for formula-reading cases (stdlib-only, XML-safe)."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

EQ_RE = re.compile(r"\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]|\\begin\{(?:equation|align|gather)\*?\}[\s\S]+?\\end\{(?:equation|align|gather)\*?\}")


def _sha256_16(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def _local(tag: str) -> str:
    return tag.split("}")[-1]


def inspect_xml(path: Path) -> dict[str, Any]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    info: dict[str, Any] = {
        "kind": "xml",
        "bytes": path.stat().st_size,
        "sha256_16": _sha256_16(path),
    }
    if "<!ENTITY" in raw:
        info["xml_blocked"] = "Contains XML ENTITY declaration; blocked for safety"
        return info
    try:
        root = ET.fromstring(raw)
    except Exception as exc:
        info["xml_error"] = str(exc)
        return info
    formula_ids: list[str] = []
    math_count = 0
    disp_count = 0
    inline_count = 0
    symbols: list[str] = []
    complex_layouts: list[str] = []
    for el in root.iter():
        t = _local(el.tag)
        if t == "disp-formula":
            disp_count += 1
            if el.attrib.get("id"):
                formula_ids.append(el.attrib["id"])
        elif t == "inline-formula":
            inline_count += 1
            if el.attrib.get("id"):
                formula_ids.append(el.attrib["id"])
        elif t == "math":
            math_count += 1
            if el.attrib.get("id") and el.attrib["id"] not in formula_ids:
                formula_ids.append(el.attrib["id"])
        elif t == "mi" and el.text and el.text.strip():
            sym = el.text.strip()
            if sym not in symbols and len(symbols) < 40:
                symbols.append(sym)
        elif t in {"mtable", "matrix", "piecewise"} and t not in complex_layouts:
            complex_layouts.append(t)
    info.update({
        "root_tag": _local(root.tag),
        "math_nodes": math_count,
        "disp_formulas": disp_count,
        "inline_formulas": inline_count,
        "formula_ids": sorted(set(formula_ids)),
        "sample_symbols": symbols[:25],
        "complex_layouts": complex_layouts,
    })
    return info


def inspect_dir(root: Path) -> dict[str, Any]:
    if not root.exists():
        raise FileNotFoundError(f"Input path does not exist: {root}")
    files_out: list[dict[str, Any]] = []
    warnings: list[str] = []
    case_summary: dict[str, Any] | None = None
    total_math = 0
    total_latex_eqs = 0
    xml_id_sets: dict[str, set[str]] = {}

    items = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
    base = root.parent if root.is_file() else root
    for p in items:
        if any(part in {"__pycache__", ".git"} for part in p.parts) or p.suffix.lower() in {".pyc", ".pyo"}:
            continue
        rel = p.relative_to(base).as_posix()
        ext = p.suffix.lower()
        if ext == ".xml":
            detail = inspect_xml(p)
            total_math += detail.get("math_nodes", 0)
            if detail.get("formula_ids"):
                xml_id_sets[rel] = set(detail["formula_ids"])
            if detail.get("complex_layouts"):
                warnings.append(f"{rel}: complex layout tags {detail['complex_layouts']} require careful structural transcription")
        elif ext in {".json", ".md", ".txt", ".tex", ".yaml", ".yml"}:
            txt = p.read_text(encoding="utf-8", errors="replace")
            latex_hits = len(EQ_RE.findall(txt))
            total_latex_eqs += latex_hits
            detail = {
                "kind": "json" if ext == ".json" else "text",
                "bytes": p.stat().st_size,
                "sha256_16": _sha256_16(p),
                "chars": len(txt),
                "latex_display_eq_count": latex_hits,
            }
            if ext == ".json":
                try:
                    obj = json.loads(txt)
                    if isinstance(obj, dict):
                        detail["top_keys"] = sorted(obj.keys())[:30]
                        if p.name == "case.json" and "case_id" in obj:
                            oc = obj.get("output_contract")
                            case_summary = {
                                "path": rel,
                                "case_id": obj.get("case_id"),
                                "output_contract_keys": (
                                    sorted(oc.keys()) if isinstance(oc, dict) else list(oc) if isinstance(oc, list) else type(oc).__name__
                                ),
                            }
                except Exception as exc:
                    detail["json_error"] = str(exc)
        else:
            detail = {"kind": "binary_or_other", "bytes": p.stat().st_size, "sha256_16": _sha256_16(p)}
        detail["path"] = rel
        files_out.append(detail)

    # Detect publisher-source.xml vs derived source-formulas.xml overlap
    xml_names = sorted(xml_id_sets.keys())
    if len(xml_names) >= 2:
        shared_ids = sorted(set.intersection(*(xml_id_sets[n] for n in xml_names)))
        if shared_ids:
            warnings.append(
                f"overlapping_formula_ids_across_xml: {len(shared_ids)} ID(s) shared across {xml_names} ({shared_ids[:8]}); cross-link and count each formula once"
            )

    branch = "has_mathml_xml" if total_math > 0 else ("has_latex_equations" if total_latex_eqs > 0 else "no_formula_representation_detected")
    if branch == "no_formula_representation_detected":
        warnings.append(
            "missing_formula_branch: no MathML <math> nodes or LaTeX display equations found — report partial or insufficient_evidence; do NOT infer hidden formulas or fill unknowns with 0"
        )

    return {
        "input_root": str(root),
        "branch": branch,
        "summary": {
            "total_files": len(files_out),
            "xml_files": [f["path"] for f in files_out if f["kind"] == "xml"],
            "total_math_nodes": total_math,
            "total_latex_display_eqs": total_latex_eqs,
        },
        "case": case_summary,
        "warnings": warnings,
        "files": files_out,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_dir", type=Path, help="Input directory (e.g. /input) or single XML file")
    parser.add_argument("--out", type=Path, help="Optional JSON output path")
    args = parser.parse_args(argv)
    try:
        report = inspect_dir(args.input_dir)
    except Exception as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1
    rendered = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered + "\n", encoding="utf-8")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
