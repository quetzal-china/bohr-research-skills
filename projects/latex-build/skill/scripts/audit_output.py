#!/usr/bin/env python3
"""Direct-output contract, LaTeX math/env/CJK/asset/package preflight, multi-pass log & PDF auditor (stdlib-first)."""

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
TEX_PLACEHOLDER_RE = re.compile(r"\b(?:TODO|TBD|FIXME|XXX|PLACEHOLDER)\b|\[(?:插入|待补|TBD|TODO)\]", re.IGNORECASE)
LABEL_RE = re.compile(r"\\label\{([^}]+)\}")
REF_RE = re.compile(r"\\(?:eq|page|auto|c|C)?ref\{([^}]+)\}")
CITE_RE = re.compile(r"\\(?:cite|citep|citet|parencite|textcite)(?:\[[^\]]*\])*\{([^}]+)\}")
BIB_KEY_RE = re.compile(r"@\w+\s*\{\s*([^,\s]+)\s*,")
BIBITEM_RE = re.compile(r"\\bibitem(?:\[[^\]]*\])?\{([^}]+)\}")
ENV_RE = re.compile(r"\\(begin|end)\{([^}]+)\}")
CJK_PKG_RE = re.compile(r"\\usepackage(?:\[[^\]]*\])?\{[^}]*(?:xeCJK|ctex|fontspec|unicode-math)[^}]*\}")
USEPKG_RE = re.compile(r"\\usepackage(?:\[([^\]]*)\])?\{([^}]+)\}")
INCGRAPH_RE = re.compile(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}")
GRAPHICSPATH_RE = re.compile(r"\\graphicspath\{((?:\{[^}]+\}\s*)+)\}")
BARE_PCT_HAZARD_RE = re.compile(r"\d+(?:\.\d+)?(?<!\\)%[ \t]*[A-Za-z\u4e00-\u9fff,.;:\)\]]")
CJK_CHAR_RE = re.compile(r"[\u4e00-\u9fff]")
OVERFULL_RE = re.compile(r"Overfull \\[hv]box \([^\)]+\)")
SEVERE_UNDERFULL_RE = re.compile(r"Underfull \\[hv]box \(badness 10000\)")
OUTPUT_WRITTEN_RE = re.compile(r"Output written on .+\(\d+ page")
LOG_ERR_RE = re.compile(r"^! .*|LaTeX Error:.*|Emergency stop\.|Undefined control sequence\.", re.MULTILINE)
UNDEF_REF_LOG_RE = re.compile(r"Reference `([^']+)' on page \d+ undefined|Citation `([^']+)' on page \d+ undefined")
RERUN_LOG_RE = re.compile(r"Rerun to get (?:cross-references|citations|the outlines) right|Label\(s\) may have changed|Please \(re\)run Biber", re.IGNORECASE)
MISSING_FILE_LOG_RE = re.compile(r"File `([^']+)' not found|Unable to load picture or PDF file '([^']+)'")
FONT_WARN_LOG_RE = re.compile(r"Font shape `[^']+' undefined|Missing character: There is no .* in font")
GRAPHICS_EXTS = ("", ".pdf", ".png", ".jpg", ".jpeg", ".eps")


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


