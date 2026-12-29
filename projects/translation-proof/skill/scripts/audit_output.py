#!/usr/bin/env python3
"""Warn-first direct-output contract, bilingual glossary consistency & numeric/sign/precision/acronym/hedging fidelity auditor (stdlib-only)."""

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
BOUND_RE = re.compile(r"([<>≤≥]=?)\s*(\d+(?:\.\d+)?\s*%?)")
UNIT_NUM_RE = re.compile(r"(\d+(?:\.\d+)?(?:e[-+]?\d+)?)\s*(μm|µm|um|mm|cm|nm|mV|V|ppm|ppb|%|mg|mL|kPa|MPa|K|°C)", re.IGNORECASE)
PM_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:±|\+/-)\s*(\d+(?:\.\d+)?)")
PVAL_RE = re.compile(r"\bp\s*([=<>≤≥]=?)\s*(0?\.\d+(?:e[-+]?\d+)?|\d+(?:\.\d+)?e-\d+)", re.IGNORECASE)
INTERVAL_RE = re.compile(r"\[\s*([-+]?\d+(?:\.\d+)?)\s*[,，]\s*([-+]?\d+(?:\.\d+)?)\s*\]")
XREF_RE = re.compile(r"\b(?:Fig(?:ure)?\.?|Table|Eq(?:uation)?\.?)\s*\(?(\d+[A-Za-z]?)\)?", re.IGNORECASE)
CITE_NUM_RE = re.compile(r"\[(\d+(?:\s*[-–,]\s*\d+)*)\]")
SIGNED_NEG_RE = re.compile(r"(?<![A-Za-z0-9.\-])[-−](\d+(?:\.\d+)?)")
LONG_DEC_RE = re.compile(r"(?<![A-Za-z0-9.])(\d+\.\d{2,})(?![A-Za-z0-9.])")
ACRONYM_RE = re.compile(r"\b([A-Z]{2,8})\b")
ACRONYM_STOPWORDS = {
    "IN", "OF", "TO", "OR", "AS", "BY", "AN", "IS", "AT", "ON", "NO", "WE", "IT", "IF",
    "BE", "DO", "SO", "UP", "GO", "US", "UK", "EU", "VS", "ET", "AL", "EQ", "ID", "CI",
    "SD", "SE", "II", "III", "IV", "VI", "VII", "VIII", "IX", "XI", "AM", "PM",
}
SRC_HEDGE_RE = re.compile(r"\b(?:may|might|could|suggests?|appears?\s+to|associated\s+with|not\s+significant)\b", re.IGNORECASE)
TGT_OVERCLAIM_RE = re.compile(r"证明|证实|必然|肯定导致|完全相同|\b(?:proves?|definitely\s+causes?|identical)\b", re.IGNORECASE)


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


def _norm_unit(u: str) -> str:
    return u.replace("µ", "μ").replace("um", "μm").lower()


def _extract_glossary_pairs(output: dict[str, Any], materials: Path | None) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []

    def _ingest(obj: Any) -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                if isinstance(v, str) and len(k.strip()) >= 2 and v.strip():
                    pairs.append((k.strip(), v.strip()))
        elif isinstance(obj, list):
            for item in obj:
                if not isinstance(item, dict):
                    continue
                src = str(item.get("source") or item.get("en") or item.get("term") or item.get("src") or "").strip()
                tgt = str(item.get("target") or item.get("zh") or item.get("translation") or item.get("canonical_target") or "").strip()
                if len(src) >= 2 and tgt:
                    pairs.append((src, tgt))

    _ingest(output.get("glossary") or output.get("terminology") or output.get("terms"))
    if materials and materials.is_dir():
        for p in sorted(materials.rglob("*")):
            if p.is_file() and "glossary" in p.name.lower() and p.suffix.lower() == ".json":
                try:
                    _ingest(json.loads(p.read_text(encoding="utf-8-sig")))
                except Exception:
                    continue
    seen: set[tuple[str, str]] = set()
    uniq: list[tuple[str, str]] = []
    for pair in pairs:
        key = (pair[0].lower(), pair[1])
        if key not in seen:
            seen.add(key)
            uniq.append(pair)
    return uniq


