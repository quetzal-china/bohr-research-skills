"""Build the bundled demonstration twice from clean output directories."""

import argparse
import json
from pathlib import Path
import subprocess
import sys


SKILL = Path(__file__).resolve().parents[1]
CASE = SKILL / "examples" / "annulus"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    arguments = [sys.executable, str(SKILL / "scripts" / "build.py"),
                 str(CASE / "main.tex")]
    checks = ["--check", str(CASE / "checks.json"), "--render"]
    reports = []
    for run in ("clean-a", "clean-b"):
        destination = args.out / run
        subprocess.run([*arguments, str(destination), *checks], check=True)
        reports.append(json.loads((destination / "build-report.json").read_text(encoding="utf-8")))
    values = []
    extracted = (args.out / "clean-b" / "main.txt").read_text(encoding="utf-8")
    normalized_rows = {" ".join(line.split()) for line in extracted.splitlines()}
    for name, outer, inner in (("A", 5, 3), ("B", 8, 6)):
        area = (outer + inner) * (outer - inner)
        if f"{name} {outer} {inner} {area}" not in normalized_rows:
            raise SystemExit(f"independently computed row {name} missing from PDF")
        values.append([name, outer, inner, area])
    first, second = (report["pdf"]["sha256"] for report in reports)
    if first != second:
        raise SystemExit("Both builds verified, but PDF bytes differ")
    print(json.dumps({"actual_clean_builds": 2, "pdf_sha256": first,
                      "passes": [len(r["runs"]) for r in reports], "verified_rows": values},
                     indent=2))


if __name__ == "__main__":
    main()
