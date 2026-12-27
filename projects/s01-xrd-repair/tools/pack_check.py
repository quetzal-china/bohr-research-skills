#!/usr/bin/env python3
"""Validate S01 XRD repair skill package structure, size limits, and cleanliness."""

from __future__ import annotations

import pathlib
import re
import sys

MAX_FILES = 50
MAX_FILE_BYTES = 500 * 1024
MAX_TOTAL_BYTES = 2 * 1024 * 1024

FORBIDDEN_PATTERNS = [
    re.compile(r"[A-Za-z]:\\"),
    re.compile(r"C:/Users", re.IGNORECASE),
    re.compile(r"_private[/\\]", re.IGNORECASE),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
]

REQUIRED_FILES = [
    "skill/fix_figure.py",
    "skill/SKILL.md",
    "skill/SUBMISSION.md",
    "skill/GITHUB_URL.txt",
    "tests/test_s01.py",
    "tools/pack_check.py",
    "README.md",
]

EXPECTED_GITHUB_URL_RE = re.compile(
    r"^https://github\.com/quetzal-china/bohr-research-skills/tree/[^\s]+/projects/s01-xrd-repair$"
)


def check_package(root: pathlib.Path) -> list[str]:
    errors: list[str] = []

    for rel in REQUIRED_FILES:
        if not (root / rel).is_file():
            errors.append(f"Missing required file: {rel}")

    files = [
        p for p in root.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and ".pytest_cache" not in p.parts
    ]
    if len(files) > MAX_FILES:
        errors.append(f"Too many files: {len(files)} > {MAX_FILES}")

    total_bytes = 0
    for fpath in sorted(files):
        rel_str = fpath.relative_to(root).as_posix()
        size = fpath.stat().st_size
        total_bytes += size
        if size > MAX_FILE_BYTES:
            errors.append(f"File exceeds 500KB limit: {rel_str} ({size} bytes)")
        try:
            text = fpath.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            errors.append(f"Non-UTF-8 or binary file not allowed: {rel_str}")
            continue

        # Skip forbidden pattern self-definitions inside pack_check.py
        if rel_str != "tools/pack_check.py":
            for pat in FORBIDDEN_PATTERNS:
                m = pat.search(text)
                if m:
                    errors.append(f"Forbidden private pattern {m.group(0)!r} found in {rel_str}")

    if total_bytes > MAX_TOTAL_BYTES:
        errors.append(f"Total size exceeds 2MB limit: {total_bytes} bytes")

    # Validate SKILL.md frontmatter & line count
    skill_md = root / "skill/SKILL.md"
    if skill_md.is_file():
        lines = skill_md.read_text(encoding="utf-8").splitlines()
        if len(lines) >= 120:
            errors.append(f"skill/SKILL.md must be < 120 lines (got {len(lines)})")
        if not lines or lines[0].strip() != "---":
            errors.append("skill/SKILL.md missing opening YAML frontmatter '---'")
        else:
            try:
                end_idx = lines.index("---", 1)
                fm = "\n".join(lines[1:end_idx])
                if not re.search(r"(?m)^name:\s*\S+", fm):
                    errors.append("skill/SKILL.md frontmatter missing 'name'")
                if not re.search(r"(?m)^description:\s*\S+", fm):
                    errors.append("skill/SKILL.md frontmatter missing 'description'")
            except ValueError:
                errors.append("skill/SKILL.md missing closing YAML frontmatter '---'")

    # Validate SUBMISSION.md headings
    sub_md = root / "skill/SUBMISSION.md"
    if sub_md.is_file():
        sub_txt = sub_md.read_text(encoding="utf-8")
        for heading in ("# 好任务", "# 好作品", "# 好效果"):
            if heading not in sub_txt:
                errors.append(f"skill/SUBMISSION.md missing required heading: {heading}")

    # Validate GITHUB_URL.txt
    url_file = root / "skill/GITHUB_URL.txt"
    if url_file.is_file():
        url_lines = [ln.strip() for ln in url_file.read_text(encoding="utf-8").splitlines() if ln.strip()]
        if len(url_lines) != 1 or not EXPECTED_GITHUB_URL_RE.match(url_lines[0]):
            errors.append(f"skill/GITHUB_URL.txt mismatch: got {url_lines!r}")

    return errors


def main() -> int:
    root = pathlib.Path(__file__).resolve().parent.parent
    errs = check_package(root)
    if errs:
        for e in errs:
            print(f"[FAIL] {e}")
        return 1
    files = [
        p for p in root.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and ".pytest_cache" not in p.parts
    ]
    total_kb = sum(p.stat().st_size for p in files) / 1024.0
    print(f"[PASS] Package valid: {len(files)} UTF-8 text files, {total_kb:.1f} KB total.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
