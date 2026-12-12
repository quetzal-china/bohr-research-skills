"""Validate the contest text bundle and write an optional deterministic ZIP."""

import argparse
from pathlib import Path
import re
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1] / "skill"
REQUIRED = {"SKILL.md", "SUBMISSION.md", "references/CONTRACT.md",
            "scripts/build.py", "examples/demo.py", "examples/annulus/main.tex",
            "examples/annulus/calculation.tex", "examples/annulus/SOURCE.md",
            "examples/annulus/checks.json", "GITHUB_URL.txt"}


def collect():
    files = {}
    for path in sorted(ROOT.rglob("*")):
        name = path.relative_to(ROOT).as_posix()
        if path.is_symlink():
            raise ValueError(f"symlink: {name}")
        if path.is_dir():
            continue
        if path.suffix not in {".md", ".py", ".txt", ".json", ".tex"}:
            raise ValueError(f"unexpected extension: {name}")
        raw = path.read_bytes()
        if len(raw) > 500_000 or "\0" in raw.decode("utf-8"):
            raise ValueError(f"oversized or binary file: {name}")
        files[name] = raw
    if not REQUIRED <= files.keys():
        raise ValueError(f"missing files: {sorted(REQUIRED - files.keys())}")
    if len(files) > 50 or sum(map(len, files.values())) > 2_000_000:
        raise ValueError("bundle over Harbor limits")
    header = files["SKILL.md"].decode().splitlines()[:4]
    if (len(header) != 4 or header[0] != "---" or header[3] != "---"
            or not re.fullmatch(r"name: [a-z0-9-]+", header[1])
            or not re.fullmatch(r"description: \S.*", header[2])):
        raise ValueError("invalid SKILL front matter")
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path)
    args = parser.parse_args()
    try:
        files = collect()
        if args.zip:
            if args.zip.resolve().is_relative_to(ROOT):
                raise ValueError("write ZIP outside skill/")
            with ZipFile(args.zip, "w") as archive:
                for name, contents in files.items():
                    entry = ZipInfo(name)
                    entry.compress_type = ZIP_DEFLATED
                    entry.external_attr = 0o100644 << 16
                    archive.writestr(entry, contents)
            with ZipFile(args.zip) as archive:
                if archive.testzip() is not None or set(archive.namelist()) != files.keys():
                    raise ValueError("ZIP round-trip failed")
    except (OSError, ValueError) as exc:
        parser.exit(2, f"pack check failed: {exc}\n")
    print(f"PASS: {len(files)} UTF-8 files, {sum(map(len, files.values()))} bytes")


if __name__ == "__main__":
    main()
