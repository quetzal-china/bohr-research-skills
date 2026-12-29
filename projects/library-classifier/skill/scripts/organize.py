"""Evidence-backed inventory, organization, contract audit and recovery for research files."""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unicodedata

DOI = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)?(10\.\d{4,9}/[^\s]+)$", re.I)
ARXIV = re.compile(r"^(?:https?://arxiv\.org/(?:abs|pdf)/|arxiv:\s*)?((?:\d{4}\.\d{4,5}|[a-z.-]+/\d{7}))(v\d+)?(?:\.pdf)?$", re.I)
SUFFIX_TYPES = {
    ".csv": "data", ".tsv": "data", ".parquet": "data",
    ".ipynb": "code", ".py": "code", ".r": "code",
    ".bib": "metadata", ".ris": "metadata",
}
KINDS = {"paper", "preprint", "conference", "thesis", "supplement",
         "revision", "data", "code", "metadata", "notes", "scan", "other"}
FIELDS = {"title", "first_author", "authors", "year", "venue", "doi", "arxiv",
          "kind", "version", "project", "tags", "relation_to", "preferred"}


def sha256(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def linklike(path):
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    )


def portable_relative(value):
    if not isinstance(value, str):
        raise ValueError("Path must be text")
    parsed = PurePosixPath(value)
    if (parsed.is_absolute() or not parsed.parts or ".." in parsed.parts
            or "\\" in value or ":" in value or parsed.as_posix() != value):
        raise ValueError(f"Invalid relative path: {value!r}")
    return parsed.parts


def contained(base, relative, create=False):
    parts = portable_relative(relative)
    current = base
    for index, part in enumerate(parts):
        current = current / part
        if os.path.lexists(current) and linklike(current):
            raise OSError(f"Link/reparse point refused: {current}")
        if create and index < len(parts) - 1:
            current.mkdir(exist_ok=True)
    return current


def safe_part(value, limit=70):
    clean = unicodedata.normalize("NFC", str(value))
    clean = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]', "-", clean)
    clean = re.sub(r"\s+", " ", clean).strip(" .")[:limit].rstrip(" .")
    if not clean:
        return "unknown"
    if re.fullmatch(r"(?i:con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])", clean.split(".")[0]):
        return "_" + clean
    return clean


