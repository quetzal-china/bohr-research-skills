"""Replay a synthetic paired instrument audit and retain both calculations."""
import argparse
import csv
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


def run(directory):
    directory.mkdir(parents=True, exist_ok=True)
    inputs = directory / "synthetic-measurements.csv"
    with inputs.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(("unit", "condition", "repeat", "value"))
        for unit, nominal_change in enumerate((-1.0, 0.4, 0.9, 1.1, 1.5, 2.0), start=1):
            for repeat, readout_noise in enumerate((-0.03, -0.01, 0.01, 0.03), start=1):
                start = 100 + unit * 2 + repeat * 0.1
                writer.writerow((f"S{unit}", "before", repeat, f"{start:.2f}"))
                writer.writerow((f"S{unit}", "after", repeat, f"{start + nominal_change + readout_noise:.2f}"))
    report = directory / "audit.json"
    script = Path(__file__).resolve().parents[1] / "skill" / "scripts" / "audit_paired_units.py"
    subprocess.run([
        sys.executable, str(script), str(inputs), "--out", str(report),
        "--unit-evidence", "Synthetic design: six independent instruments in the demonstration",
        "--repeat-evidence", "Synthetic design: the four readout positions pair within each instrument",
    ], check=True)
    audit = json.loads(report.read_text(encoding="utf-8"))
    with (directory / "per-unit.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=("unit", "n_before", "n_after", "mean_paired_change"), extrasaction="ignore")
        writer.writeheader()
        writer.writerows(audit["unit_table"])

    print("Synthetic engineering example. Change in mV (after minus before).")
    print("Analysis | n contrasts | positive | negative | exact two-sided sign p")
    for key in ("independent_unit_summary", "invalid_repeat_level_sensitivity"):
        row = audit[key]
        print(f"{key} | {row['n_differences']} | {row['positive']} | {row['negative']} | {row['two_sided_sign_p']}")
    print("Four technical readouts share each instrument. The repeat-level p is invalid.")
    print("For a real study request unit allocation, repeat linkage and the fitted model/output.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="Keep measurements, audit and per-unit CSV here.")
    args = parser.parse_args()
    if args.out:
        run(args.out)
    else:
        with TemporaryDirectory() as temp:
            run(Path(temp))


if __name__ == "__main__":
    main()
