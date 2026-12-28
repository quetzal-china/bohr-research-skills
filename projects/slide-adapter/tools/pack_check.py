"""Validate UTF-8 submission limits and required metadata."""

import re
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / "skill"
REQUIRED = {
    "SKILL.md",
    "SUBMISSION.md",
    "GITHUB_URL.txt",
    "slide_adapter.py",
    "requirements.txt",
    "plan-example.json",
    "source-example.txt",
    "scripts/inspect_inputs.py",
    "scripts/audit_output.py",
    "references/RUBRIC_AND_CHECKLIST.md",
}


def main():
    files = sorted(SKILL.rglob("*"))
    assert not any(path.is_symlink() for path in files)
    files = [path for path in files if path.is_file()]
    assert {path.relative_to(SKILL).as_posix() for path in files} == REQUIRED
    assert len(files) <= 50
    contents = {}
    for path in files:
        raw = path.read_bytes()
        assert b"\x00" not in raw and len(raw) <= 500_000
        contents[path.relative_to(SKILL).as_posix()] = raw.decode("utf-8")
    assert sum(path.stat().st_size for path in files) <= 2_000_000
    assert re.match(r"---\nname: [a-z0-9-]+\ndescription: .+\n---\n", contents["SKILL.md"])
    public_url, entrypoint = contents["GITHUB_URL.txt"].splitlines()
    assert public_url.startswith("https://github.com/") and entrypoint in REQUIRED
    assert all(title in contents["SUBMISSION.md"] for title in ("好任务", "好作品", "好效果"))
    print(f"pack_check PASS, {len(files)} UTF-8 files")


if __name__ == "__main__":
    main()
