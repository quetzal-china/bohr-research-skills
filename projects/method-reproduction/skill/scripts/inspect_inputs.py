#!/usr/bin/env python3
"""Direct-input inspector for method-reproduction cases: runtime/packages, seeds, hardcoded paths & GPU cues (stdlib-only)."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import re
import sys
from pathlib import Path
from typing import Any

SEED_RE = re.compile(r"\b(?:random_state|seed|manual_seed|np\.random\.seed)\s*[=:]\s*(\d+)", re.IGNORECASE)
RANDOM_USE_RE = re.compile(r"\b(?:np\.random\.|random\.(?:random|randint|uniform|gauss|normal|choice|shuffle)|torch\.rand|train_test_split)\b")
HARDCODED_PATH_RE = re.compile(r"(?:['\"])(?:/(?:home|Users|data|mnt|scratch)/[^\s'\"]+|[A-Za-z]:\\[^\s'\"]+)(?:['\"])")
GPU_CUE_RE = re.compile(r"\b(?:cuda|torch\.cuda|cupy|cudnn|nvidia|mps|tpu)\b", re.IGNORECASE)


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
    seeds_found: set[str] = set()
    py_files: list[str] = []
    hardware_cues: set[str] = set()
    hardcoded_path_files: list[str] = []
    unseeded_random_files: list[str] = []

    items = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
    base = root.parent if root.is_file() else root
    for p in items:
        if any(part in {"__pycache__", ".git"} for part in p.parts) or p.suffix.lower() in {".pyc", ".pyo"}:
            continue
        rel = p.relative_to(base).as_posix()
        ext = p.suffix.lower()
        detail: dict[str, Any] = {"path": rel, "bytes": p.stat().st_size, "sha256_16": _sha256_16(p)}
        if ext in {".py", ".r", ".jl", ".m", ".sh"}:
            txt = p.read_text(encoding="utf-8", errors="replace")
            detail["kind"] = "code"
            detail["lines"] = txt.count("\n") + (1 if txt else 0)
            s = SEED_RE.findall(txt)
            if s:
                detail["seeds"] = sorted(set(s))
                seeds_found.update(s)
            elif RANDOM_USE_RE.search(txt):
                unseeded_random_files.append(rel)
                detail["unseeded_randomness"] = True
            hc = sorted(set(HARDCODED_PATH_RE.findall(txt)))[:6]
            if hc:
                hardcoded_path_files.append(rel)
                detail["hardcoded_paths"] = hc
            gpus = sorted({g.lower() for g in GPU_CUE_RE.findall(txt)})
            if gpus:
                hardware_cues.update(gpus)
                detail["hardware_cues"] = gpus
            if ext == ".py":
                py_files.append(rel)
        elif ext == ".json":
            detail["kind"] = "json"
            try:
                obj = json.loads(p.read_text(encoding="utf-8", errors="replace"))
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
        elif ext in {".csv", ".tsv", ".md", ".txt", ".yaml", ".yml"}:
            detail["kind"] = "data_or_text"
            txt = p.read_text(encoding="utf-8", errors="replace")
            gpus = sorted({g.lower() for g in GPU_CUE_RE.findall(txt)})
            if gpus:
                hardware_cues.update(gpus)
        else:
            detail["kind"] = "other"
        files_out.append(detail)

    pkg_versions: dict[str, str | None] = {}
    for mod in ("numpy", "scipy", "pandas", "sklearn"):
        try:
            m = __import__(mod)
            pkg_versions[mod] = getattr(m, "__version__", "installed")
        except Exception:
            pkg_versions[mod] = None

    if not py_files:
        warnings.append("no_python_candidate_scripts_found: inspect other languages or report missing code honestly")
    if unseeded_random_files:
        warnings.append(f"unseeded_randomness: {unseeded_random_files[:5]} uses stochastic calls without explicit seed")
    if hardcoded_path_files:
        warnings.append(f"hardcoded_paths_detected: {hardcoded_path_files[:5]} contains absolute local paths — check portability")
    if hardware_cues:
        warnings.append(f"hardware_accelerator_cues: {sorted(hardware_cues)[:6]} mentioned — check CPU-only fallback or report blocked honestly")

    return {
        "input_root": str(root),
        "runtime": {"python": platform.python_version(), "platform": platform.platform(), "packages": pkg_versions},
        "summary": {
            "total_files": len(files_out),
            "python_files": py_files,
            "seeds_detected": sorted(seeds_found),
            "unseeded_random_files": unseeded_random_files,
            "hardcoded_path_files": hardcoded_path_files,
            "hardware_cues": sorted(hardware_cues),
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
