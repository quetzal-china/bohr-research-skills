"""Check the Harbor Skill submission as a directory of UTF-8 files."""

import argparse
import re
from pathlib import Path
from urllib.parse import urlsplit


def check(package):
    files = []
    for path in sorted(package.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"Symlinks are unsupported: {path}")
        if path.is_file():
            files.append(path)
    required = ("SKILL.md", "REPLAY.md", "SUBMISSION.md", "GITHUB_URL.txt", "scripts/replay.py")
    names = {path.relative_to(package).as_posix() for path in files}
    missing = set(required) - names
    if missing:
        raise ValueError(f"Missing files: {', '.join(sorted(missing))}")

    total = 0
    for path in files:
        data = path.read_bytes()
        if len(data) > 500_000 or "\0" in data.decode("utf-8"):
            raise ValueError(f"File is binary or larger than 500KB: {path}")
        total += len(data)
    if len(files) > 50 or total > 2_000_000:
        raise ValueError("Skill exceeds the Harbor package budget")

    body = (package / "SKILL.md").read_text(encoding="utf-8")
    match = re.match(r"^---\n(.*?)\n---\n", body, re.S)
    if not match or not re.search(r"^name: [a-z][a-z0-9-]+$", match[1], re.M):
        raise ValueError("Invalid Skill frontmatter or name")
    if not re.search(r"^description: \S.+$", match[1], re.M):
        raise ValueError("Skill description is required")
    links = (package / "GITHUB_URL.txt").read_text(encoding="utf-8").splitlines()
    url = urlsplit(links[0]) if links else None
    if not url or url.scheme != "https" or url.netloc != "github.com" or len(url.path.split("/")) < 3:
        raise ValueError("A GitHub project URL is required")
    return len(files), total


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", nargs="?", type=Path, default=Path(__file__).resolve().parents[1] / "skill")
    args = parser.parse_args()
    try:
        count, size = check(args.package)
    except (OSError, ValueError) as error:
        parser.exit(1, f"FAIL {error}\n")
    print(f"PASS {count} UTF-8 files, {size} bytes. GitHub URL syntax checked locally.")
