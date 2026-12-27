#!/usr/bin/env python3
"""Validate that skill/ meets all packaging & safety constraints.

Checks:
1. Only UTF-8 text files under skill/ (no binaries, PNG/PDF/pyc/__pycache__/symlinks).
2. File count <= 50, each file <= 500 KB, total size <= 2 MB.
3. Required root files: SKILL.md (valid YAML frontmatter with name & description, <= 250 lines),
   SUBMISSION.md (contains 好任务 / 好作品 / 好效果 headings), GITHUB_URL.txt (https://github.com/...).
4. Static scan of skill/**/*.py: no forbidden imports (cv2, tifffile, skimage / scikit-image).
5. Secret/credential and private local path pattern scan across all files in skill/.
"""
import ast
import os
import re
import sys

SKILL_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "skill"))
MAX_FILES = 50
MAX_FILE_BYTES = 500 * 1024
MAX_TOTAL_BYTES = 2 * 1024 * 1024
ALLOWED_EXTS = {
    ".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".csv",
    ".tex", ".py", ".sh", ".js", ".html", ".css", ".svg",
}
FORBIDDEN_DIRS = {"__pycache__", ".pytest_cache", ".git", "node_modules"}
FORBIDDEN_IMPORTS = {"cv2", "tifffile", "skimage"}
SECRET_PATTERNS = [
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"AIza[0-9A-Za-z\-_]{30,}"),
    re.compile(r"(?i)(PLAYGROUND_TOKEN|API_KEY|SECRET_KEY|PASSWORD)\s*[:=]\s*['\"][^'\"]{8,}['\"]"),
    re.compile(r"(?i)_private[/\\]"),
    re.compile(r"(?i)[A-Z]:\\(?:Users|Documents)"),
]


def check_frontmatter(skill_md_text: str) -> tuple[bool, str]:
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", skill_md_text, flags=re.S)
    if not m:
        return False, "SKILL.md missing YAML frontmatter (--- ... ---)"
    fm = m.group(1)
    has_name = bool(re.search(r"(?m)^name\s*:\s*\S+", fm))
    has_desc = bool(re.search(r"(?m)^description\s*:\s*\S+", fm))
    if not has_name or not has_desc:
        return False, "SKILL.md frontmatter must contain non-empty 'name' and 'description'"
    return True, "ok"


def check_forbidden_imports(py_path: str, src: str) -> tuple[bool, str]:
    tree = ast.parse(src, py_path)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for al in node.names:
                root_mod = al.name.split(".")[0]
                if root_mod in FORBIDDEN_IMPORTS:
                    return False, f"forbidden import {al.name} in {py_path}"
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                root_mod = node.module.split(".")[0]
                if root_mod in FORBIDDEN_IMPORTS:
                    return False, f"forbidden from {node.module} import in {py_path}"
    return True, "ok"


def main() -> int:
    errors: list[str] = []
    if not os.path.isdir(SKILL_DIR):
        print("FAIL: skill/ directory not found at", SKILL_DIR)
        return 1

    files: list[tuple[str, int, str]] = []
    total_bytes = 0

    for root, dirs, fnames in os.walk(SKILL_DIR):
        for d in list(dirs):
            dp = os.path.join(root, d)
            if os.path.islink(dp):
                errors.append(f"symlink directory forbidden: {dp}")
            if d in FORBIDDEN_DIRS:
                errors.append(f"forbidden directory inside skill/: {dp}")
        for fn in sorted(fnames):
            fp = os.path.join(root, fn)
            rel = os.path.relpath(fp, SKILL_DIR).replace("\\", "/")
            if os.path.islink(fp):
                errors.append(f"symlink file forbidden: {rel}")
                continue
            ext = os.path.splitext(fn)[1].lower()
            if ext not in ALLOWED_EXTS and fn != "LICENSE":
                errors.append(f"disallowed file extension in skill/: {rel}")
            sz = os.path.getsize(fp)
            total_bytes += sz
            if sz > MAX_FILE_BYTES:
                errors.append(f"file exceeds 500KB ({sz} bytes): {rel}")
            with open(fp, "rb") as f:
                raw = f.read()
            if b"\x00" in raw:
                errors.append(f"binary NUL byte found in {rel}")
                continue
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError as ex:
                errors.append(f"non-UTF-8 file {rel}: {ex}")
                continue
            for rx in SECRET_PATTERNS:
                if rx.search(text):
                    errors.append(f"forbidden secret/private pattern matched in {rel}: {rx.pattern}")
            if ext == ".py":
                ok_imp, msg = check_forbidden_imports(rel, text)
                if not ok_imp:
                    errors.append(msg)
            files.append((rel, sz, text))

    if len(files) > MAX_FILES:
        errors.append(f"file count {len(files)} exceeds limit {MAX_FILES}")
    if total_bytes > MAX_TOTAL_BYTES:
        errors.append(f"total size {total_bytes} bytes exceeds 2MB limit")

    by_rel = {rel: text for rel, _, text in files}

    if "SKILL.md" not in by_rel:
        errors.append("missing skill/SKILL.md")
    else:
        ok_fm, msg = check_frontmatter(by_rel["SKILL.md"])
        if not ok_fm:
            errors.append(msg)
        line_count = len(by_rel["SKILL.md"].splitlines())
        if line_count > 250:
            errors.append(f"SKILL.md too long ({line_count} lines > 250)")

    if "SUBMISSION.md" not in by_rel:
        errors.append("missing skill/SUBMISSION.md")
    else:
        sub = by_rel["SUBMISSION.md"]
        for heading in ("好任务", "好作品", "好效果"):
            if heading not in sub:
                errors.append(f"SUBMISSION.md missing required section: {heading}")

    if "GITHUB_URL.txt" not in by_rel:
        errors.append("missing skill/GITHUB_URL.txt")
    else:
        lines = by_rel["GITHUB_URL.txt"].strip().splitlines()
        first_line = lines[0].strip() if lines else ""
        if not first_line.startswith("https://github.com/"):
            errors.append("GITHUB_URL.txt first line must be a https://github.com/... URL")

    if "make_figure.py" not in by_rel:
        errors.append("missing skill/make_figure.py")

    print(f"PACK_CHECK skill/ files={len(files)} total_bytes={total_bytes} ({total_bytes / 1024.0:.1f} KB)")
    for rel, sz, _ in files:
        print(f"  - {rel:<45s} {sz:6d} B")
    if errors:
        print(f"PACK_CHECK FAIL ({len(errors)} issue(s)):")
        for e in errors:
            print("  *", e)
        return 1
    print("PACK_CHECK PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
