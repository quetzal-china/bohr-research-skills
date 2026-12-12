"""Replay an evidence audit on short excerpts from public NASA and NOAA reports."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


NASA = "around 1.28 degrees Celsius above the agency's 20th century baseline (1951-1980)"
NOAA = "1.29 degrees C)\u00a0above the 20th-century average"
INDICATOR = "within the margin of error: the two years are effectively tied"

SOURCES = {
    "nasa-2024.txt": (
        NASA,
        "https://science.nasa.gov/svs/2024-is-the-warmest-year-on-record-101/",
        "NASA SVS · Jan 10, 2025 · article paragraph after credits",
    ),
    "noaa-2024.txt": (
        NOAA,
        "https://www.noaa.gov/news/2024-was-worlds-warmest-year-on-record",
        "NOAA · Climate by the numbers · first paragraph",
    ),
    "nasa-indicator.txt": (
        INDICATOR,
        "https://science.nasa.gov/earth/explore/earth-indicators/global-temperature/",
        "NASA Earth Indicator · 2025 panel · graph description",
    ),
}


def reference(name):
    quote, url, location = SOURCES[name]
    return {"file": name, "quote": quote, "location": location, "url": url}


def run(directory):
    directory.mkdir(parents=True, exist_ok=True)
    for name, (quote, _, _) in SOURCES.items():
        (directory / name).write_text(quote + "\n", encoding="utf-8")

    # The public NOAA/NASA excerpts are the materials. These are author review notes,
    # not actual reviewer comments, hidden cases, or generated performance comparisons.
    notes = [
        {
            "id": "baseline-comparison", "claim": [reference("noaa-2024.txt")],
            "source": [reference("nasa-2024.txt")],
            "verdict": "partial_support", "severity": "medium",
            "rationale": "Both datasets report positive global anomalies near 1.3 °C. NASA uses 1951–1980 and NOAA uses its 20th-century average.",
            "action": "Retain both agency-specific estimates and name their separate reference periods; avoid treating 0.01 °C as a same-baseline difference.",
        },
        {
            "id": "uncertainty", "claim": [reference("nasa-indicator.txt")],
            "source": [reference("nasa-2024.txt")],
            "verdict": "unresolved_from_selected_source", "severity": "pending",
            "rationale": "The 2024 release predates the 2025 comparison. A resolvable earlier quotation does not support the margin-of-error claim.",
            "action": "Cite the 2025 indicator for its interpretation and obtain the analysis uncertainty documentation if a numerical interval is needed.",
        },
        {
            "id": "direct-source", "claim": [reference("nasa-2024.txt")],
            "source": [reference("nasa-2024.txt")],
            "verdict": "direct_support", "severity": "none",
            "rationale": "Direct citation control. The estimate and reference period occur together in the original NASA release.",
            "action": "Retain the approximation and the reference period.",
        },
    ]
    ledger = directory / "anchors.json"
    ledger.write_text(json.dumps({"rows": notes}, ensure_ascii=False, indent=2), encoding="utf-8")
    report = directory / "anchor-check.json"
    script = Path(__file__).resolve().parents[1] / "skill" / "scripts" / "resolve_anchors.py"
    subprocess.run(
        [sys.executable, str(script), str(ledger), "--root", str(directory), "--out", str(report)],
        check=True,
    )
    checked = json.loads(report.read_text(encoding="utf-8"))["rows"]
    checks_by_id = {check["id"]: check for check in checked}
    for note in notes:
        check = checks_by_id[note["id"]]
        print(f"{note['id']}: {note['verdict']} ({check['anchor_status']})")
    if any(check["anchor_status"] != "resolved" for check in checked):
        raise SystemExit("Public example failed quote readback.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="Keep input excerpts, ledger and anchor report here.")
    args = parser.parse_args()
    if args.out:
        run(args.out)
    else:
        with TemporaryDirectory() as name:
            run(Path(name))


if __name__ == "__main__":
    main()