def pdf_state(path):
    with path.open("rb") as file:
        head = file.read(4096)
        if b"%PDF-" not in head[:1024]:
            return "invalid_pdf_signature"
    executable = shutil.which("pdftotext")
    if not executable:
        try:
            try:
                import pymupdf as fitz  # type: ignore
            except ImportError:
                import fitz  # type: ignore
            with fitz.open(str(path)) as doc:
                if doc.is_encrypted:
                    return "pdf_encrypted_or_restricted"
                text = doc[0].get_text("text") if len(doc) else ""
                return "pdf_first_page_text_present" if text.strip() else "pdf_first_page_no_text"
        except Exception:
            return "pdf_text_probe_unavailable"
    try:
        result = subprocess.run(
            [executable, "-f", "1", "-l", "1", "-enc", "UTF-8", str(path), "-"],
            capture_output=True, timeout=10, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "pdf_text_probe_failed"
    if result.returncode:
        diagnostic = result.stderr.decode("utf-8", "replace").casefold()
        return "pdf_encrypted_or_restricted" if "password" in diagnostic or "encrypted" in diagnostic else "pdf_parse_failed"
    return "pdf_first_page_text_present" if result.stdout.strip() else "pdf_first_page_no_text"


def inventory(source):
    def visit(folder):
        try:
            entries = sorted(folder.iterdir(), key=lambda item: (item.name.casefold(), item.name))
        except OSError as error:
            yield folder, "unreadable_directory", str(error)
            return
        for path in entries:
            try:
                if linklike(path):
                    yield path, "skipped_link", None
                elif path.is_dir():
                    yield from visit(path)
                elif stat.S_ISREG(path.lstat().st_mode):
                    yield path, "file", None
                else:
                    yield path, "skipped_special", None
            except OSError as error:
                yield path, "inventory_failed", str(error)

    for path, state, error in visit(source):
        relative = path.relative_to(source).as_posix()
        row = {"source_path": relative, "status": state}
        if state == "file":
            try:
                info = path.stat()
                row.update(bytes=info.st_size, mode=oct(stat.S_IMODE(info.st_mode)), sha256=sha256(path))
                if path.suffix.lower() == ".pdf":
                    row["pdf_state"] = pdf_state(path)
            except OSError as failure:
                row.update(status="unreadable_file", error=str(failure))
        if error:
            row["error"] = error
        yield row


def read_metadata(path):
    if path is None:
        return {}
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("Metadata must be a JSON object keyed by input path")
    for relative, fields in data.items():
        portable_relative(relative)
        if not isinstance(fields, dict):
            raise ValueError(f"Expected metadata fields for {relative}")
    return data


def enrich(row, record, notes):
    metadata = {}
    if not isinstance(record.get("evidence", {}), dict):
        notes.append("invalid_evidence_map")
        record = {}
    evidence = record.get("evidence", {})
    for field in sorted(FIELDS & record.keys()):
        value = record[field]
        loc = evidence.get(field)
        if value is None or value == "" or value == []:
            continue
        if not isinstance(loc, str) or not loc.strip():
            notes.append(f"missing_evidence:{field}")
            continue
        if field in {"tags", "authors"}:
            if not isinstance(value, list) or not value or not all(isinstance(x, str) and x.strip() for x in value):
                notes.append(f"invalid_field:{field}")
                continue
            value = list(dict.fromkeys(item.strip() for item in value))
        elif field == "preferred":
            if not isinstance(value, bool):
                notes.append(f"invalid_field:{field}")
                continue
        elif not isinstance(value, str) and not (field == "year" and type(value) is int):
            notes.append(f"invalid_field:{field}")
            continue
        else:
            value = str(value).strip()
        if field == "doi":
            match = DOI.fullmatch(value)
            if not match:
                notes.append("invalid_doi")
                continue
            value = match[1].lower()
        if field == "arxiv":
            match = ARXIV.fullmatch(value)
            if not match:
                notes.append("invalid_arxiv")
                continue
            value = match[1].lower() + (match[2] or "").lower()
        if field == "year" and not re.fullmatch(r"[12]\d{3}", value):
            notes.append("invalid_year")
            continue
        if field == "kind" and value not in KINDS:
            notes.append("invalid_kind")
            continue
        metadata[field] = {"value": value, "source": loc}
    suffix = Path(row["source_path"]).suffix.lower()
    if "kind" not in metadata and suffix in SUFFIX_TYPES:
        metadata["kind"] = {"value": SUFFIX_TYPES[suffix], "source": f"file extension {suffix}"}
    return metadata


def value(row, field, default=None):
    return row["metadata"].get(field, {}).get("value", default)


def preference(row):
    return (
        not value(row, "preferred", False),
        -len(row["metadata"]),
        row["source_path"].casefold(),
        row["source_path"],
    )


def identity(row):
    ids = set()
    if doi := value(row, "doi"):
        ids.add("doi:" + doi)
    if arxiv := value(row, "arxiv"):
        ids.add("arxiv:" + re.sub(r"v\d+$", "", arxiv))
    if value(row, "title") and value(row, "first_author") and value(row, "year"):
        title = re.sub(r"[^\w]+", "", unicodedata.normalize("NFKC", value(row, "title")).casefold())
        author = re.sub(r"[^\w]+", "", unicodedata.normalize("NFKC", value(row, "first_author")).casefold())
        if len(title) >= 8 and author:
            ids.add(f"title-author-year:{title}|{author}|{value(row, 'year')}")
    return ids


def assign_destinations(rows, hierarchy):
    hashes = defaultdict(list)
    families = defaultdict(list)
    by_path = {row["source_path"]: row for row in rows}
    for row in rows:
        hashes[row["sha256"]].append(row)
        for key in sorted(identity(row)):
            families[key].append(row)
        row["relationships"] = []
        row["assessment"] = "distinct_bytes"
        row["exact_duplicate_of"] = None
        row["preferred_source"] = None

    for matches in hashes.values():
        if len(matches) == 1:
            continue
        first, *remaining = sorted(matches, key=preference)
        first["assessment"] = "exact_duplicate_canonical"
        for duplicate in remaining:
            duplicate["assessment"] = "exact_duplicate"
            duplicate["exact_duplicate_of"] = first["source_path"]
        for field in ("title", "doi", "arxiv", "kind", "version"):
            values = {str(value(item, field)).casefold() for item in matches if value(item, field)}
            if len(values) > 1:
                for item in matches:
                    item["uncertainty"].append(f"conflicting_exact_alias_metadata:{field}")

    for key, matches in sorted(families.items()):
        if len({row["sha256"] for row in matches}) < 2:
            continue
        main = [row for row in matches if row["assessment"] != "exact_duplicate" and value(row, "kind") != "supplement"]
        marked = [row for row in main if value(row, "preferred", False)]
        preferred = marked[0]["source_path"] if len(marked) == 1 and not key.startswith("title-author-year:") else None
        sources = sorted(row["source_path"] for row in matches)
        for row in matches:
            row["relationships"].append({
                "basis": key,
                "status": "possible_related_versions_or_roles",
                "members": sources,
            })
            if preferred:
                row["preferred_source"] = preferred
    for row in rows:
        target = value(row, "relation_to")
        if target:
            if target in by_path and target != row["source_path"]:
                row["relationships"].append({
                    "basis": row["metadata"]["relation_to"]["source"],
                    "status": "documented_relation",
                    "members": [row["source_path"], target],
                })
            else:
                row["uncertainty"].append("relation_target_unavailable")

    used = set()
    for row in sorted(rows, key=preference):
        original = Path(row["source_path"])
        project = safe_part(value(row, "project", "unassigned"), 35)
        kind = value(row, "kind", "unclassified")
        year = value(row, "year", "unknown-year")
        role = {"project": project, "kind": kind, "year": year}
        prefixes = ["library", *(role[key] for key in hierarchy)]
        if row["assessment"] == "exact_duplicate":
            prefixes = ["duplicates", row["sha256"][:16]]
        author = value(row, "first_author")
        version = value(row, "version")
        name = " - ".join(filter(None, [author, value(row, "year"), value(row, "title", original.stem), version]))
        name = safe_part(name, 85)
        ext = safe_part(original.suffix.lower(), 14) if original.suffix else ""
        if ext and not ext.startswith("."):
            ext = "." + ext
        candidate = "/".join([*prefixes, name + ext])
        folded = candidate.casefold()
        if folded in used:
            row["uncertainty"].append("destination_name_collision")
            fingerprint = hashlib.sha256(row["source_path"].encode()).hexdigest()
            for length in range(10, 65, 2):
                candidate = "/".join([*prefixes, f"{name}--{fingerprint[:length]}{ext}"])
                folded = candidate.casefold()
                if folded not in used:
                    break
            else:
                raise ValueError(f"Could not allocate unique path for {row['source_path']}")
        used.add(folded)
        row["destination_path"] = candidate


def copy_checked(source, target, expected):
    if os.path.lexists(target):
        if target.is_file() and sha256(target) == expected:
            return "already_present"
        raise FileExistsError(f"Destination exists with different content: {target.name}")
    with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".incoming-", delete=False) as temp:
        staged = Path(temp.name)
        try:
            with source.open("rb") as contents:
                shutil.copyfileobj(contents, temp, length=1024 * 1024)
            temp.flush()
            os.fsync(temp.fileno())
            temp.close()
            if sha256(staged) != expected:
                raise OSError("Source differed from inventory during copy")
            try:
                os.link(staged, target)
            except FileExistsError:
                if not linklike(target) and target.is_file() and sha256(target) == expected:
                    return "already_present"
                raise
            return "copied"
        finally:
            staged.unlink(missing_ok=True)