def _check_domain_translation(output: dict[str, Any], materials: Path | None, errors: list[str], warnings: list[str]) -> dict[str, Any]:
    blob = json.dumps(output, ensure_ascii=False)
    if PLACEHOLDER_RE.search(blob):
        errors.append("unresolved placeholder detected in output JSON")

    glossary_pairs = _extract_glossary_pairs(output, materials)
    segs = output.get("segments") or output.get("pairs") or output.get("translations")
    dup_ids: list[str] = []
    unit_mismatches = 0
    bound_flips = 0
    empty_targets = 0
    glossary_drifts = 0
    pm_or_ci_mismatches = 0
    xref_mismatches = 0
    dropped_negative_signs = 0
    decimal_precision_drifts = 0
    dropped_acronyms = 0
    hedging_overclaims = 0

    if isinstance(segs, list):
        seen: set[str] = set()
        for idx, s in enumerate(segs):
            if not isinstance(s, dict):
                continue
            sid = s.get("id") or s.get("segment_id")
            if sid is not None:
                sid_s = str(sid)
                if sid_s in seen:
                    dup_ids.append(sid_s)
                seen.add(sid_s)
            src = str(s.get("source") or s.get("en") or "")
            tgt = str(s.get("zh") or s.get("target") or s.get("translation") or "")
            if src.strip() and not tgt.strip():
                empty_targets += 1
                warnings.append(f"segment[{idx}] ({sid}): empty translation for non-empty source")
            if src and tgt:
                # 1. Unit + number check (soft WARN)
                src_u = {(n, _norm_unit(u)) for n, u in UNIT_NUM_RE.findall(src)}
                tgt_u = {(n, _norm_unit(u)) for n, u in UNIT_NUM_RE.findall(tgt)}
                missing_u = sorted(src_u - tgt_u)
                if missing_u:
                    unit_mismatches += len(missing_u)
                    warnings.append(f"segment[{idx}] ({sid}): source number+unit not matched verbatim in target: {missing_u[:5]}")

                # 2. Inequality bound flip check (Lesson #13 warn-first: soft WARN)
                src_b = {(op, val.replace(" ", "")) for op, val in BOUND_RE.findall(src)}
                tgt_b = {(op, val.replace(" ", "")) for op, val in BOUND_RE.findall(tgt)}
                for op, val in src_b:
                    opp = {"<": ">", ">": "<", "<=": ">=", ">=": "<=", "≤": "≥", "≥": "≤"}.get(op)
                    if opp and (opp, val) in tgt_b and (op, val) not in tgt_b:
                        bound_flips += 1
                        warnings.append(f"segment[{idx}] ({sid}): inequality bound flipped ({op}{val} -> {opp}{val})")

                # 3. Plus-minus (±), p-value, and interval order [a, b] fidelity (soft WARN)
                src_pm = set(PM_RE.findall(src))
                tgt_pm = set(PM_RE.findall(tgt))
                if src_pm - tgt_pm:
                    pm_or_ci_mismatches += len(src_pm - tgt_pm)
                    warnings.append(f"segment[{idx}] ({sid}): ± uncertainty mismatch: missing {sorted(src_pm - tgt_pm)[:3]}")

                src_pv = {(op, val.lower()) for op, val in PVAL_RE.findall(src)}
                tgt_pv = {(op, val.lower()) for op, val in PVAL_RE.findall(tgt)}
                if src_pv - tgt_pv:
                    pm_or_ci_mismatches += len(src_pv - tgt_pv)
                    warnings.append(f"segment[{idx}] ({sid}): p-value expression mismatch: missing {sorted(src_pv - tgt_pv)[:3]}")

                src_iv = set(INTERVAL_RE.findall(src))
                tgt_iv = set(INTERVAL_RE.findall(tgt))
                for lo, hi in src_iv:
                    if (lo, hi) not in tgt_iv and (hi, lo) in tgt_iv:
                        pm_or_ci_mismatches += 1
                        warnings.append(f"segment[{idx}] ({sid}): interval endpoints swapped ([{lo}, {hi}] -> [{hi}, {lo}])")

                # 4. Figure / Table / Equation / numeric citation cross-reference continuity (soft WARN)
                src_xref_nums = set(XREF_RE.findall(src))
                if src_xref_nums:
                    for num in sorted(src_xref_nums):
                        if not re.search(rf"(?<!\d){re.escape(num)}(?!\d)", tgt):
                            xref_mismatches += 1
                            warnings.append(f"segment[{idx}] ({sid}): figure/table/equation number '{num}' missing from target")
                src_cites = set(CITE_NUM_RE.findall(src))
                tgt_cites = set(CITE_NUM_RE.findall(tgt))
                if src_cites - tgt_cites:
                    xref_mismatches += len(src_cites - tgt_cites)
                    warnings.append(f"segment[{idx}] ({sid}): bracket citation(s) missing from target: {sorted(src_cites - tgt_cites)[:4]}")

                # 5. Dropped negative sign detector (soft WARN)
                for mag in sorted(set(SIGNED_NEG_RE.findall(src))):
                    has_neg_in_tgt = bool(re.search(rf"(?:[-−]|负\s*){re.escape(mag)}(?!\d)", tgt))
                    has_pos_in_tgt = bool(re.search(rf"(?<![0-9.\-−负]){re.escape(mag)}(?!\d)", tgt))
                    if has_pos_in_tgt and not has_neg_in_tgt:
                        dropped_negative_signs += 1
                        warnings.append(f"segment[{idx}] ({sid}): dropped_negative_sign — source '-{mag}' appears without negative sign in target")

                # 6. Altered / truncated decimal precision detector (soft WARN)
                for dec in sorted(set(LONG_DEC_RE.findall(src))):
                    if re.search(rf"(?<![0-9.]){re.escape(dec)}(?!\d)", tgt):
                        continue
                    # Check if a shorter rounded/truncated decimal with same leading prefix appears in target
                    whole, frac = dec.split(".", 1)
                    shorter_cands = [f"{whole}.{frac[:k]}" for k in range(1, len(frac))]
                    try:
                        val = float(dec)
                        for k in range(1, len(frac)):
                            shorter_cands.append(f"{val:.{k}f}")
                    except ValueError:
                        pass
                    if any(re.search(rf"(?<![0-9.]){re.escape(cand)}(?!\d)", tgt) for cand in set(shorter_cands)):
                        decimal_precision_drifts += 1
                        warnings.append(f"segment[{idx}] ({sid}): decimal_precision_drift — source '{dec}' appears truncated/rounded in target")

                # 7. Uppercase domain acronym preservation detector (soft WARN)
                src_acrs = {a for a in ACRONYM_RE.findall(src) if a not in ACRONYM_STOPWORDS}
                missing_acrs = sorted(a for a in src_acrs if a not in tgt)
                if missing_acrs:
                    dropped_acronyms += len(missing_acrs)
                    warnings.append(f"segment[{idx}] ({sid}): dropped_acronym — source acronym(s) {missing_acrs[:4]} not preserved in target")

                # 8. Epistemic hedging-to-certainty overclaim shift (soft WARN)
                if SRC_HEDGE_RE.search(src) and TGT_OVERCLAIM_RE.search(tgt):
                    hedging_overclaims += 1
                    warnings.append(f"segment[{idx}] ({sid}): hedging_overclaim — cautious source modality rendered with certainty/causal claim in target")

                # 9. Bilingual glossary consistency & terminology drift detector (soft WARN)
                for g_src, g_tgt in glossary_pairs:
                    pat = rf"(?<![A-Za-z0-9]){re.escape(g_src)}(?![A-Za-z0-9])"
                    if re.search(pat, src, flags=re.IGNORECASE) and g_tgt not in tgt:
                        glossary_drifts += 1
                        warnings.append(f"segment[{idx}] ({sid}): glossary_drift for {g_src!r} — expected locked term {g_tgt!r}")

        if dup_ids:
            warnings.append(f"duplicate segment IDs in output: {sorted(set(dup_ids))[:10]}")

    low = blob.lower()
    if not any(tok in low for tok in ("glossary", "term", "术语")):
        warnings.append("no_glossary_or_terminology_signal: include locked glossary or term consistency log")
    if not any(tok in low for tok in ("review", "uncertaint", "unresolved", "locator", "复核", "待核", "定位")):
        warnings.append("no_review_or_locator_signal: include source locators and editable review queue")

    return {
        "segment_count": len(segs) if isinstance(segs, list) else 0,
        "glossary_terms_checked": len(glossary_pairs),
        "glossary_drift_count": glossary_drifts,
        "duplicate_ids": len(dup_ids),
        "empty_targets": empty_targets,
        "unit_mismatches": unit_mismatches,
        "bound_flips": bound_flips,
        "pm_or_ci_mismatches": pm_or_ci_mismatches,
        "xref_mismatches": xref_mismatches,
        "dropped_negative_signs": dropped_negative_signs,
        "decimal_precision_drifts": decimal_precision_drifts,
        "dropped_acronyms": dropped_acronyms,
        "hedging_overclaims": hedging_overclaims,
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
    metrics = _check_domain_translation(output, materials, errors, warnings) if isinstance(output, dict) else {}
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
