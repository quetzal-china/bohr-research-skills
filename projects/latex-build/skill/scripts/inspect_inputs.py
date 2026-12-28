#!/usr/bin/env python3
"""Direct-input inspector for LaTeX projects (stdlib-only)."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any

DOC_CLASS_RE = re.compile(r"\\documentclass(?:\[[^\]]*\])?\{([^}]+)\}")
PKG_RE = re.compile(r"\\usepackage(?:\[[^\]]*\])?\{([^}]+)\}")
INPUT_RE = re.compile(r"\\(?:input|include)\{([^}]+)\}")
LABEL_RE = re.compile(r"\\label\{([^}]+)\}")
REF_RE = re.compile(r"\\(?:eq|page|auto|c|C)?ref\{([^}]+)\}")
CITE_RE = re.compile(r"\\(?:cite|citep|citet|parencite|textcite)(?:\[[^\]]*\])*\{([^}]+)\}")
BIB_KEY_RE = re.compile(r"@\w+\s*\{\s*([^,\s]+)\s*,")
CJK_PKG_RE = re.compile(r"\\usepackage(?:\[[^\]]*\])?\{(?:ctex|xeCJK|fontspec)\}|\\documentclass(?:\[[^\]]*\])?\{ctex")


def _sha256_16(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def inspect_dir(root: Path) -> dict[str, Any]:
    if not root.exists():
        raise FileNotFoundError(f"Input path does not exist: {root}")
    files_out: list[dict[str, Any]] = []
    warnings: list[str] = []
    case_summary: dict[str, Any] | None = None
    labels: list[str] = []
    refs: list[str] = []
    cites: list[str] = []
    bib_keys: list[str] = []
    main_candidates: list[str] = []
    needs_xelatex = False
    packages: set[str] = set()

    items = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
    base = root.parent if root.is_file() else root
    for p in items:
        if any(part in {"__pycache__", ".git"} for part in p.parts):
            continue
        rel = p.relative_to(base).as_posix()
        ext = p.suffix.lower()
        detail: dict[str, Any] = {"path": rel, "bytes": p.stat().st_size, "sha256_16": _sha256_16(p)}
        if ext in {".tex", ".cls", ".sty"}:
            txt = p.read_text(encoding="utf-8", errors="replace")
            dc = DOC_CLASS_RE.findall(txt)
            if dc:
                main_candidates.append(rel)
                detail["documentclass"] = dc
            if CJK_PKG_RE.search(txt):
                needs_xelatex = True
            for raw_pkgs in PKG_RE.findall(txt):
                packages.update(x.strip() for x in raw_pkgs.split(",") if x.strip())
            f_labels = LABEL_RE.findall(txt)
            f_refs = REF_RE.findall(txt)
            f_cites = [k.strip() for grp in CITE_RE.findall(txt) for k in grp.split(",") if k.strip()]
            labels.extend(f_labels)
            refs.extend(f_refs)
            cites.extend(f_cites)
            detail.update({
                "kind": "tex",
                "inputs": INPUT_RE.findall(txt),
                "label_count": len(f_labels),
                "ref_count": len(f_refs),
                "cite_count": len(f_cites),
            })
        elif ext == ".bib":
            txt = p.read_text(encoding="utf-8", errors="replace")
            keys = BIB_KEY_RE.findall(txt)
            bib_keys.extend(keys)
            detail.update({"kind": "bib", "entry_count": len(keys)})
        elif ext == ".json":
            detail["kind"] = "json"
            try:
                obj = json.loads(p.read_text(encoding="utf-8", errors="replace"))
                if isinstance(obj, dict) and p.name == "case.json" and "case_id" in obj:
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
            detail["kind"] = "other"
        files_out.append(detail)

    dup_labels = sorted({x for x in labels if labels.count(x) > 1})
    missing_refs = sorted(set(refs) - set(labels))
    missing_cites = sorted(set(cites) - set(bib_keys)) if bib_keys else []
    if dup_labels:
        warnings.append(f"duplicate_labels: {dup_labels[:10]}")
    if missing_refs:
        warnings.append(f"undefined_refs_in_source: {missing_refs[:10]}")
    if missing_cites:
        warnings.append(f"missing_bib_keys_in_source: {missing_cites[:10]}")
    if needs_xelatex:
        warnings.append("cjk_or_fontspec_detected: prefer xelatex/lualatex over pdflatex")

    engines = {name: bool(shutil.which(name)) for name in ("pdflatex", "xelatex", "lualatex", "bibtex", "biber", "pdftotext", "pdfinfo")}
    if not any(engines[e] for e in ("pdflatex", "xelatex", "lualatex")):
        warnings.append("no_tex_engine_available: deliver verified editable .tex source and report partial status honestly")

    return {
        "input_root": str(root),
        "summary": {
            "total_files": len(files_out),
            "main_tex_candidates": main_candidates,
            "recommended_engine": "xelatex" if needs_xelatex else "pdflatex",
            "packages": sorted(packages)[:40],
            "label_count": len(labels),
            "ref_count": len(refs),
            "cite_count": len(cites),
            "bib_key_count": len(bib_keys),
            "available_tools": engines,
        },
        "case": case_summary,
        "warnings": warnings,
        "files": files_out,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_dir", type=Path)
    parser.add_argument("--out", type=Path)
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
