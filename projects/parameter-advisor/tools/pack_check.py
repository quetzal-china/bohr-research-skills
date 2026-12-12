"""Validate the Harbor text bundle and optionally write a deterministic zip."""

import argparse
from pathlib import Path
import re
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1] / "skill"
REQUIRED = {
    "SKILL.md", "SUBMISSION.md", "scripts/optimize.py",
    "references/CONTRACT.md", "examples/demo.py", "GITHUB_URL.txt",
}


def collect():
    files = {}
    for path in sorted(ROOT.rglob("*")):
        name = path.relative_to(ROOT).as_posix()
        if path.is_symlink():
            raise ValueError(f"symlink: {name}")
        if path.is_dir():
            continue
        if path.suffix not in {".md", ".py", ".txt", ".json"}:
            raise ValueError(f"unexpected extension: {name}")
        raw = path.read_bytes()
        if len(raw) > 500_000 or "\0" in raw.decode("utf-8"):
            raise ValueError(f"oversized or binary file: {name}")
        files[name] = raw
    if not REQUIRED <= files.keys():
        raise ValueError(f"missing required files: {sorted(REQUIRED - files.keys())}")
    if len(files) > 50 or sum(map(len, files.values())) > 2_000_000:
        raise ValueError("bundle over Harbor size limits")
    header = files["SKILL.md"].decode().splitlines()[:4]
    if (len(header) != 4 or header[0] != "---" or header[3] != "---"
            or not re.fullmatch(r"name: [a-z0-9-]+", header[1])
            or not header[2].removeprefix("description: ").strip()
            or not header[2].startswith("description: ")):
        raise ValueError("invalid SKILL front matter")
    url = files["GITHUB_URL.txt"].decode().splitlines()
    if (len(url) not in (1, 2) or not url[0].startswith("https://github.com/")
            or (len(url) == 2 and url[1] not in files)):
        raise ValueError("invalid planned public link or target path")
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path)
    args = parser.parse_args()
    try:
        files = collect()
        if args.zip:
            if args.zip.resolve().is_relative_to(ROOT):
                raise ValueError("write the ZIP outside skill/")
            with ZipFile(args.zip, "w") as archive:
                for name, contents in files.items():
                    entry = ZipInfo(name)
                    entry.compress_type = ZIP_DEFLATED
                    entry.external_attr = 0o100644 << 16
                    archive.writestr(entry, contents)
            with ZipFile(args.zip) as archive:
                if set(archive.namelist()) != files.keys() or archive.testzip() is not None:
                    raise ValueError("ZIP round-trip failed")
    except (OSError, ValueError) as exc:
        parser.exit(2, f"pack check failed: {exc}\n")
    print(f"PASS: {len(files)} UTF-8 files, {sum(map(len, files.values()))} bytes")


if __name__ == "__main__":
    main()
