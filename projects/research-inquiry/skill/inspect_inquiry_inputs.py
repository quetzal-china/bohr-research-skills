"""Direct-input inspector for multi-step deep research inquiry materials (stdlib-first)."""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s,;)}\]\"'<>]+)", re.I)
ARXIV_RE = re.compile(r"(?:arxiv[:\s/]+|10\.48550/arxiv\.)(\d{4}\.\d{4,5}|[a-z.-]+/\d{7})(v\d+)?", re.I)
CONSTRAINT_RE = re.compile(r"(?:constraint|budget|deadline|protocol|must not|forbidden|prospective|proposal|预算|期限|约束|协议|禁止|提案)", re.I)
TEXT_EXTS = {".txt", ".md", ".markdown", ".rst", ".csv", ".tsv", ".json", ".jsonl", ".yaml", ".yml", ".bib", ".ris", ".html", ".xml"}


def _probe_pdf(path: Path) -> tuple[str, str]:
    raw = path.read_bytes()
    if b"%PDF-" not in raw[:1024]:
        return "invalid_pdf_signature", ""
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
            return ("readable_pdf" if txt.strip() else "scanned_no_text_layer"), txt
    except Exception:
        pass
    exe = shutil.which("pdftotext")
    if exe:
        try:
            proc = subprocess.run([exe, "-f", "1", "-l", "3", "-enc", "UTF-8", str(path), "-"],
                                  capture_output=True, timeout=15, check=False)
            if proc.returncode == 0:
                txt = proc.stdout.decode("utf-8", "replace")[:6000]
                return ("readable_pdf" if txt.strip() else "scanned_no_text_layer"), txt
        except (OSError, subprocess.TimeoutExpired):
            pass
    return "pdf_probe_unavailable", ""


def inspect_inquiry_inputs(materials_dir: Path) -> dict:
    """Inventory multi-source research files, shared DOI/arXiv families, constraint cues, and PDF accessibility."""
    if not materials_dir.is_dir():
        raise ValueError(f"Materials directory not found: {materials_dir}")
    materials_dir = materials_dir.resolve()
    sources: list[dict] = []
    by_doi: dict[str, list[str]] = defaultdict(list)
    by_arxiv_base: dict[str, list[tuple[str, str]]] = defaultdict(list)
    unreadable_alerts: list[dict] = []
    constraint_files: list[str] = []

    for p in sorted(materials_dir.rglob("*")):
        if not p.is_file() or p.is_symlink():
            continue
        rel = p.relative_to(materials_dir).as_posix()
        ext = p.suffix.lower()
        raw = p.read_bytes()
        entry: dict = {"path": rel, "ext": ext, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
        text = ""

        if ext == ".pdf":
            st, text = _probe_pdf(p)
            entry["access"] = st
            if st != "readable_pdf":
                unreadable_alerts.append({"path": rel, "access": st})
        elif ext in TEXT_EXTS:
            if b"\x00" in raw[:4096]:
                entry["access"] = "corrupt_binary"
                unreadable_alerts.append({"path": rel, "access": "corrupt_binary"})
            else:
                text = raw.decode("utf-8-sig", errors="replace")
                entry["access"] = "readable_text"
                if ext in {".csv", ".tsv"}:
                    rows = list(csv.reader(text.splitlines(), delimiter="\t" if ext == ".tsv" else ","))
                    entry["rows"] = max(0, len(rows) - 1)
                    entry["headers"] = rows[0][:12] if rows else []
                elif ext == ".json":
                    try:
                        obj = json.loads(text)
                        if isinstance(obj, list):
                            entry["rows"] = len(obj)
                        elif isinstance(obj, dict):
                            entry["top_keys"] = sorted(obj.keys())[:12]
                    except json.JSONDecodeError as exc:
                        entry["json_error"] = str(exc)
        else:
            entry["access"] = "other"

        if text:
            dois = sorted({m.group(1).rstrip(".,;)").lower() for m in DOI_RE.finditer(text)})[:10]
            arxivs = []
            for m in ARXIV_RE.finditer(text):
                base, ver = m.group(1).lower(), (m.group(2) or "").lower()
                arxivs.append(base + ver)
                by_arxiv_base[base].append((ver, rel))
            for d in dois:
                by_doi[d].append(rel)
            c_hits = len(CONSTRAINT_RE.findall(text))
            if c_hits:
                constraint_files.append(rel)
            entry.update(dois=dois, arxivs=sorted(set(arxivs))[:5], constraint_cues=c_hits, chars=len(text))
        sources.append(entry)

    shared_doi_families = [{"doi": d, "files": sorted(set(fs))} for d, fs in sorted(by_doi.items()) if len(set(fs)) > 1]
    arxiv_version_families = [
        {"arxiv_base": b, "versions": sorted({v or "unversioned" for v, _ in vs}), "files": sorted({f for _, f in vs})}
        for b, vs in sorted(by_arxiv_base.items()) if len({f for _, f in vs}) > 1 or len({v for v, _ in vs}) > 1
    ]

    return {
        "materials_root": str(materials_dir),
        "summary": {
            "total_files": len(sources),
            "unique_dois": len(by_doi),
            "shared_doi_families": len(shared_doi_families),
            "arxiv_version_families": len(arxiv_version_families),
            "constraint_or_protocol_files": len(constraint_files),
            "unreadable_or_limited_files": len(unreadable_alerts),
        },
        "shared_doi_families": shared_doi_families,
        "arxiv_version_families": arxiv_version_families,
        "constraint_files": sorted(constraint_files),
        "unreadable_alerts": unreadable_alerts,
        "sources": sources,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--materials", type=Path, required=True, help="Directory with research materials")
    parser.add_argument("--out", type=Path, help="Optional JSON output path")
    args = parser.parse_args(argv)
    try:
        report = inspect_inquiry_inputs(args.materials)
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
