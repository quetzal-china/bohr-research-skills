"""Direct-output contract, verbatim-quote, and defect-discipline auditor for argument-review."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import anchor  # noqa: E402
import inspect_manuscript as insp  # noqa: E402

TYPE_MAP = {
    "string": str, "str": str,
    "integer": int, "int": int,
    "number": (int, float), "float": (int, float),
    "boolean": bool, "bool": bool,
    "array": list, "list": list,
    "object": dict, "dict": dict,
}
QUOTE_KEYS = {"quote", "verbatim", "claim_quote", "evidence_quote", "excerpt", "source_quote", "original_quote"}
TEXT_EXTS = {".txt", ".md", ".markdown", ".rst", ".tex", ".html", ".htm", ".xml", ".json", ".jsonl", ".csv", ".tsv"}
PLACEHOLDER_RE = re.compile(r"(?:^|\b)(?:TODO|TBD|FIXME|PLACEHOLDER|XXX)(?:\b|$)|<\s*(?:fill|insert|todo)\b", re.I)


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


def _load_corpus_texts(dirs: list[Path]) -> tuple[dict[str, str], bool]:
    texts: dict[str, str] = {}
    has_unreadable_pdf = False
    for root in dirs:
        if not root or not root.is_dir():
            continue
        for p in sorted(root.rglob("*")):
            if not p.is_file() or p.is_symlink():
                continue
            rel = p.relative_to(root).as_posix()
            ext = p.suffix.lower()
            if ext == ".pdf":
                state, pages, empty = insp._extract_pdf_pages(p)
                if pages:
                    texts[rel] = "\f".join(pages)
                if state != "extracted_pymupdf" and state != "extracted_pdftotext" or empty:
                    has_unreadable_pdf = True
            elif ext in TEXT_EXTS:
                raw = p.read_bytes()
                if b"\x00" in raw[:4096]:
                    continue
                try:
                    texts[rel] = raw.decode("utf-8-sig")
                except UnicodeDecodeError:
                    texts[rel] = raw.decode("gb18030", errors="replace")
    return texts, has_unreadable_pdf


def _collect_quotes_and_issues(obj, path: str, quotes: list[dict], issues: list[dict]):
    if isinstance(obj, dict):
        # Detect issue/finding entries
        st = str(obj.get("status") or "").lower()
        kind = str(obj.get("kind") or obj.get("type") or obj.get("category") or "")
        if st in {"issue", "defect", "error", "problem"} or (
            any(k in obj for k in ("severity", "revision", "suggested_revision", "suggestion")) and ("id" in obj or "facet" in obj)
        ):
            issues.append({"path": path, "item": obj, "status": st, "kind": kind})
        for k, v in obj.items():
            sub_path = f"{path}.{k}"
            if k.lower() in QUOTE_KEYS and isinstance(v, str) and v.strip():
                quotes.append({
                    "path": sub_path,
                    "quote": v.strip(),
                    "source_hint": obj.get("source") or obj.get("file") or obj.get("source_file"),
                    "line": obj.get("line") if type(obj.get("line")) is int else None,
                })
            else:
                _collect_quotes_and_issues(v, sub_path, quotes, issues)
    elif isinstance(obj, list):
        for idx, it in enumerate(obj):
            _collect_quotes_and_issues(it, f"{path}[{idx}]", quotes, issues)


def audit_output(
    case_path: Path | None,
    output_path: Path,
    materials_dir: Path | None = None,
    extracted_dir: Path | None = None,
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
        result = _strict_loads(output_path.read_text(encoding="utf-8"))
        json.dumps(result, allow_nan=False)
    except Exception as exc:
        add_err("invalid_json", str(output_path), f"Strict JSON parse/serialize failed: {exc}",
                "Rewrite valid UTF-8 JSON without NaN/Infinity.")
        return {"status": "FAIL", "error_count": len(errors), "warning_count": 0, "fix_items": errors, "warnings": []}

    if not isinstance(result, dict):
        add_err("root_not_object", "$", "Top-level JSON must be an object.", "Wrap output in a JSON object.")
        return {"status": "FAIL", "error_count": len(errors), "warning_count": 0, "fix_items": errors, "warnings": []}

    # 1. Contract check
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
                            f"Supply non-null value for '{name}'.")
                elif val is not None and not _type_matches(val, spec.get("type")):
                    add_err("wrong_field_type", name,
                            f"Field '{name}' expected {spec.get('type')}, got {type(val).__name__}.",
                            f"Convert '{name}' to {spec.get('type')}.")
                if spec.get("enum") and val not in spec["enum"]:
                    add_err("invalid_enum_value", name,
                            f"Field '{name}'={val!r} not in {spec['enum']}.",
                            f"Choose one of {spec['enum']}.")

    # 2. Placeholder scan (hard-FAIL) + verbatim quote verification (soft-WARN)
    def _scan_placeholders(obj, path: str):
        if isinstance(obj, dict):
            for k, v in obj.items():
                _scan_placeholders(v, f"{path}.{k}")
        elif isinstance(obj, list):
            for idx, it in enumerate(obj):
                _scan_placeholders(it, f"{path}[{idx}]")
        elif isinstance(obj, str) and PLACEHOLDER_RE.search(obj):
            add_err("literal_placeholder", path, f"Unresolved placeholder text detected: {obj[:60]!r}",
                    "Replace placeholder with verified evidence or explicit pending/unchecked status.")

    _scan_placeholders(result, "$")

    corpus, has_unreadable_pdf = _load_corpus_texts([d for d in (materials_dir, extracted_dir) if d is not None])
    quotes: list[dict] = []
    issues: list[dict] = []
    _collect_quotes_and_issues(result, "$", quotes, issues)

    verified_quotes = 0
    if corpus and quotes:
        for q in quotes:
            qtext = q["quote"]
            if "..." in qtext or "……" in qtext:
                add_warn("ellipsis_in_quote", q["path"],
                         "Quote contains ellipsis; split into verbatim spans without '...' for exact anchoring.")
                continue
            hint = q.get("source_hint")
            candidates = []
            if isinstance(hint, str) and hint.strip():
                hl = hint.strip().lower()
                candidates = [(k, v) for k, v in corpus.items() if hl in k.lower() or Path(k).stem.lower() == hl]
            if not candidates:
                candidates = list(corpus.items())
            states = [anchor.locate(txt, qtext, q.get("line"))["state"] for _, txt in candidates]
            if "located" in states:
                verified_quotes += 1
            elif "ambiguous" in states:
                verified_quotes += 1
                add_warn("ambiguous_quote", q["path"],
                         f"Quote matched multiple positions ({qtext[:60]!r}); expand context or add line number.")
            elif has_unreadable_pdf:
                add_warn("unverified_quote_partial_pdf", q["path"],
                         f"Quote not matched in extracted text (corpus has scanned/unreadable PDF pages): {qtext[:80]!r}")
            else:
                add_warn("unverified_verbatim_quote", q["path"],
                         f"Quote not found verbatim (sign/digit-safe check) in supplied texts: {qtext[:80]!r} — verify exact wording/signs/digits against source.")

    # 3. Review discipline warnings (never block valid custom schemas)
    for entry in issues:
        item = entry["item"]
        st = entry["status"]
        kind = entry["kind"]
        if st == "issue":
            if any(tok in kind.lower() for tok in ("建议", "suggestion", "advisory")):
                add_warn("suggestion_labeled_as_issue", entry["path"],
                         "Advisory suggestion should be separated from confirmed defects.")
            rev_keys = ("revision", "suggested_revision", "replacement", "fix", "recommendation",
                        "rewrite", "action", "modification", "edit", "修改建议", "建议")
            if not any(item.get(k) for k in rev_keys):
                add_warn("missing_actionable_revision", entry["path"],
                         "Confirmed issue has no obvious revision/replacement field; verify actionable revision is provided.")
            sev = str(item.get("severity") or "").strip().lower()
            if sev in {"high", "critical", "major", "高"}:
                has_q = any(item.get(k) for k in QUOTE_KEYS) or bool(item.get("locator"))
                has_rat = any(item.get(k) for k in ("severity_rationale", "impact", "reason", "rationale", "严重度依据"))
                if not has_q or not has_rat:
                    add_warn("uncalibrated_high_severity", entry["path"],
                             "High-severity issue should include both a verbatim quote/locator and explicit severity rationale.")

    return {
        "status": "PASS" if not errors else "FAIL",
        "error_count": len(errors),
        "warning_count": len(warnings),
        "quotes_checked": len(quotes),
        "quotes_verified": verified_quotes,
        "fix_items": errors,
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", type=Path, help="Path to /input/case.json")
    parser.add_argument("--output", type=Path, required=True, help="Path to /app/output/result.json")
    parser.add_argument("--materials", type=Path, help="Directory with original manuscript/source files")
    parser.add_argument("--extracted", type=Path, help="Optional directory with extracted UTF-8 PDF texts")
    parser.add_argument("--out", type=Path, help="Optional JSON audit report path")
    args = parser.parse_args(argv)
    report = audit_output(args.case, args.output, args.materials, args.extracted)
    text = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