def _check_math_and_env_balance(clean_tex: str, rel_name: str, warnings: list[str]) -> int:
    issues = 0
    scrubbed = re.sub(r"\\begin\{(verbatim|lstlisting|minted)\}.*?\\end\{\1\}", "", clean_tex, flags=re.S)
    stack: list[str] = []
    for kind, env in ENV_RE.findall(scrubbed):
        if kind == "begin":
            stack.append(env)
        else:
            if not stack:
                issues += 1
                warnings.append(f"{rel_name}: unmatched \\end{{{env}}} without \\begin")
            elif stack[-1] != env:
                issues += 1
                warnings.append(f"{rel_name}: mismatched environment \\begin{{{stack[-1]}}} closed by \\end{{{env}}}")
                if env in stack:
                    while stack and stack[-1] != env:
                        stack.pop()
                    if stack:
                        stack.pop()
            else:
                stack.pop()
    for unclosed in stack[:4]:
        issues += 1
        warnings.append(f"{rel_name}: unclosed environment \\begin{{{unclosed}}}")

    no_esc = scrubbed.replace(r"\$", "  ")
    n_disp_open = len(re.findall(r"(?<!\\)\\\[", no_esc))
    n_disp_close = len(re.findall(r"(?<!\\)\\\]", no_esc))
    if n_disp_open != n_disp_close:
        issues += 1
        warnings.append(f"{rel_name}: unbalanced display math delimiters \\[ ({n_disp_open}) vs \\] ({n_disp_close})")
    n_in_open = len(re.findall(r"(?<!\\)\\\(", no_esc))
    n_in_close = len(re.findall(r"(?<!\\)\\\)", no_esc))
    if n_in_open != n_in_close:
        issues += 1
        warnings.append(f"{rel_name}: unbalanced inline math delimiters \\( ({n_in_open}) vs \\) ({n_in_close})")
    no_dd = re.sub(r"\$\$", "", no_esc)
    dd_count = len(re.findall(r"\$\$", no_esc))
    if dd_count % 2 != 0:
        issues += 1
        warnings.append(f"{rel_name}: odd number of $$ math delimiters ({dd_count})")
    single_dollar = no_dd.count("$")
    if single_dollar % 2 != 0:
        issues += 1
        warnings.append(f"{rel_name}: odd number of unescaped $ inline math delimiters ({single_dollar})")
    return issues


def _check_special_chars_and_pct(raw_tex: str, clean_tex: str, rel_name: str, warnings: list[str]) -> int:
    """Soft-WARN detector for bare unescaped % after numbers and unescaped _/& in prose."""
    hits = 0
    for idx, line in enumerate(raw_tex.splitlines(), start=1):
        stripped = line.lstrip()
        if stripped.startswith("%"):
            continue
        if BARE_PCT_HAZARD_RE.search(line):
            hits += 1
            warnings.append(f"{rel_name}:{idx}: bare_percent_hazard — unescaped '%' after number silently comments out trailing text")
            if hits >= 3:
                break

    # Focus prose check on document body when present
    body = clean_tex.split(r"\begin{document}", 1)[1] if r"\begin{document}" in clean_tex else clean_tex
    scrub = re.sub(
        r"\\begin\{(verbatim|lstlisting|minted|tabular\*?|tabularx|longtable|align\*?|equation\*?|gather\*?|eqnarray\*?|array|pmatrix|bmatrix|cases)\}.*?\\end\{\1\}",
        " ",
        body,
        flags=re.S,
    )
    scrub = re.sub(r"\\verb(.)(?:.*?)\1", " ", scrub)
    scrub = re.sub(r"\$\$.*?\$\$", " ", scrub, flags=re.S)
    scrub = re.sub(r"(?<!\\)\\\[.*?(?<!\\)\\\]", " ", scrub, flags=re.S)
    scrub = re.sub(r"(?<!\\)\\\(.*?(?<!\\)\\\)", " ", scrub, flags=re.S)
    scrub = re.sub(r"(?<!\\)\$[^$]+\$", " ", scrub)
    scrub = re.sub(
        r"\\(?:url|href|path|label|(?:eq|page|auto|c|C)?ref|cite[a-z]*|includegraphics|input|include|bibliography|bibliographystyle|texttt|doi|nolinkurl)(?:\[[^\]]*\])*\{[^}]*\}(?:\{[^}]*\})?",
        " ",
        scrub,
    )
    unesc_under = re.findall(r"(?<!\\)_", scrub)
    unesc_amp = re.findall(r"(?<!\\)&", scrub)
    if unesc_under:
        hits += 1
        warnings.append(f"{rel_name}: unescaped_special_chars — {len(unesc_under)} unescaped '_' outside math/code/commands")
    if unesc_amp:
        hits += 1
        warnings.append(f"{rel_name}: unescaped_special_chars — {len(unesc_amp)} unescaped '&' outside tabular/align environments")
    return hits