def write_json(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as file:
        temporary = Path(file.name)
        try:
            json.dump(data, file, ensure_ascii=False, indent=2, allow_nan=False)
            file.write("\n")
            file.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def organize(source, output, metadata_path=None, *, apply=False, hierarchy=("project", "kind", "year")):
    if linklike(source):
        raise ValueError("Source root must be a regular directory")
    if os.path.lexists(output) and linklike(output):
        raise ValueError("Output root must be a regular directory")
    source, output = source.resolve(strict=True), output.resolve()
    if not source.is_dir() or source == output or source in output.parents or output in source.parents:
        raise ValueError("Source and output must be disjoint directories")
    metadata = read_metadata(metadata_path)
    rows = list(inventory(source))
    for row in rows:
        row["uncertainty"] = []
        if row["status"] == "file":
            row["metadata"] = enrich(row, metadata.get(row["source_path"], {}), row["uncertainty"])
            row["missing"] = sorted({"title", "authors", "year", "venue", "doi", "kind"} - row["metadata"].keys())
            if row.get("pdf_state") not in (None, "pdf_first_page_text_present"):
                row["uncertainty"].append(row["pdf_state"])
    ready = [row for row in rows if row["status"] == "file"]
    assign_destinations(ready, hierarchy)

    output.mkdir(parents=True, exist_ok=True)
    manifest = contained(output, "library-index.json")
    ledger_path = contained(output, "operations.jsonl")
    output_log = ledger_path.open("a", encoding="utf-8") if apply else None
    try:
        for row in ready:
            row["status"] = "planned"
            if apply:
                try:
                    target = contained(output, row["destination_path"], create=True)
                    original = contained(source, row["source_path"])
                    row["status"] = copy_checked(original, target, row["sha256"])
                except OSError as error:
                    row.update(status="copy_failed", error=str(error))
                output_log.write(json.dumps({
                    key: row[key] for key in ("source_path", "destination_path", "sha256", "status")
                }, ensure_ascii=False) + "\n")
                output_log.flush()
    finally:
        if output_log:
            output_log.close()

    counts = defaultdict(int)
    for row in rows:
        counts[row["status"]] += 1
    result = {
        "mode": "apply" if apply else "plan",
        "counts": dict(counts),
        "status": "partial" if any(state not in {"planned", "copied", "already_present"} for state in counts) else "complete",
        "unknown_metadata_paths": sorted(metadata.keys() - {row["source_path"] for row in rows}),
        "files": rows,
    }
    write_json(manifest, result)
    with contained(output, "library-index.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["source_path", "destination_path", "status", "sha256", "kind", "title", "doi", "tags"])
        for row in rows:
            record = [row.get(field, "") for field in ("source_path", "destination_path", "status", "sha256")]
            record.extend(value(row, field, "") if "metadata" in row else "" for field in ("kind", "title", "doi"))
            record.append(" | ".join(value(row, "tags", [])) if "metadata" in row else "")
            writer.writerow(["'" + item if item.startswith(("=", "+", "-", "@", "\t", "\r", "\n")) else item for item in record])
    return result


def rollback(output):
    if linklike(output):
        raise ValueError("Output root must be a regular directory")
    output = output.resolve(strict=True)
    log_path = contained(output, "operations.jsonl")
    if not log_path.is_file():
        raise ValueError("No operations.jsonl found")
    latest = {}
    with log_path.open(encoding="utf-8") as file:
        for line in file:
            try:
                operation = json.loads(line)
            except json.JSONDecodeError:
                raise ValueError("Operations log is incomplete; inspect it before recovery")
            if operation["status"] in ("copied", "removed", "already_absent"):
                latest[operation["destination_path"]] = operation
    results = []
    with log_path.open("a", encoding="utf-8") as ledger:
        for relative, operation in sorted(latest.items()):
            if operation["status"] in {"removed", "already_absent"}:
                continue
            try:
                parts = portable_relative(relative)
                if (len(parts) < 2 or parts[0] not in {"library", "duplicates"}
                        or any(part != part.rstrip(" .") for part in parts)):
                    raise ValueError("Path is outside managed output folders")
                target = contained(output, relative)
                if not target.exists():
                    state = "already_absent"
                elif not target.is_file() or sha256(target) != operation["sha256"]:
                    state = "preserved_changed"
                else:
                    target.unlink()
                    state = "removed"
            except (OSError, ValueError) as error:
                results.append({**operation, "status": "recovery_failed", "error": str(error)})
                continue
            event = {**operation, "status": state}
            if state in {"removed", "already_absent"}:
                ledger.write(json.dumps(event, ensure_ascii=False) + "\n")
                ledger.flush()
            results.append(event)
    write_json(contained(output, "recovery.json"), {"records": results})
    return results


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "inspect":
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import inspect_library
        return inspect_library.main(argv[1:])
    if argv and argv[0] == "audit-output":
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import audit_output
        return audit_output.main(argv[1:])

    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    for action in ("plan", "apply"):
        command = actions.add_parser(action)
        command.add_argument("--source", type=Path, required=True)
        command.add_argument("--output", type=Path, required=True)
        command.add_argument("--metadata", type=Path)
        command.add_argument("--hierarchy", default="project,kind,year")
    actions.add_parser("rollback").add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.action == "rollback":
            results = rollback(args.output)
            print(json.dumps({"recovery_entries": len(results)}, ensure_ascii=False))
            return int(any(record["status"] in {"recovery_failed", "preserved_changed"} for record in results))
        hierarchy = tuple(args.hierarchy.split(","))
        if len(set(hierarchy)) != len(hierarchy) or set(hierarchy) - {"project", "kind", "year"}:
            raise ValueError("Hierarchy must use unique project, kind and/or year components")
        result = organize(args.source, args.output, args.metadata, apply=args.action == "apply", hierarchy=hierarchy)
        print(json.dumps({key: result[key] for key in ("status", "mode", "counts")}, ensure_ascii=False))
        return int(result["status"] == "partial")
    except (OSError, ValueError) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
