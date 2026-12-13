"""Run an offline load-cell comparison and optionally verify its NIST raw source."""
import argparse
import csv
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / "skill/scripts/contrast.py"
SOURCE_HASH = "de60baa5dc66fd804f9316f895bc5aa2b8f791c09d1ecc1ec39f8b199b8c15c7"


def demo(folder, original=None):
    data = HERE / "pontius.csv"
    with data.open(encoding="utf8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 40
    if original:
        raw = original.read_bytes()
        assert hashlib.sha256(raw).hexdigest() == SOURCE_HASH, "Check source bytes/version"
        lines = raw.decode("ascii").splitlines()
        for n, row in enumerate(rows, 61):
            assert lines[n-1].split() == [row["value"], row["x"]]
            assert row["source"] == f"Pontius.dat:L{n}:y"
            assert row["arm"] == ("reference" if n <= 80 else "comparison")
    # Compare data at exactly the same x, independent of the implementation.
    assert [r["x"] for r in rows[:20]] == [r["x"] for r in rows[20:]]
    gaps = [Decimal(b["value"]) - Decimal(a["value"]) for a, b in zip(rows[:20], rows[20:])]
    report = folder / "audit.json"
    subprocess.run([sys.executable, "-B", str(SCRIPT), str(data), str(report)], check=True)
    result = json.loads(report.read_text(encoding="utf8"))
    g, = result["groups"]
    assert result["status"] == "computed" and g["paired_n"] == 20
    assert [Decimal(pair["delta"]) for pair in g["pairs"]] == gaps
    assert g["largest_gap_x"] == ["300000"] and max(map(abs, gaps)) == Decimal("0.00062")
    assert g["review_tail_x"] == [] and g["exceeds_limit_x"] is None
    assert all(t["up"] == 19 for t in g["trends"].values())
    assert g["median_delta"] == "0.000085" and g["mad"] == "0.000215"
    peak = max(rows, key=lambda r: Decimal(r["value"]))
    summary = {
        "original_verified": bool(original), "peak_response_x": peak["x"],
        "largest_gap_x": g["largest_gap_x"], "pairs": len(gaps),
        "gap_at_peak": str(gaps[-1]), "max_abs_gap": str(max(map(abs, gaps))),
        "positive": g["positive_deltas"], "negative": g["negative_deltas"],
        "review_tail_x": g["review_tail_x"], "absolute_limit": g["absolute_limit"],
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--original", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
        demo(args.out, args.original)
    else:
        with tempfile.TemporaryDirectory() as d:
            demo(Path(d), args.original)
