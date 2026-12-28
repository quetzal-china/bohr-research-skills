#!/usr/bin/env python3
"""Direct-input inspector & reproducible Prior-Art Matrix builder for research-novelty (stdlib-first, optional PyMuPDF)."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

DOI_RE = re.compile(r"\b10\.\d{4,9}/[^\s\"'<>),;]+", re.IGNORECASE)
YEAR_RE = re.compile(r"\b(19\d{2}|20[0-2]\d)\b")
METHOD_RE = re.compile(r"\b(?:transformer|GNN|diffusion|CNN|RNN|LSTM|BERT|LLM|DFT|MD|Monte Carlo|Bayesian|random forest|XGBoost|ablation|baseline|active learning|fine-tun\w+|zero-shot|few-shot|graph neural|benchmark)\b", re.IGNORECASE)
BASELINE_RE = re.compile(r"\b(?:baseline|SOTA|state[- ]of[- ]the[- ]art|compared\s+(?:with|to|against)|outperforms?|ablation|control\s+group)\b", re.IGNORECASE)
METRIC_RE = re.compile(r"\b(?:MAE|RMSE|R\^?2|F1|AUROC|AUC|accuracy|precision|recall|BLEU|ROUGE|mAP|top-\d+|latency|throughput|loss|perplexity|p\s*[<=>]\s*0?\.\d+)\b", re.IGNORECASE)
LIMIT_RE = re.compile(r"\b(?:limitation|however|fails?|only tested|small sample|does not generalize|unexplored|future work|bias|overhead|missing|cannot)\b", re.IGNORECASE)
GAP_RE = re.compile(r"\b(?:gap|novel|first|lack(?:s|ing)?|open question|rarely|insufficient|understudied|not yet)\b", re.IGNORECASE)
DATASET_RE = re.compile(r"\b(?:dataset|corpus|cohort|benchmark|CIFAR|ImageNet|MNIST|PDB|QM9|Materials Project|PubMed|arXiv|UCI|SQuAD|GLUE|PMLB)\b", re.IGNORECASE)


def _sha256_16(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def _norm_doi(doi: str) -> str:
    return doi.lower().rstrip(".,;:)]}>")


def _read_pdf_text(path: Path, max_pages: int = 25) -> tuple[str, int | None]:
    try:
        import fitz  # type: ignore

        with fitz.open(str(path)) as doc:
            n_pages = len(doc)
            if doc.is_encrypted:
                return "", n_pages
            parts = [(doc[i].get_text("text") or "") for i in range(min(n_pages, max_pages))]
            return "\n".join(parts), n_pages
    except Exception:
        return "", None


def _extract_matrix_row(source_id: str, record_id: str, text: str, doi: str | None = None) -> dict[str, Any]:
    years = sorted({int(y) for y in YEAR_RE.findall(text) if 1980 <= int(y) <= 2027})
    methods = sorted({m.group(0).lower() for m in METHOD_RE.finditer(text)})[:12]
    baselines = sorted({m.group(0).lower() for m in BASELINE_RE.finditer(text)})[:8]
    datasets = sorted({m.group(0) for m in DATASET_RE.finditer(text)})[:10]
    metrics = sorted({m.group(0) for m in METRIC_RE.finditer(text)})[:10]
    lim_sents = [s.strip()[:140] for s in re.split(r"(?<=[.!?。\n])", text) if LIMIT_RE.search(s)][:2]
    gap_sents = [s.strip()[:140] for s in re.split(r"(?<=[.!?。\n])", text) if GAP_RE.search(s)][:2]
    return {
        "source_id": source_id,
        "record_id": record_id,
        "canonical_doi": _norm_doi(doi) if doi else None,
        "years_seen": years[-4:],
        "methods": methods,
        "baseline_cues": baselines,
        "datasets": datasets,
        "metrics": metrics,
        "limitation_cues": lim_sents,
        "gap_cues": gap_sents,
        "chars": len(text),
    }


def inspect_dir(root: Path) -> dict[str, Any]:
    if not root.exists():
        raise FileNotFoundError(f"Input path does not exist: {root}")
    files_out: list[dict[str, Any]] = []
    warnings: list[str] = []
    all_dois: dict[str, list[str]] = {}
    hash_to_files: dict[str, list[str]] = {}
    case_summary: dict[str, Any] | None = None
    record_count = 0
    unique_works: set[str] = set()
    matrix_seed: list[dict[str, Any]] = []

    items = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
    base = root.parent if root.is_file() else root
    for p in items:
        if any(part in {"__pycache__", ".git"} for part in p.parts) or p.suffix.lower() in {".pyc", ".pyo"}:
            continue
        rel = p.relative_to(base).as_posix()
        ext = p.suffix.lower()
        h16 = _sha256_16(p)
        hash_to_files.setdefault(h16, []).append(rel)
        kind = "json" if ext == ".json" else ("pdf" if ext == ".pdf" else ("text" if ext in {".md", ".txt", ".csv", ".tsv", ".yaml", ".yml", ".bib"} else "binary_or_other"))
        detail: dict[str, Any] = {
            "path": rel,
            "kind": kind,
            "bytes": p.stat().st_size,
            "sha256_16": h16,
        }
        if kind in {"json", "text"}:
            raw = p.read_text(encoding="utf-8", errors="replace")
            detail["chars"] = len(raw)
            dois = sorted({_norm_doi(d) for d in DOI_RE.findall(raw)})[:30]
            detail["dois"] = dois
            for d in dois:
                all_dois.setdefault(d, []).append(rel)
            if ext == ".json":
                try:
                    obj = json.loads(raw)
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
                        for key in ("records", "sources", "papers", "literature"):
                            arr = obj.get(key)
                            if isinstance(arr, list) and arr and isinstance(arr[0], dict):
                                record_count += len(arr)
                                detail[f"{key}_count"] = len(arr)
                                seen_ids: dict[str, int] = {}
                                for idx, item in enumerate(arr):
                                    rid = str(item.get("id") or item.get("record_id") or f"{rel}[{idx}]")
                                    cid = item.get("canonical_work") or item.get("doi") or item.get("work_id") or rid
                                    norm = _norm_doi(str(cid))
                                    unique_works.add(norm)
                                    seen_ids[norm] = seen_ids.get(norm, 0) + 1
                                    txt = " ".join(
                                        str(item.get(f, "")) for f in ("title", "abstract", "text", "summary", "content", "limitations") if item.get(f)
                                    )
                                    if txt.strip():
                                        matrix_seed.append(_extract_matrix_row(rel, rid, txt, item.get("doi") or item.get("canonical_work")))
                                dups = {k: v for k, v in seen_ids.items() if v > 1}
                                if dups:
                                    warnings.append(f"duplicate_records_in_{rel}: canonical work(s) appear multiple times: {dups}")
                except Exception as exc:
                    detail["json_error"] = str(exc)
            elif p.name not in {"task.md"}:
                matrix_seed.append(_extract_matrix_row(rel, rel, raw, dois[0] if dois else None))
        elif kind == "pdf":
            pdf_txt, n_pages = _read_pdf_text(p)
            if n_pages is not None:
                detail["page_count"] = n_pages
            if pdf_txt.strip():
                detail["chars"] = len(pdf_txt)
                dois = sorted({_norm_doi(d) for d in DOI_RE.findall(pdf_txt)})[:20]
                detail["dois"] = dois
                for d in dois:
                    all_dois.setdefault(d, []).append(rel)
                unique_works.add(dois[0] if dois else rel)
                matrix_seed.append(_extract_matrix_row(rel, rel, pdf_txt, dois[0] if dois else None))
            elif n_pages is not None:
                warnings.append(f"unreadable_or_blank_pdf: {rel} ({n_pages} pages, empty text layer)")
        files_out.append(detail)

    exact_dups = {h: fs for h, fs in hash_to_files.items() if len(fs) > 1}
    if exact_dups:
        warnings.append(f"byte_identical_files: {list(exact_dups.values())[:5]} — deduplicate as single source representation")
    shared_dois = {d: fs for d, fs in all_dois.items() if len(fs) > 1}
    if shared_dois:
        warnings.append(f"shared_dois_across_files: {len(shared_dois)} DOI(s) appear in multiple files — check version/index merging")

    return {
        "input_root": str(root),
        "summary": {
            "total_files": len(files_out),
            "detected_record_count": record_count,
            "detected_unique_works": len(unique_works),
            "prior_art_matrix_rows": len(matrix_seed),
            "unique_dois": sorted(all_dois.keys()),
        },
        "prior_art_matrix_seed": matrix_seed[:40],
        "case": case_summary,
        "warnings": warnings,
        "files": files_out,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_dir", type=Path, help="Input directory (e.g. /input) or single file")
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
