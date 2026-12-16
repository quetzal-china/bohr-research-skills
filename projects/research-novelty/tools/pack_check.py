"""Check the exact UTF-8 upload directory against the contest package limits."""

import argparse
import re
from pathlib import Path


DEFAULT = Path(__file__).resolve().parents[1] / "skill"
REQUIRED = {"SKILL.md", "SUBMISSION.md", "references/packet.md", "scripts/assemble.py", "scripts/publish.py", "GITHUB_URL.txt"}
ALLOWED = {".md", ".txt", ".py", ".json", ".yaml", ".yml", ".tsv", ".csv"}


def check(root):
    errors = []
    files = set()
    total = 0
    if not root.is_dir() or root.is_symlink():
        return ["Upload root must be a real directory"], 0, 0
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if path.is_symlink():
            errors.append(f"{relative} is a symbolic link")
            continue
        if path.is_dir():
            continue
        files.add(relative.as_posix())
        if not path.is_file() or path.suffix not in ALLOWED:
            errors.append(f"{relative} is not a supported text resource")
            continue
        size = path.stat().st_size
        total += size
        if size > 500_000:
            errors.append(f"{relative} is larger than 500 KB")
            continue
        try:
            data = path.read_text(encoding="utf-8")
            if "\x00" in data:
                errors.append(f"{relative} contains NUL")
        except UnicodeError:
            errors.append(f"{relative} is not UTF-8")
    for name in sorted(REQUIRED - files):
        errors.append(f"Missing {name}")
    if "SKILL.md" in files and not any(error.startswith("SKILL.md ") for error in errors):
        manifest = (root / "SKILL.md").read_text(encoding="utf-8").split("---", 2)
        if len(manifest) != 3 or manifest[0] or not all(
            re.search(pattern, manifest[1], re.M) for pattern in (
                r"^name: [a-z][a-z0-9-]*$", r"^description: \S.+$",
            )
        ):
            errors.append("SKILL.md missing valid YAML name and description")
    if len(files) > 50:
        errors.append("Upload exceeds 50 files")
    if total > 2_000_000:
        errors.append("Upload exceeds 2 MB")
    return errors, len(files), total


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", default=DEFAULT, type=Path)
    args = parser.parse_args()
    errors, files, total = check(args.root)
    print(f"{files} text files, {total} bytes, {len(errors)} errors")
    for error in errors:
        print(error)
    return bool(errors)


if __name__ == "__main__":
    raise SystemExit(main())
