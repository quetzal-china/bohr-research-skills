"""Direct-input read-only inspector for research library recovery & archival handover (stdlib-first)."""
from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys

VERSION_RE = re.compile(r"\b(v\d+|rev(?:ision)?[\s_-]*\d+|final|draft|preprint|published|backup|archive|copy)\b", re.I)
DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s,;)}\]\"'<>]+)", re.I)
CATALOG_EXTS = {".csv", ".tsv", ".json", ".jsonl", ".bib", ".ris", ".xml"}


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


def _probe_pdf(path: Path) -> str:
    try:
        raw = path.read_bytes()
    except OSError:
        return "unreadable_file"
    if b"%PDF-" not in raw[:1024]:
        return "invalid_pdf_signature"
    if b"/Encrypt" in raw:
        return "encrypted_pdf"
    try:
        try:
            import pymupdf as fitz  # type: ignore
        except ImportError:
            import fitz  # type: ignore
        with fitz.open(str(path)) as doc:
            if doc.is_encrypted:
                return "encrypted_pdf"
            txt = doc[0].get_text("text") if len(doc) else ""
            return "text_present" if txt.strip() else "scanned_no_text_layer"
    except Exception:
        pass
    exe = shutil.which("pdftotext")
    if exe:
        try:
            proc = subprocess.run([exe, "-f", "1", "-l", "1", "-enc", "UTF-8", str(path), "-"],
                                  capture_output=True, timeout=10, check=False)
            if proc.returncode == 0:
                return "text_present" if proc.stdout.strip() else "scanned_no_text_layer"
        except (OSError, subprocess.TimeoutExpired):
            pass
    return "pdf_probe_unavailable"


def inspect_vault_inputs(source: Path, *, list_only: bool = False) -> dict:
    """Inspect authorized directory tree for byte aliases, name collisions, empty dirs, anomalies, and catalogs."""
    if not source.exists() or not source.is_dir() or _linklike(source):
        raise ValueError(f"Authorized source must be a regular directory: {source}")
    source = source.resolve()
    files: list[dict] = []
    empty_dirs: list[str] = []
    by_hash: dict[str, list[str]] = defaultdict(list)
    by_name: dict[str, list[str]] = defaultdict(list)
    anomalies_by_type: dict[str, list[str]] = defaultdict(list)
    catalogs: list[str] = []
    total_bytes = 0

    def walk(folder: Path):
        nonlocal total_bytes
        try:
            entries = sorted(folder.iterdir(), key=lambda p: (p.name.casefold(), p.name))
        except OSError as exc:
            rel = folder.relative_to(source).as_posix() if folder != source else "."
            files.append({"path": rel, "status": "unreadable_directory", "error": str(exc)})
            anomalies_by_type["permission_denied"].append(rel)
            return
        if not entries and folder != source:
            empty_dirs.append(folder.relative_to(source).as_posix())
            return
        for p in entries:
            rel = p.relative_to(source).as_posix()
            try:
                if _linklike(p):
                    files.append({"path": rel, "status": "skipped_link"})
                    anomalies_by_type["skipped_link"].append(rel)
                    continue
                if p.is_dir():
                    walk(p)
                    continue
                if not stat.S_ISREG(p.lstat().st_mode):
                    files.append({"path": rel, "status": "skipped_special"})
                    anomalies_by_type["skipped_special"].append(rel)
                    continue
                st = p.stat()
            except OSError as exc:
                files.append({"path": rel, "status": "unreadable_file", "error": str(exc)})
                anomalies_by_type["permission_denied"].append(rel)
                continue

            row: dict = {
                "path": rel, "status": "file", "ext": p.suffix.lower(),
                "bytes": st.st_size, "mode": oct(stat.S_IMODE(st.st_mode)),
                "version_cues": sorted({m.group(1).lower() for m in VERSION_RE.finditer(rel)}),
                "anomalies": [],
            }
            if st.st_size == 0:
                row["anomalies"].append("empty_file")
                anomalies_by_type["empty_file"].append(rel)
            if not list_only:
                try:
                    digest = _sha256(p)
                    row["sha256"] = digest
                    by_hash[digest].append(rel)
                    total_bytes += st.st_size
                except OSError as exc:
                    row["status"] = "unreadable_file"
                    row["error"] = str(exc)
                    anomalies_by_type["unreadable_file"].append(rel)
                if p.suffix.lower() == ".pdf" and row["status"] == "file":
                    ps = _probe_pdf(p)
                    row["pdf_state"] = ps
                    if ps in {"invalid_pdf_signature", "encrypted_pdf", "scanned_no_text_layer"}:
                        row["anomalies"].append(ps)
                        anomalies_by_type[ps].append(rel)
                elif p.suffix.lower() in {".txt", ".md", ".csv", ".tsv", ".json", ".xml"} and row["status"] == "file":
                    raw = p.read_bytes()[:32768]
                    if b"\x00" in raw:
                        row["anomalies"].append("corrupted_file")
                        anomalies_by_type["corrupted_file"].append(rel)
                    else:
                        try:
                            txt = raw.decode("utf-8-sig")
                        except UnicodeDecodeError:
                            txt = raw.decode("gb18030", errors="replace")
                            row["anomalies"].append("non_utf8_encoding")
                            anomalies_by_type["non_utf8_encoding"].append(rel)
                        dois = sorted({m.group(1).rstrip(".,;)").lower() for m in DOI_RE.finditer(txt)})[:3]
                        if dois:
                            row["dois"] = dois
            if p.suffix.lower() in CATALOG_EXTS:
                catalogs.append(rel)
            by_name[p.name.casefold()].append(rel)
            files.append(row)

    walk(source)
    byte_aliases = [{"sha256": h, "paths": sorted(ps)} for h, ps in sorted(by_hash.items()) if len(ps) > 1]
    same_name_diff_bytes = []
    if not list_only:
        hash_map = {r["path"]: r.get("sha256") for r in files if "sha256" in r}
        for name, ps in sorted(by_name.items()):
            if len(ps) > 1 and len({hash_map.get(x) for x in ps}) > 1:
                same_name_diff_bytes.append({"basename": name, "paths": sorted(ps)})

    unique_bytes = sum(next(r["bytes"] for r in files if r.get("sha256") == h) for h in by_hash) if not list_only else None
    return {
        "source_root": str(source),
        "list_only": list_only,
        "summary": {
            "total_entries": len(files),
            "regular_files": sum(1 for r in files if r["status"] == "file"),
            "empty_directories": len(empty_dirs),
            "total_bytes": total_bytes,
            "unique_object_bytes": unique_bytes,
            "byte_alias_groups": len(byte_aliases),
            "same_name_different_bytes": len(same_name_diff_bytes),
            "anomaly_files": sum(1 for r in files if r.get("anomalies") or r["status"] != "file"),
            "catalog_files": len(catalogs),
        },
        "byte_aliases": byte_aliases,
        "same_name_different_bytes": same_name_diff_bytes,
        "empty_directories": sorted(empty_dirs),
        "anomalies_by_type": {k: sorted(set(v)) for k, v in sorted(anomalies_by_type.items())},
        "catalog_files": sorted(catalogs),
        "files": files,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="Authorized input directory")
    parser.add_argument("--list-only", action="store_true", help="Inventory paths/stats without reading file bytes")
    parser.add_argument("--out", type=Path, help="Optional JSON output path")
    args = parser.parse_args(argv)
    try:
        report = inspect_vault_inputs(args.source, list_only=args.list_only)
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
