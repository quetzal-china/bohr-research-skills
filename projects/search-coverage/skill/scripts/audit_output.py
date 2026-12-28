"""Direct-output contract and M+U+K=N coverage conservation auditor for search-coverage."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import re
import sys

TYPE_MAP = {
    "string": str, "str": str,
    "integer": int, "int": int,
    "number": (int, float), "float": (int, float),
    "boolean": bool, "bool": bool,
    "array": list, "list": list,
    "object": dict, "dict": dict,
}
DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s,;)}\]\"'<>]+)", re.I)


def _strict_loads(text: str):
    def _reject(val: str):
        raise ValueError(f"Non-standard JSON constant not allowed: {val}")
    return json.loads(text, parse_constant=_reject)


def _extract_contract_specs(case_data: dict) -> list[dict]:
    contract = case_data.get("output_contract")
    specs: list[dict] = []
    if not contract:
        return specs
    if isinstance(contract, list):
        for item in contract:
            if isinstance(item, str):
                specs.append({"name": item, "required": True})
            elif isinstance(item, dict) and item.get("name"):
                specs.append({"name": item["name"], "type": item.get("type"),
                              "enum": item.get("enum") or item.get("allowed"),
                              "required": item.get("required", True)})
        return specs
    if isinstance(contract, dict):
        if isinstance(contract.get("properties"), dict):
            req = set(contract.get("required") or [])
            for k, v in contract["properties"].items():
                if isinstance(v, dict):
                    specs.append({"name": k, "type": v.get("type"), "enum": v.get("enum"), "required": k in req or not req})
            return specs
        req_fields = contract.get("required_fields") or contract.get("required")
        if isinstance(req_fields, list):
            for item in req_fields:
                if isinstance(item, str):
                    specs.append({"name": item, "required": True})
                elif isinstance(item, dict) and item.get("name"):
                    specs.append({"name": item["name"], "type": item.get("type"), "enum": item.get("enum"), "required": True})
        fields = contract.get("fields")
        if isinstance(fields, dict):
            existing = {s["name"] for s in specs}
            for k, v in fields.items():
                if k in existing:
                    continue
                if isinstance(v, str):
                    specs.append({"name": k, "type": v, "required": True})
                elif isinstance(v, dict):
                    specs.append({"name": k, "type": v.get("type"), "enum": v.get("enum") or v.get("allowed"),
                                  "required": v.get("required", True)})
        if not specs:
            meta_keys = {"format", "path", "filename", "encoding", "description", "notes", "version", "strict"}
            for k, v in contract.items():
                if k in meta_keys:
                    continue
                if isinstance(v, str) and v.lower() in TYPE_MAP:
                    specs.append({"name": k, "type": v.lower(), "required": True})
                elif isinstance(v, dict) and any(x in v for x in ("type", "enum", "required", "description")):
                    specs.append({"name": k, "type": v.get("type"), "enum": v.get("enum"), "required": v.get("required", True)})
    return specs


def _type_matches(value, expected_type: str | None) -> bool:
    if not expected_type:
        return True
    t = expected_type.lower()
    if t in {"int", "integer"}:
        return type(value) is int
    if t in {"number", "float"}:
        return type(value) in (int, float)
    if t in {"bool", "boolean"}:
        return type(value) is bool
    py_t = TYPE_MAP.get(t)
    return isinstance(value, py_t) if py_t else True


def _harvest_dois(materials_dir: Path) -> tuple[set[str], bool]:
    dois: set[str] = set()
    has_unparsed_bin = False
    for p in sorted(materials_dir.rglob("*")):
        if not p.is_file() or p.is_symlink():
            continue
        raw = p.read_bytes()
        if b"\x00" in raw[:4096]:
            has_unparsed_bin = True
            continue
        text = raw.decode("utf-8-sig", errors="replace")
        for m in DOI_RE.finditer(text):
            dois.add(m.group(1).rstrip(".,;)\"'").lower())
    return dois, has_unparsed_bin


def _extract_output_dois(obj, out: set[str]):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k.lower() == "doi" and isinstance(v, str):
                s = re.sub(r"^(?:doi:\s*|https?://(?:dx\.)?doi\.org/)", "", v.strip(), flags=re.I)
                if DOI_RE.fullmatch(s):
                    out.add(s.lower())
            else:
                _extract_output_dois(v, out)
    elif isinstance(obj, list):
        for it in obj:
            _extract_output_dois(it, out)


def _find_coverage_block(result: dict) -> dict:
    """Locate metrics either at top-level or nested under 'coverage'/'summary'/'metrics'/'result'."""
    for candidate in (result, result.get("coverage"), result.get("summary"), result.get("metrics"), result.get("result")):
        if isinstance(candidate, dict) and any(
            k in candidate for k in ("reference_count", "N", "M", "confirmed_hits", "baseline_hits", "coverage", "omission")
        ):
            return candidate
    return result


def audit_output(case_path: Path | None, output_path: Path, materials_dir: Path | None = None) -> dict:
    errors: list[dict] = []
    warnings: list[dict] = []

    def add_err(code: str, field: str, message: str, fix: str):
        errors.append({"code": code, "field": field, "message": message, "fix": fix})

    def add_warn(code: str, field: str, message: str):
        warnings.append({"code": code, "field": field, "message": message})

    if not output_path.is_file():
        add_err("missing_output", str(output_path), "Output JSON file does not exist.", "Write /app/output/result.json.")
        return {"status": "FAIL", "error_count": len(errors), "warning_count": 0, "fix_items": errors, "warnings": []}

    try:
        result = _strict_loads(output_path.read_text(encoding="utf-8"))
        json.dumps(result, allow_nan=False)
    except Exception as exc:
        add_err("invalid_json", str(output_path), f"Strict JSON parse/serialize failed: {exc}",
                "Rewrite valid UTF-8 JSON without NaN/Infinity.")
        return {"status": "FAIL", "error_count": len(errors), "warning_count": 0, "fix_items": errors, "warnings": []}

    if not isinstance(result, dict):
        add_err("root_not_object", "$", "Top-level JSON must be an object.", "Wrap output in a JSON object.")
        return {"status": "FAIL", "error_count": len(errors), "warning_count": 0, "fix_items": errors, "warnings": []}

    # 1. Contract verification
    if case_path is not None and case_path.is_file():
        try:
            case_data = json.loads(case_path.read_text(encoding="utf-8-sig"))
        except Exception as exc:
            add_err("invalid_case_json", str(case_path), f"Cannot parse case.json: {exc}", "Check case.json.")
            case_data = {}
        expected_cid = case_data.get("case_id")
        if expected_cid is not None and result.get("case_id") != expected_cid:
            add_err("case_id_mismatch", "case_id",
                    f"Expected case_id={expected_cid!r}, got {result.get('case_id')!r}.",
                    f"Set result['case_id'] = {expected_cid!r}.")
        for spec in _extract_contract_specs(case_data):
            name = spec["name"]
            if spec.get("required", True) and name not in result:
                add_err("missing_contract_field", name, f"Missing required output_contract field '{name}'.",
                        f"Add top-level key '{name}' per /input/case.json.")
                continue
            if name in result:
                val = result[name]
                if val is None and spec.get("required", True):
                    add_err("null_contract_field", name, f"Required field '{name}' is null.",
                            f"Supply a valid value for '{name}'.")
                elif val is not None and not _type_matches(val, spec.get("type")):
                    add_err("wrong_field_type", name,
                            f"Field '{name}' expected {spec.get('type')}, got {type(val).__name__}.",
                            f"Convert '{name}' to {spec.get('type')}.")
                if spec.get("enum") and val not in spec["enum"]:
                    add_err("invalid_enum_value", name,
                            f"Field '{name}'={val!r} not in {spec['enum']}.",
                            f"Use one of {spec['enum']}.")

    # 2. M + U + K = N & coverage/omission/gain conservation
    blk = _find_coverage_block(result)
    n_val = blk.get("reference_count") if isinstance(blk.get("reference_count"), int) else blk.get("N")
    u_val = blk.get("pending_count") if isinstance(blk.get("pending_count"), int) else blk.get("U")
    m_val = blk.get("M") if isinstance(blk.get("M"), int) else blk.get("confirmed_hits")
    k_val = blk.get("K") if isinstance(blk.get("K"), int) else (
        len(blk["other_unconfirmed"]) if isinstance(blk.get("other_unconfirmed"), list) else None
    )
    if m_val is None and isinstance(blk.get("covered"), list):
        m_val = len(blk["covered"])
    if m_val is None and isinstance(blk.get("baseline_hits"), list) and isinstance(blk.get("recovered"), list):
        m_val = len(set(blk["baseline_hits"]) | set(blk["recovered"]))

    if isinstance(n_val, int):
        if isinstance(m_val, int) and (m_val < 0 or m_val > n_val):
            add_err("hits_exceed_denominator", "M", f"Confirmed hits M={m_val} outside [0, N={n_val}].",
                    "Ensure denominator N is frozen and M counts unique confirmed known-set items only.")
        if isinstance(m_val, int) and isinstance(u_val, int) and isinstance(k_val, int):
            if m_val + u_val + k_val != n_val:
                add_err("conservation_violation", "M+U+K=N",
                        f"M ({m_val}) + U ({u_val}) + K ({k_val}) = {m_val + u_val + k_val} != N ({n_val}).",
                        "Reconcile confirmed hits M, pending reference slots U, and other unconfirmed K so M + U + K = N.")
        cov_val = blk.get("coverage")
        om_val = blk.get("omission")
        if n_val > 0 and isinstance(m_val, int):
            if isinstance(cov_val, (int, float)) and not math.isclose(cov_val, m_val / n_val, rel_tol=1e-3, abs_tol=1e-3):
                add_err("coverage_ratio_mismatch", "coverage",
                        f"Reported coverage {cov_val} != M/N ({m_val}/{n_val} = {m_val/n_val:.4f}).",
                        f"Use primary coverage M/N = {m_val/n_val:.4f} (never substitute conditional M/(N-U) as primary).")
            if isinstance(om_val, (int, float)) and not math.isclose(om_val, (n_val - m_val) / n_val, rel_tol=1e-3, abs_tol=1e-3):
                add_err("omission_ratio_mismatch", "omission",
                        f"Reported omission {om_val} != (N-M)/N ({(n_val - m_val)/n_val:.4f}).",
                        f"Set omission = (N - M) / N = {(n_val - m_val)/n_val:.4f}.")
        if isinstance(cov_val, (int, float)) and isinstance(om_val, (int, float)):
            if not math.isclose(cov_val + om_val, 1.0, abs_tol=1e-3):
                add_err("coverage_omission_sum", "coverage+omission",
                        f"coverage ({cov_val}) + omission ({om_val}) != 1.0.",
                        "Ensure omission = 1 - coverage.")

    # 3. Baseline vs recovered disjointness & gain honesty
    base_hits = blk.get("baseline_hits")
    rec_hits = blk.get("recovered")
    obs_gain = blk.get("observed_gain")
    if isinstance(base_hits, list) and isinstance(rec_hits, list):
        overlap = sorted(set(base_hits) & set(rec_hits))
        if overlap:
            add_err("recovered_in_baseline", "recovered",
                    f"Credited recovered item(s) already hit in baseline: {overlap}.",
                    "Exclude baseline hits from recovered and recompute observed_gain = len(recovered) / N.")
        if isinstance(n_val, int) and n_val > 0 and isinstance(obs_gain, (int, float)):
            expected_gain = len(set(rec_hits) - set(base_hits)) / n_val
            if not math.isclose(obs_gain, expected_gain, abs_tol=1e-3):
                add_err("observed_gain_mismatch", "observed_gain",
                        f"observed_gain ({obs_gain}) != distinct newly recovered / N ({expected_gain:.4f}).",
                        f"Set observed_gain = {expected_gain:.4f}.")

    # 4. Pending slots cannot coexist with complete/clean status without disclosure
    if isinstance(u_val, int) and u_val > 0 and result.get("status") in {"complete", "completed", "complete_local_replay"}:
        add_err("pending_masked_as_complete", "status",
                f"There are U={u_val} pending reference slots but status is {result.get('status')!r}.",
                "Set status='partial' and report pending_references explicitly.")

    # 5. Cross-check cited DOIs against raw materials
    if materials_dir is not None and materials_dir.is_dir():
        src_dois, has_unparsed_bin = _harvest_dois(materials_dir)
        out_dois: set[str] = set()
        _extract_output_dois(result, out_dois)
        if src_dois:
            unseen = sorted(out_dois - src_dois)
            if unseen:
                if has_unparsed_bin:
                    add_warn("unverified_doi_with_binary_inputs", "doi",
                             f"DOI(s) not seen in text snapshots (verify against PDFs): {unseen[:5]}")
                else:
                    add_err("unverified_doi", "doi",
                            f"Output cites DOI(s) absent from supplied materials: {unseen[:5]}",
                            "Cite only DOIs verified in the supplied reference set or source snapshots.")

    return {
        "status": "PASS" if not errors else "FAIL",
        "error_count": len(errors),
        "warning_count": len(warnings),
        "fix_items": errors,
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", type=Path, help="Path to /input/case.json")
    parser.add_argument("--output", type=Path, required=True, help="Path to /app/output/result.json")
    parser.add_argument("--materials", type=Path, help="Path to input materials directory")
    parser.add_argument("--out", type=Path, help="Optional JSON audit report path")
    args = parser.parse_args(argv)
    report = audit_output(args.case, args.output, args.materials)
    text = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
