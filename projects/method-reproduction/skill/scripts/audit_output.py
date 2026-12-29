#!/usr/bin/env python3
"""Warn-first direct-output contract, sign-flip, blocked-status & quantitative reproduction-delta auditor for method-reproduction."""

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
DRIFT_CAUSE_TOKENS = ("seed", "hyperparam", "param", "version", "library", "env", "preprocess", "split", "bug", "underspecified", "种子", "参数", "版本", "环境", "预处理")
VERIFIED_STATUS_TOKENS = {"verified", "reproduced", "complete", "completed", "full_pass", "fully_reproduced", "passed"}
BLOCKER_CUE_RE = re.compile(
    r"\b(?:missing dataset|raw data unavailable|repo(?:sitory)? unavailable|no gpu|cuda unavailable|dependency missing|package not installed|cannot execute|unable to run|not executed|synthetic only)\b|缺失原始数据|缺少数据集|未安装依赖|无\s*GPU|无法运行",
    re.IGNORECASE,
)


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


def _num(val: Any) -> float | None:
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return float(val)
    return None


def _audit_reproduction_deltas(output: dict[str, Any], warnings: list[str]) -> dict[str, Any]:
    checked = 0
    outside_tol = 0
    arithmetic_mismatches = 0
    unattributed_drifts = 0
    sign_flips = 0
    computed_deltas: list[dict[str, Any]] = []

    for path, d in _walk_dicts(output):
        rep = _num(d.get("reported") if "reported" in d else d.get("paper_value") if "paper_value" in d else d.get("expected"))
        obs = _num(d.get("reproduced") if "reproduced" in d else d.get("observed") if "observed" in d else d.get("actual"))
        if rep is None or obs is None:
            continue
        checked += 1
        abs_err = abs(obs - rep)
        rel_err = abs_err / max(abs(rep), 1e-12)
        atol = _num(d.get("atol") if "atol" in d else d.get("tolerance"))
        rtol = _num(d.get("rtol") if "rtol" in d else d.get("rel_tolerance"))

        # Direction-of-effect sign flip check (soft WARN)
        sign_flipped = (rep > 0 and obs < 0) or (rep < 0 and obs > 0)
        if sign_flipped:
            sign_flips += 1
            warnings.append(f"{path}: direction_of_effect_flipped — reported={rep} vs reproduced={obs} have opposite signs")

        # Claimed abs_error / delta arithmetic consistency
        claimed_delta = _num(d.get("abs_error") if "abs_error" in d else d.get("abs_diff"))
        if claimed_delta is not None and abs(abs(claimed_delta) - abs_err) > max(1e-4, 0.02 * abs_err):
            arithmetic_mismatches += 1
            warnings.append(f"{path}: claimed abs_error={claimed_delta} disagrees with |{obs}-{rep}|={abs_err:.6g}")

        # Tolerance classification check
        within: bool | None = None
        if atol is not None or rtol is not None:
            tol_bound = (atol or 0.0) + (rtol or 0.0) * abs(rep)
            within = abs_err <= tol_bound + 1e-12
            claimed_pass = d.get("within_tolerance") if "within_tolerance" in d else d.get("pass")
            if isinstance(claimed_pass, bool) and claimed_pass != within:
                arithmetic_mismatches += 1
                warnings.append(f"{path}: claimed within_tolerance={claimed_pass} conflicts with computed {within} (abs_err={abs_err:.6g}, bound={tol_bound:.6g})")
            if not within:
                outside_tol += 1
                node_low = json.dumps(d, ensure_ascii=False).lower()
                if not any(tok in node_low for tok in DRIFT_CAUSE_TOKENS):
                    unattributed_drifts += 1
                    warnings.append(f"{path}: out-of-tolerance delta ({abs_err:.6g}) lacks seed/hyperparam/env/preprocessing drift attribution")

        computed_deltas.append({
            "path": path,
            "reported": rep,
            "reproduced": obs,
            "abs_error": round(abs_err, 6),
            "rel_error": round(rel_err, 6),
            "sign_flipped": sign_flipped,
            "within_tolerance": within,
        })

    return {
        "deltas_checked": checked,
        "outside_tolerance_count": outside_tol,
        "delta_arithmetic_mismatches": arithmetic_mismatches,
        "unattributed_drifts": unattributed_drifts,
        "direction_of_effect_flips": sign_flips,
        "computed_deltas": computed_deltas[:20],
    }


def audit(case_path: Path, output_path: Path, materials: Path | None = None) -> dict[str, Any]:
    _ = materials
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
        "has_environment_snapshot": any(t in low for t in ("python", "version", "env", "runtime", "环境", "版本")),
        "has_hardware_or_os_snapshot": any(t in low for t in ("cpu", "gpu", "cuda", "linux", "windows", "macos", "os", "hardware", "platform", "硬件", "系统")),
        "has_parameter_provenance": any(t in low for t in ("param", "seed", "default", "hyperparam", "参数", "种子")),
        "has_tolerance_or_delta": any(t in low for t in ("tolerance", "delta", "diff", "error", "容差", "偏差", "差异")),
        "has_limitation_or_missing": any(t in low for t in ("missing", "partial", "blocked", "limit", "uncertaint", "缺失", "局限")),
    }
    for k, ok in checks.items():
        if not ok:
            warnings.append(f"{k}: false (verify runtime/hardware snapshot, tolerances, and discrepancy attribution)")

    status_blocked_conflict = False
    if isinstance(output, dict):
        top_status = str(output.get("status") or output.get("reproduction_status") or "").strip().lower()
        blocker_hits = sorted({m.group(0) for m in BLOCKER_CUE_RE.finditer(blob)})
        if top_status in VERIFIED_STATUS_TOKENS and blocker_hits:
            status_blocked_conflict = True
            warnings.append(
                f"status_blocked_conflict: status={top_status!r} claims verified/complete despite blocker cues {blocker_hits[:4]} — use blocked/partial honestly"
            )

    delta_metrics = _audit_reproduction_deltas(output, warnings) if isinstance(output, dict) else {}
    return {
        "status": "pass" if not errors else "fail",
        "case_id": case.get("case_id"),
        "output": str(output_path),
        "errors": errors,
        "warnings": warnings,
        "metrics": {**checks, "status_blocked_conflict": status_blocked_conflict, **delta_metrics},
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
