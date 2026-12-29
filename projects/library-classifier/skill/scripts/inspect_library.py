"""Direct-input inspector for research libraries (stdlib-first, optional fitz/pdftotext)."""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import zipfile

DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s,;)}\]\"'<>]+)", re.I)
ARXIV_RE = re.compile(r"(?:arxiv[:\s/]+|10\.48550/arxiv\.)(\d{4}\.\d{4,5}|[a-z.-]+/\d{7})(v\d+)?", re.I)
YEAR_RE = re.compile(r"\b((?:19|20)\d{2})\b")
VERSION_RE = re.compile(
    r"\b(preprint|submitted|revised|revision|camera[- ]ready|published|proceedings|final|erratum|corrigendum|supplement(?:ary)?|v\d+)\b",
    re.I,
)
REF_SPLIT_RE = re.compile(r"(?im)^\s*(?:references|bibliography|参考文献)\s*$")
TEXT_EXTS = {".txt", ".md", ".markdown", ".rst", ".tex", ".html", ".htm", ".xml", ".csv", ".tsv", ".json", ".jsonl", ".yaml", ".yml", ".bib", ".ris"}
CATALOG_EXTS = {".bib", ".ris", ".csv", ".tsv", ".json", ".jsonl"}


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _linklike(path: Path) -> bool:
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    )


def _probe_pdf(path: Path) -> tuple[str, str]:
    """Return (pdf_state, first_page_snippet) using raw header + optional fitz/pdftotext."""
    try:
        head = path.read_bytes()
    except OSError:
        return "unreadable_file", ""
    if b"%PDF-" not in head[:1024]:
        return "invalid_pdf_signature", ""
    if b"/Encrypt" in head:
        return "encrypted_pdf", ""
    try:
        try:
            import pymupdf as fitz  # type: ignore
        except ImportError:
            import fitz  # type: ignore
        with fitz.open(str(path)) as doc:
            if doc.is_encrypted:
                return "encrypted_pdf", ""
            snippet = doc[0].get_text("text")[:4000] if len(doc) else ""
            return ("pdf_first_page_text_present" if snippet.strip() else "scanned_no_text_layer"), snippet
    except Exception:
        pass
    exe = shutil.which("pdftotext")
    if exe:
        try:
            proc = subprocess.run([exe, "-f", "1", "-l", "1", "-enc", "UTF-8", str(path), "-"],
                                  capture_output=True, timeout=10, check=False)
            if proc.returncode:
                err = proc.stderr.decode("utf-8", "replace").casefold()
                return ("encrypted_pdf" if "password" in err or "encrypted" in err else "pdf_parse_failed"), ""
            snippet = proc.stdout.decode("utf-8", "replace")[:4000]
            return ("pdf_first_page_text_present" if snippet.strip() else "scanned_no_text_layer"), snippet
        except (OSError, subprocess.TimeoutExpired):
            return "pdf_text_probe_failed", ""
    return "pdf_text_probe_unavailable", ""


