"""Build the editable ozone figures and verify them by independent arithmetic."""

import argparse
import csv
import hashlib
import json
import math
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "examples" / "airquality.csv"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def demo(output):
    output.mkdir(parents=True, exist_ok=True)
    with SOURCE.open(encoding="utf-8", newline="") as handle:
        original = list(csv.DictReader(handle))
    assert len(original) == 153
    with TemporaryDirectory() as directory:
        normalized = Path(directory) / "ozone.csv"
        with normalized.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(["source_row", "date", "month", "ozone"])
            for row in original:
                observed_date = date(1973, int(row["Month"]), int(row["Day"]))
                writer.writerow([row["rownames"], observed_date.isoformat(), MONTHS[observed_date.month - 1], row["Ozone"]])
        for view, mode, x, xlabel, title in [
            ("daily", "time", "date", "Date in 1973 (MM-DD)", "Daily ozone at Roosevelt Island"),
            ("monthly", "group", "month", "Month in 1973", "Ozone by month at Roosevelt Island"),
            ("misleading", "time", "date", "Date in 1973 (MM-DD)", "A line across dates without ozone measurements"),
        ]:
            args = [sys.executable, "-B", str(ROOT / "skill" / "plot.py"), str(normalized), str(output / view),
                    "--mode", mode, "--x", x, "--y", "ozone", "--key", "source_row",
                    "--title", title, "--xlabel", xlabel, "--ylabel", "Ozone (ppb)"]
            if view == "misleading":
                args.append("--counterexample")
            subprocess.run(args, check=True)
        (output / "ozone.csv").write_bytes(normalized.read_bytes())

    daily, monthly, bad = [json.loads((output / view / "evidence.json").read_text(encoding="utf-8"))
                           for view in ("daily", "monthly", "misleading")]
    observations = {row["rownames"]: int(row["Ozone"]) for row in original if row["Ozone"]}
    assert len(observations) == 116 and len(daily["excluded_lines"]) == 37
    daily_points = [mark for mark in daily["marks"] if mark["kind"] == "point"]
    assert {mark["keys"][0]: mark["y"] for mark in daily_points} == observations
    assert not any(mark.get("bridges_gap") for mark in daily["marks"])
    false_links = [mark for mark in bad["marks"] if mark.get("bridges_gap")]
    independently_counted = [(int(b), int(a)) for a, b in zip(observations, list(observations)[1:]) if int(b) - int(a) > 1]
    assert len(false_links) == len(independently_counted)
    assert max(mark["elapsed_days"] - 1 for mark in false_links) == 10
    june = [observations[row["rownames"]] for row in original if row["Month"] == "6" and row["rownames"] in observations]
    mean = sum(june) / len(june)
    sd = math.sqrt(sum((value - mean) ** 2 for value in june) / (len(june) - 1))
    june_mark = next(mark for mark in monthly["marks"] if mark["x"] == "Jun")
    assert june_mark["n"] == 9 and june_mark["total"] == 30
    assert math.isclose(mean, june_mark["y"]) and math.isclose(sd, june_mark["sd"])
    svg = ET.parse(output / "monthly" / "figure.svg").getroot()
    group = next(node for node in svg if node.get("id") == june_mark["id"])
    mean_y = float(group.find("{*}polygon").get("points").split()[0].split(",")[1]) + 5
    _, top, _, bottom = monthly["scale"]["plot_box"]
    low, high = monthly["scale"]["y_limits"]
    assert math.isclose(low + (bottom - mean_y) * (high - low) / (bottom - top), mean, abs_tol=.0001)
    assert daily["input_sha256"] == hashlib.sha256((output / "ozone.csv").read_bytes()).hexdigest()
    print(f"Independent check: 116 observed, 37 missing; {len(false_links)} false bridges, largest covers 10 missing days.")
    print(f"June: {len(june)}/30; mean {mean:.3f} ppb; sample SD {sd:.3f} ppb; SVG position round-trips.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    demo(parser.parse_args().out)
