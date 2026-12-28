"""Direct-output contract, coverage, and hash/evidence auditor for library-classifier."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import stat
import sys

TYPE_MAP = {
    "string": str, "str": str,
    "integer": int, "int": int,
    "number": (int, float), "float": (int, float),
    "boolean": bool, "bool": bool,
    "array": list, "list": list,
    "object": dict, "dict": dict,
}
SHA256_RE = re.compile(r"\b[0-9a-fA-F]{64}\b")


def _strict_loads(text: str):
    def _reject(val: str):
        raise ValueError(f"Non-standard JSON constant not allowed: {val}")
    return json.loads(text, parse_constant=_reject)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _extract_contract_specs(case_data: dict) -> list[dict]:
    """Normalize diverse Harbor output_contract formats into [{name, type, enum, required}]."""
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
        elif isinstance(fields, list):
            existing = {s["name"] for s in specs}
            for item in fields:
                if isinstance(item, str) and item not in existing:
                    specs.append({"name": item, "required": True})
                elif isinstance(item, dict) and item.get("name") and item["name"] not in existing:
                    specs.append({"name": item["name"], "type": item.get("type"), "enum": item.get("enum"),
                                  "required": item.get("required", True)})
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


def _collect_strings_and_pairs(obj, path_hits: set[str], hash_claims: list[tuple[str, str]], all_hashes: set[str]):
    if isinstance(obj, dict):
        sp = obj.get("source_path") or obj.get("path") or obj.get("file") or obj.get("relative_path")
        sh = obj.get("sha256") or obj.get("hash")
        if isinstance(sp, str) and sp.strip():
            path_hits.add(sp.strip().replace("\\", "/"))
            if isinstance(sh, str) and SHA256_RE.fullmatch(sh.strip()):
                hash_claims.append((sp.strip().replace("\\", "/"), sh.strip().lower()))
        for v in obj.values():
            _collect_strings_and_pairs(v, path_hits, hash_claims, all_hashes)
    elif isinstance(obj, list):
        for item in obj:
            _collect_strings_and_pairs(item, path_hits, hash_claims, all_hashes)
    elif isinstance(obj, str):
        for m in SHA256_RE.findall(obj):
            all_hashes.add(m.lower())


def audit_output(
    case_path: Path | None,
    output_path: Path,
    materials_dir: Path | None = None,
    organized_dir: Path | None = None,
) -> dict:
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
        raw_out = output_path.read_text(encoding="utf-8")
        result = _strict_loads(raw_out)
        json.dumps(result, allow_nan=False)
    except Exception as exc:
        add_err("invalid_json", str(output_path), f"Strict JSON parse/serialize failed: {exc}",
                "Rewrite valid UTF-8 JSON without NaN/Infinity.")
        return {"status": "FAIL", "error_count": len(errors), "warning_count": 0, "fix_items": errors, "warnings": []}

    if not isinstance(result, dict):
        add_err("root_not_object", "$", "Top-level JSON must be an object.", "Wrap output in a JSON object matching output_contract.")
        return {"status": "FAIL", "error_count": len(errors), "warning_count": 0, "fix_items": errors, "warnings": []}

    # 1. Check case.json contract
    if case_path is not None:
        if not case_path.is_file():
            add_err("missing_case_file", str(case_path), "Case JSON file not found.", "Pass valid --case /input/case.json.")
        else:
            try:
                case_data = json.loads(case_path.read_text(encoding="utf-8-sig"))
            except Exception as exc:
                add_err("invalid_case_json", str(case_path), f"Cannot parse case.json: {exc}", "Inspect case.json syntax.")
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
                            f"Populate top-level key '{name}' per /input/case.json output_contract.")
                    continue
                if name in result:
                    val = result[name]
                    if val is None and spec.get("required", True):
                        add_err("null_contract_field", name, f"Required field '{name}' is null.",
                                f"Supply non-null value for '{name}' or record uncertainty explicitly.")
                    elif val is not None and not _type_matches(val, spec.get("type")):
                        add_err("wrong_field_type", name,
                                f"Field '{name}' expected type {spec.get('type')}, got {type(val).__name__}.",
                                f"Convert '{name}' to {spec.get('type')}.")
                    enum = spec.get("enum")
                    if enum and val not in enum:
                        add_err("invalid_enum_value", name,
                                f"Field '{name}' value {val!r} not in allowed {enum}.",
                                f"Choose one of {enum}.")

    # 2. Cross-check against raw materials (zero silent drops + SHA-256 verification)
    if materials_dir is not None and materials_dir.is_dir():
        actual_files: dict[str, str] = {}
        actual_names: dict[str, list[str]] = {}
        anomalous_files: list[str] = []
        skip_meta = {"case.json", "task.md", "resources.yaml"}
        for p in sorted(materials_dir.rglob("*")):
            if p.is_dir() or stat.S_ISLNK(p.lstat().st_mode) or p.name in skip_meta:
                continue
            rel = p.relative_to(materials_dir).as_posix()
            try:
                digest = _sha256(p)
                actual_files[rel] = digest
                actual_names.setdefault(p.name, []).append(rel)
                if p.stat().st_size == 0 or (p.suffix.lower() == ".pdf" and b"%PDF-" not in p.read_bytes()[:1024]):
                    anomalous_files.append(rel)
            except OSError:
                anomalous_files.append(rel)

        path_hits: set[str] = set()
        hash_claims: list[tuple[str, str]] = []
        all_hashes: set[str] = set()
        _collect_strings_and_pairs(result, path_hits, hash_claims, all_hashes)

        serialized = raw_out
        dropped = []
        for rel in sorted(actual_files):
            if rel not in path_hits and rel not in serialized and Path(rel).name not in serialized:
                dropped.append(rel)
        if dropped:
            add_err("silent_file_drop", "files",
                    f"{len(dropped)} input material file(s) not referenced anywhere in output: {dropped[:5]}",
                    "Account for every input file (including skipped/corrupted/duplicate items) in result.json.")

        # Verify every explicit (path, sha256) pair
        for claimed_path, claimed_hash in hash_claims:
            norm = claimed_path.lstrip("./")
            if norm in actual_files:
                if actual_files[norm] != claimed_hash:
                    add_err("sha256_mismatch", norm,
                            f"Claimed sha256 {claimed_hash[:12]}... does not match actual bytes {actual_files[norm][:12]}... for {norm}.",
                            f"Replace sha256 for '{norm}' with actual digest '{actual_files[norm]}'.")
            elif norm in actual_names and len(actual_names[norm]) == 1:
                real_rel = actual_names[norm][0]
                if actual_files[real_rel] != claimed_hash:
                    add_err("sha256_mismatch", real_rel,
                            f"Claimed sha256 {claimed_hash[:12]}... mismatches {real_rel} ({actual_files[real_rel][:12]}...).",
                            f"Use actual sha256 '{actual_files[real_rel]}'.")

        # Verify claimed exact duplicates actually share byte hashes
        def _check_dup_claims(obj):
            if isinstance(obj, dict):
                src = obj.get("source_path")
                dup_of = obj.get("exact_duplicate_of")
                if isinstance(src, str) and isinstance(dup_of, str) and src in actual_files and dup_of in actual_files:
                    if actual_files[src] != actual_files[dup_of]:
                        add_err("false_exact_duplicate", src,
                                f"'{src}' marked exact_duplicate_of '{dup_of}', but SHA-256 bytes differ!",
                                "Keep distinct-byte files as separate version/relationship records, not exact duplicates.")
                for v in obj.values():
                    _check_dup_claims(v)
            elif isinstance(obj, list):
                for it in obj:
                    _check_dup_claims(it)

        _check_dup_claims(result)

        if anomalous_files and result.get("status") in {"success", "complete", "completed"}:
            has_unc = bool(result.get("uncertainties") or result.get("uncertainty") or result.get("anomalies") or result.get("failures"))
            if not has_unc:
                add_warn("anomalies_not_flagged", "status",
                         f"Input contains anomalous file(s) {anomalous_files[:5]} but status is {result.get('status')!r} with empty uncertainties.")

    # 3. Optional organized directory existence check
    if organized_dir is not None and organized_dir.is_dir():
        idx = organized_dir / "library-index.json"
        if idx.is_file():
            try:
                idx_data = json.loads(idx.read_text(encoding="utf-8"))
                for row in idx_data.get("files", []):
                    dest = row.get("destination_path")
                    if row.get("status") in {"copied", "already_present"} and dest:
                        target = organized_dir / dest
                        if not target.is_file():
                            add_err("missing_organized_file", dest, f"Indexed destination file missing on disk: {dest}",
                                    "Re-run organize.py apply or fix library-index.json.")
            except Exception as exc:
                add_warn("invalid_index_json", str(idx), f"Could not inspect library-index.json: {exc}")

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
    parser.add_argument("--organized", type=Path, help="Optional path to organized output directory")
    parser.add_argument("--out", type=Path, help="Optional path to write audit report JSON")
    args = parser.parse_args(argv)
    report = audit_output(args.case, args.output, args.materials, args.organized)
    text = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
