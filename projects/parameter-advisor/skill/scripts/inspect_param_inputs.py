"""Direct-input inspector for bounded experimental parameter optimization cases (stdlib-first)."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

BUDGET_RE = re.compile(r"(?:budget|cost|price|fee|quota|limit|ceiling|cap|hour|minute|sample|run|booking|预算|费用|上限|机时|样品|限额)", re.I)
SAFETY_RE = re.compile(r"(?:safety|hazard|max(?:imum)?\s+temp|min(?:imum)?|tolerance|threshold|forbidden|incompatible|sign[- ]?off|安全|耐温|量程|禁|冲突|阈值)", re.I)
PLAN_RE = re.compile(r"\b(?:plan|candidate|version|option|variant|config|scheme)\s*[-_#]?\s*[A-Za-z0-9.]+\b", re.I)
TEXT_EXTS = {".txt", ".md", ".markdown", ".rst", ".csv", ".tsv", ".json", ".jsonl", ".yaml", ".yml"}


def _read_pdf_head(path: Path) -> tuple[str, str]:
    raw = path.read_bytes()
    if b"%PDF-" not in raw[:1024]:
        return "invalid_pdf", ""
    if b"/Encrypt" in raw:
        return "encrypted_pdf", ""
    try:
        try:
            import pymupdf as fitz  # type: ignore
        except ImportError:
            import fitz  # type: ignore
        with fitz.open(str(path)) as doc:
            if doc.is_encrypted:
                return "encrypted_pdf", ""
            txt = "\n".join(doc[i].get_text("text") for i in range(min(3, len(doc))))[:6000]
            return ("readable_pdf" if txt.strip() else "scanned_pdf"), txt
    except Exception:
        pass
    exe = shutil.which("pdftotext")
    if exe:
        try:
            proc = subprocess.run([exe, "-f", "1", "-l", "3", "-enc", "UTF-8", str(path), "-"],
                                  capture_output=True, timeout=15, check=False)
            if proc.returncode == 0:
                txt = proc.stdout.decode("utf-8", "replace")[:6000]
                return ("readable_pdf" if txt.strip() else "scanned_pdf"), txt
        except (OSError, subprocess.TimeoutExpired):
            pass
    return "pdf_probe_unavailable", ""


def inspect_param_inputs(materials_dir: Path) -> dict:
    """Scan input files for candidate plans, parameter grids, cost/resource tables, and safety/budget cues."""
    if not materials_dir.is_dir():
        raise ValueError(f"Materials directory not found: {materials_dir}")
    materials_dir = materials_dir.resolve()
    files: list[dict] = []
    plan_mentions: set[str] = set()
    budget_files: list[str] = []
    safety_files: list[str] = []
    structured_grids: list[dict] = []

    for p in sorted(materials_dir.rglob("*")):
        if not p.is_file() or p.is_symlink():
            continue
        rel = p.relative_to(materials_dir).as_posix()
        ext = p.suffix.lower()
        raw = p.read_bytes()
        entry: dict = {"path": rel, "ext": ext, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
        text = ""

        if ext == ".pdf":
            st, text = _read_pdf_head(p)
            entry["state"] = st
        elif ext in TEXT_EXTS:
            if b"\x00" in raw[:4096]:
                entry["state"] = "corrupt_binary"
            else:
                text = raw.decode("utf-8-sig", errors="replace")
                entry["state"] = "readable_text"
                if ext == ".json":
                    try:
                        obj = json.loads(text)
                        if isinstance(obj, dict):
                            entry["top_keys"] = sorted(obj.keys())[:15]
                            if any(k in obj for k in ("parameters", "candidates", "plans", "constraints", "budgets")):
                                structured_grids.append({
                                    "path": rel,
                                    "parameters": len(obj["parameters"]) if isinstance(obj.get("parameters"), (list, dict)) else None,
                                    "candidates": len(obj["candidates"]) if isinstance(obj.get("candidates"), list) else (
                                        len(obj["plans"]) if isinstance(obj.get("plans"), list) else None
                                    ),
                                })
                        elif isinstance(obj, list):
                            entry["rows"] = len(obj)
                    except json.JSONDecodeError as exc:
                        entry["json_error"] = str(exc)
                elif ext in {".csv", ".tsv"}:
                    rows = list(csv.reader(text.splitlines(), delimiter="\t" if ext == ".tsv" else ","))
                    entry["rows"] = max(0, len(rows) - 1)
                    entry["headers"] = rows[0][:12] if rows else []
        else:
            entry["state"] = "other"

        if text:
            plans = sorted({m.group(0).strip() for m in PLAN_RE.finditer(text)})[:12]
            plan_mentions.update(plans)
            b_hits = len(BUDGET_RE.findall(text))
            s_hits = len(SAFETY_RE.findall(text))
            if b_hits:
                budget_files.append(rel)
            if s_hits:
                safety_files.append(rel)
            entry.update(plan_cues=plans, budget_cue_count=b_hits, safety_constraint_cue_count=s_hits)
        files.append(entry)

    return {
        "materials_root": str(materials_dir),
        "summary": {
            "total_files": len(files),
            "structured_parameter_files": len(structured_grids),
            "budget_or_cost_files": len(budget_files),
            "safety_or_constraint_files": len(safety_files),
            "distinct_plan_mentions": len(plan_mentions),
        },
        "structured_grids": structured_grids,
        "budget_files": sorted(budget_files),
        "safety_files": sorted(safety_files),
        "plan_mentions": sorted(plan_mentions)[:20],
        "files": files,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--materials", type=Path, required=True, help="Directory with experiment specs and sources")
    parser.add_argument("--out", type=Path, help="Optional JSON output path")
    args = parser.parse_args(argv)
    try:
        report = inspect_param_inputs(args.materials)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"{exc}\n")
    text = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
        print(json.dumps(report["summary"], ensure_ascii=False))
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