def _check_package_conflicts(clean_tex: str, rel_name: str, warnings: list[str]) -> int:
    """Soft-WARN detector for inputenc+xeCJK/fontspec, hyperref-before-cleveref, and option clashes."""
    issues = 0
    pkg_order: list[str] = []
    pkg_opts: dict[str, set[str]] = {}
    for opts, names in USEPKG_RE.findall(clean_tex):
        opt_norm = re.sub(r"\s+", "", opts or "")
        for name in (n.strip() for n in names.split(",") if n.strip()):
            pkg_order.append(name)
            pkg_opts.setdefault(name, set()).add(opt_norm)

    pkg_set = set(pkg_order)
    if "inputenc" in pkg_set and pkg_set.intersection({"xeCJK", "fontspec", "ctex"}):
        issues += 1
        warnings.append(f"{rel_name}: package_conflict — 'inputenc' loaded alongside XeTeX/LuaTeX font package (xeCJK/fontspec/ctex)")
    if "hyperref" in pkg_set and "cleveref" in pkg_set:
        if pkg_order.index("cleveref") < pkg_order.index("hyperref"):
            issues += 1
            warnings.append(f"{rel_name}: package_load_order — 'cleveref' loaded before 'hyperref' (load cleveref AFTER hyperref)")
    for pkg, opts_set in pkg_opts.items():
        non_empty = {o for o in opts_set if o}
        if len(non_empty) > 1:
            issues += 1
            warnings.append(f"{rel_name}: package_option_clash — '{pkg}' loaded multiple times with conflicting options {sorted(non_empty)}")
    return issues


def _check_graphics_assets(clean_tex: str, tex_file: Path, tex_dir: Path, rel_name: str, warnings: list[str]) -> int:
    missing = 0
    search_dirs: list[Path] = [tex_file.parent, tex_dir]
    for grp in GRAPHICSPATH_RE.findall(clean_tex):
        for sub in re.findall(r"\{([^}]+)\}", grp):
            search_dirs.append(tex_file.parent / sub)
            search_dirs.append(tex_dir / sub)
    for asset in INCGRAPH_RE.findall(clean_tex):
        target = asset.strip()
        if not target or "\\" in target:
            continue
        found = False
        for base in search_dirs:
            for ext in GRAPHICS_EXTS:
                cand = base / (target if (ext == "" or Path(target).suffix) else f"{target}{ext}")
                if cand.is_file():
                    found = True
                    break
            if found:
                break
        if not found:
            missing += 1
            warnings.append(f"{rel_name}: missing_graphics_asset — \\includegraphics{{{target}}} not found on disk")
    return missing


def audit_tex_dir(tex_dir: Path, errors: list[str], warnings: list[str]) -> dict[str, Any]:
    if not tex_dir.is_dir():
        errors.append(f"tex-dir missing: {tex_dir}")
        return {}
    labels: list[str] = []
    refs: list[str] = []
    cites: list[str] = []
    bib_keys: list[str] = []
    math_env_issues = 0
    special_char_warnings = 0
    package_conflict_warnings = 0
    missing_graphics_assets = 0
    needs_xelatex = False
    tex_files = sorted(tex_dir.rglob("*.tex"))
    bib_files = sorted(tex_dir.rglob("*.bib"))
    for p in tex_files:
        rel = str(p.relative_to(tex_dir))
        txt = p.read_text(encoding="utf-8", errors="replace")
        clean = "\n".join(re.sub(r"(?<!\\)%.*$", "", line) for line in txt.splitlines())
        if TEX_PLACEHOLDER_RE.search(clean):
            errors.append(f"{rel}: unresolved placeholder found in TeX source")
        if CJK_PKG_RE.search(clean) or CJK_CHAR_RE.search(clean):
            needs_xelatex = True
        math_env_issues += _check_math_and_env_balance(clean, rel, warnings)
        special_char_warnings += _check_special_chars_and_pct(txt, clean, rel, warnings)
        package_conflict_warnings += _check_package_conflicts(clean, rel, warnings)
        missing_graphics_assets += _check_graphics_assets(clean, p, tex_dir, rel, warnings)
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
        "recommended_engine": "xelatex" if needs_xelatex else "pdflatex",
        "math_env_issues": math_env_issues,
        "special_char_warnings": special_char_warnings,
        "package_conflict_warnings": package_conflict_warnings,
        "missing_graphics_assets": missing_graphics_assets,
        "undefined_refs": len(missing_refs),
        "undefined_cites": len(missing_cites),
        "duplicate_labels": len(dup_labels),
    }