def _read_text_snippet(path: Path) -> tuple[str, list[str]]:
    anomalies: list[str] = []
    ext = path.suffix.lower()
    if ext == ".docx":
        try:
            with zipfile.ZipFile(path) as zf:
                xml = zf.read("word/document.xml").decode("utf-8", "replace")
            return re.sub(r"<[^>]+>", " ", xml)[:4000], anomalies
        except (OSError, zipfile.BadZipFile, KeyError):
            return "", ["corrupted_file"]
    if ext == ".pptx":
        try:
            with zipfile.ZipFile(path) as zf:
                slides = sorted(n for n in zf.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml"))
                parts = [re.sub(r"<[^>]+>", " ", zf.read(s).decode("utf-8", "replace")) for s in slides[:3]]
            return "\n".join(parts)[:4000], anomalies
        except (OSError, zipfile.BadZipFile):
            return "", ["corrupted_file"]
    if ext not in TEXT_EXTS:
        return "", anomalies
    raw = path.read_bytes()[:65536]
    if b"\x00" in raw:
        return "", ["corrupted_file"]
    try:
        text = raw.decode("utf-8-sig")
        if "\ufffd" in text or "锟斤拷" in text:
            anomalies.append("mojibake_encoding")
    except UnicodeDecodeError:
        anomalies.append("mojibake_encoding")
        for enc in ("gb18030", "gbk", "latin-1"):
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                text = raw.decode("utf-8", "replace")
    if ext == ".json":
        try:
            json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            anomalies.append("corrupted_file")
    return text[:4000], anomalies


def _extract_cues(snippet: str) -> dict:
    front = REF_SPLIT_RE.split(snippet, maxsplit=1)[0]
    dois = sorted({m.group(1).rstrip(".,;)").lower() for m in DOI_RE.finditer(front)})[:5]
    arxivs = sorted({(m.group(1) + (m.group(2) or "")).lower() for m in ARXIV_RE.finditer(front)})[:5]
    years = sorted({int(m.group(1)) for m in YEAR_RE.finditer(front[:1500]) if 1900 <= int(m.group(1)) <= 2035})[:5]
    versions = sorted({m.group(1).lower() for m in VERSION_RE.finditer(front[:1500])})[:5]
    first_line = next((ln.strip()[:140] for ln in front.splitlines() if ln.strip()), "")
    cues: dict = {}
    if first_line:
        cues["first_line"] = first_line
    if dois:
        cues["dois"] = dois
    if arxivs:
        cues["arxivs"] = arxivs
    if years:
        cues["years"] = years
    if versions:
        cues["version_cues"] = versions
    return cues


def _summarize_catalog(path: Path) -> dict | None:
    ext = path.suffix.lower()
    if ext not in CATALOG_EXTS:
        return None
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return None
    if ext in {".csv", ".tsv"}:
        delim = "\t" if ext == ".tsv" else ","
        rows = list(csv.reader(text.splitlines(), delimiter=delim))
        return {"format": ext[1:], "rows": max(0, len(rows) - 1), "headers": rows[0][:12] if rows else []}
    if ext == ".bib":
        entries = re.findall(r"@\w+\s*\{\s*([^,\s]+)", text)
        return {"format": "bib", "entries": len(entries), "sample_keys": entries[:8]}
    if ext == ".ris":
        entries = re.findall(r"(?m)^TY\s*-\s*(\S+)", text)
        return {"format": "ris", "entries": len(entries)}
    if ext == ".json":
        try:
            obj = json.loads(text)
            if isinstance(obj, list):
                return {"format": "json_array", "entries": len(obj)}
            if isinstance(obj, dict):
                return {"format": "json_object", "keys": sorted(obj.keys())[:12]}
        except json.JSONDecodeError:
            return {"format": "json_invalid"}
    if ext == ".jsonl":
        lines = [ln for ln in text.splitlines() if ln.strip()]
        return {"format": "jsonl", "entries": len(lines)}
    return None


def inspect_library(source: Path) -> dict:
    """One-shot inventory of files, SHA-256 duplicates, anomalies, version cues, and catalogs."""
    if not source.exists() or not source.is_dir() or _linklike(source):
        raise ValueError(f"Source must be a regular directory: {source}")
    source = source.resolve()
    files: list[dict] = []
    by_hash: dict[str, list[str]] = defaultdict(list)
    by_name: dict[str, list[str]] = defaultdict(list)
    by_id: dict[str, list[str]] = defaultdict(list)
    catalogs: list[dict] = []

    def walk(folder: Path):
        try:
            entries = sorted(folder.iterdir(), key=lambda p: (p.name.casefold(), p.name))
        except OSError as exc:
            files.append({"source_path": folder.relative_to(source).as_posix(), "status": "unreadable_directory",
                          "anomalies": ["permission_denied"], "error": str(exc)})
            return
        for p in entries:
            rel = p.relative_to(source).as_posix()
            try:
                if _linklike(p):
                    files.append({"source_path": rel, "status": "skipped_link", "anomalies": ["skipped_link"]})
                    continue
                if p.is_dir():
                    walk(p)
                    continue
                if not stat.S_ISREG(p.lstat().st_mode):
                    files.append({"source_path": rel, "status": "skipped_special", "anomalies": ["skipped_special"]})
                    continue
                st = p.stat()
                digest = _sha256(p)
            except PermissionError as exc:
                files.append({"source_path": rel, "status": "permission_denied",
                              "anomalies": ["permission_denied"], "error": str(exc)})
                continue
            except OSError as exc:
                files.append({"source_path": rel, "status": "unreadable_file",
                              "anomalies": ["unreadable_file"], "error": str(exc)})
                continue

            anomalies: list[str] = []
            if st.st_size == 0:
                anomalies.append("empty_file")
            ext = p.suffix.lower()
            snippet = ""
            pdf_state = None
            if ext == ".pdf":
                pdf_state, snippet = _probe_pdf(p)
                if pdf_state == "invalid_pdf_signature":
                    anomalies.extend(["corrupted_file", "invalid_pdf_signature"])
                elif pdf_state in {"encrypted_pdf", "scanned_no_text_layer", "pdf_parse_failed"}:
                    anomalies.append(pdf_state)
            else:
                snippet, txt_anoms = _read_text_snippet(p)
                anomalies.extend(txt_anoms)

            cues = _extract_cues(snippet) if snippet else {}
            row = {
                "source_path": rel, "status": "file", "ext": ext,
                "bytes": st.st_size, "mode": oct(stat.S_IMODE(st.st_mode)),
                "sha256": digest, "anomalies": sorted(set(anomalies)), "cues": cues,
            }
            if pdf_state:
                row["pdf_state"] = pdf_state
            files.append(row)
            by_hash[digest].append(rel)
            by_name[p.name.casefold()].append(rel)
            for d in cues.get("dois", []):
                by_id[f"doi:{d}"].append(rel)
            for a in cues.get("arxivs", []):
                by_id[f"arxiv:{re.sub(r'v\\d+$', '', a)}"].append(rel)
            cat = _summarize_catalog(p)
            if cat:
                catalogs.append({"source_path": rel, **cat})

    walk(source)
    exact_dups = [{"sha256": h, "files": sorted(ps)} for h, ps in sorted(by_hash.items()) if len(ps) > 1]
    same_name_diff_bytes = [
        {"basename": name, "files": sorted(ps)}
        for name, ps in sorted(by_name.items())
        if len(ps) > 1 and len({r["sha256"] for r in files if r.get("source_path") in ps and "sha256" in r}) > 1
    ]
    version_clusters = [
        {"basis": key, "files": sorted(set(ps))}
        for key, ps in sorted(by_id.items())
        if len(set(ps)) > 1
    ]
    anomaly_summary = defaultdict(list)
    for r in files:
        for a in r.get("anomalies", []):
            anomaly_summary[a].append(r["source_path"])

    return {
        "source_root": str(source),
        "summary": {
            "total_entries": len(files),
            "regular_files": sum(1 for r in files if r["status"] == "file"),
            "exact_duplicate_clusters": len(exact_dups),
            "same_name_different_bytes_groups": len(same_name_diff_bytes),
            "potential_version_clusters": len(version_clusters),
            "anomaly_files": sum(1 for r in files if r.get("anomalies")),
            "catalog_files": len(catalogs),
        },
        "exact_duplicate_clusters": exact_dups,
        "same_name_different_bytes": same_name_diff_bytes,
        "potential_version_clusters": version_clusters,
        "anomalies_by_type": dict(sorted(anomaly_summary.items())),
        "catalogs": catalogs,
        "files": files,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="Input materials directory")
    parser.add_argument("--out", type=Path, help="Optional JSON output path")
    args = parser.parse_args(argv)
    try:
        report = inspect_library(args.source)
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
