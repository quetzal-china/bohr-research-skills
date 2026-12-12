"""Run a synthetic independent-group comparison with unequal repeat counts."""
import argparse
import csv
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

CONTROL = (9, 10, 11, 12)
COMPARISON = (10, 13, 14, 15, 16)


def run(directory):
    directory.mkdir(parents=True, exist_ok=True)
    inputs = directory / "synthetic-independent.csv"
    with inputs.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(("unit", "group", "repeat", "value"))
        for group, values in (("standard", CONTROL), ("candidate", COMPARISON)):
            for index, value in enumerate(values, 1):
                offsets = (-1, 0, 1) if index % 2 else (0,)
                for repeat, offset in enumerate(offsets, 1):
                    writer.writerow((f"{group}-{index}", group, repeat, value + offset))

    report = directory / "audit.json"
    script = Path(__file__).resolve().parents[1] / "skill" / "scripts" / "audit_independent_groups.py"
    subprocess.run([
        sys.executable, str(script), str(inputs), "--out", str(report),
        "--control", "standard", "--comparison", "candidate",
        "--unit-evidence", "Synthetic design: each instrument is an independent unit; repeat readings are technical",
        "--group-evidence", "Synthetic design: each instrument is assigned to precisely one version",
        "--welch-evidence", "Demonstration calculation only; small synthetic groups cannot verify model suitability",
    ], check=True)
    audit = json.loads(report.read_text(encoding="utf-8"))
    with (directory / "per-unit.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=("unit", "group", "repeat_count", "unit_mean"))
        writer.writeheader()
        writer.writerows(audit["unit_table"])
    print("Synthetic independent-group engineering example. Response in mV.")
    print(f"{audit['observations']} measurements, {audit['candidate_units']} independent units")
    print(json.dumps(audit["group_comparison"], indent=2))
    print(audit["inference_status"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.out:
        run(args.out)
    else:
        with TemporaryDirectory() as temp:
            run(Path(temp))


if __name__ == "__main__":
    main()
