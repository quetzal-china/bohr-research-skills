"""Check the contest's text-only Skill package."""

from pathlib import Path
import re


def main():
    root = Path(__file__).resolve().parents[1] / "skill"
    files = []
    for path in root.rglob("*"):
        if path.is_symlink() or "__pycache__" in path.parts:
            raise SystemExit(f"Invalid package path: {path.relative_to(root)}")
        if not path.is_file():
            continue
        data = path.read_bytes()
        text = data.decode("utf-8")
        if path.suffix not in {".md", ".txt", ".py", ".xml", ".json"} or "\0" in text or len(data) > 500_000:
            raise SystemExit(f"Invalid package file: {path.relative_to(root)}")
        files.append((path.relative_to(root).as_posix(), len(data)))
    count = len(files)
    total = sum(size for _, size in files)
    if count > 50 or total > 2_000_000:
        raise SystemExit("Package exceeds the contest size limits")
    if not {"SKILL.md", "SUBMISSION.md", "GITHUB_URL.txt"}.issubset(dict(files)):
        raise SystemExit("Package root is incomplete")
    skill = (root / "SKILL.md").read_text(encoding="utf-8")
    if not re.match(r"\A---\nname: [a-z][a-z-]+\ndescription: .+\n---\n", skill):
        raise SystemExit("Invalid Skill frontmatter")
    link = (root / "GITHUB_URL.txt").read_text(encoding="utf-8").splitlines()
    if len(link) != 2 or not link[0].startswith("https://github.com/") or link[1] not in dict(files):
        raise SystemExit("Invalid GitHub target fields")
    print(f"PACK CHECK PASSED: {count} UTF-8 text files, {total} bytes")


if __name__ == "__main__":
    main()