def audit_log(log_path: Path, recommended_engine: str | None, errors: list[str], warnings: list[str]) -> dict[str, Any]:
    if not log_path.exists():
        errors.append(f"compile log missing: {log_path}")
        return {}
    txt = log_path.read_text(encoding="utf-8", errors="replace")
    fatal = [m.group(0).strip() for m in LOG_ERR_RE.finditer(txt)]
    undefs = [m.group(1) or m.group(2) for m in UNDEF_REF_LOG_RE.finditer(txt)]
    overfull = OVERFULL_RE.findall(txt)
    severe_underfull = SEVERE_UNDERFULL_RE.findall(txt)
    missing_files = [m.group(1) or m.group(2) for m in MISSING_FILE_LOG_RE.finditer(txt)]
    font_warns = FONT_WARN_LOG_RE.findall(txt)
    needs_rerun = bool(RERUN_LOG_RE.search(txt))
    output_written = bool(OUTPUT_WRITTEN_RE.search(txt))

    used_engine = "unknown"
    if "This is XeTeX" in txt:
        used_engine = "xelatex"
    elif "This is Lua" in txt:
        used_engine = "lualatex"
    elif "This is pdfTeX" in txt:
        used_engine = "pdflatex"
    if recommended_engine == "xelatex" and used_engine == "pdflatex":
        warnings.append("engine_mismatch: TeX source uses CJK/fontspec but log shows pdfTeX — recompile with xelatex/lualatex")

    if fatal:
        errors.append(f"fatal LaTeX log error(s): {fatal[:6]}")
    if undefs:
        errors.append(f"log reports undefined reference/citation(s): {sorted(set(undefs))[:8]}")
    if missing_files:
        warnings.append(f"missing_assets_in_log: {sorted(set(missing_files))[:6]}")
    if font_warns:
        warnings.append(f"font_warnings_in_log: {len(font_warns)} warning(s)")
    if needs_rerun:
        warnings.append("log_requests_rerun: run an extra TeX/BibTeX/Biber pass so refs/citations converge")
    if overfull:
        warnings.append(f"overfull_boxes: {len(overfull)} overfull box warning(s) — check table/margin clipping ({overfull[:3]})")
    if severe_underfull:
        warnings.append(f"severe_underfull_boxes: {len(severe_underfull)} Underfull box(es) with badness 10000 — check forced linebreaks (\\\\) or sparse paragraphs")
    return {
        "used_engine": used_engine,
        "output_written_detected": output_written,
        "log_errors": len(fatal),
        "log_undefs": len(undefs),
        "overfull_boxes": len(overfull),
        "severe_underfull_boxes": len(severe_underfull),
        "needs_rerun": needs_rerun,
    }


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
        metrics.update(audit_log(log_path, metrics.get("recommended_engine"), errors, warnings))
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
                try:
                    import pymupdf  # type: ignore
                    doc = pymupdf.open(str(pdf_path))
                    try:
                        metrics["pdf_pages"] = len(doc)
                        pdf_txt = "\n".join(pg.get_text("text") for pg in doc)
                        if "??" in pdf_txt:
                            warnings.append("pdf_contains_question_marks: unresolved '??' reference/citation rendered in PDF text")
                    finally:
                        doc.close()
                except Exception:
                    pass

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
