"""Run the synthetic example and check the results against hand-calculated values."""

import argparse
import csv
import io
import json
import re
import sys
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skill"))

from clean import run


def demo(output):
    fixture = ROOT / "skill" / "example.csv"
    report = run(fixture, ROOT / "skill" / "example-rules.json", output)
    rows = list(csv.DictReader(io.StringIO((output / "clean.csv").read_text(encoding="utf-8"))))
    ledger = [json.loads(line) for line in (output / "ledger.jsonl").read_text(encoding="utf-8").splitlines()]
    assert report["dispositions"] == {"kept": 6, "duplicate": 1, "key_conflict": 2, "invalid": 1}
    assert len(rows) == report["output_rows"] == 6
    assert rows[2]["nitrate"] == "0"
    assert rows[4]["nitrate"] == "21.1"
    assert ledger[2]["fields"]["nitrate"]["limit"] == "0.05"
    with (output / "measurements.csv").open(encoding="utf-8", newline="") as handle:
        measurements = list(csv.DictReader(handle))
    exact = [Decimal(row["value"]) for row in measurements if row["observation_type"] == "measured"]
    assert exact == [Decimal("0.24"), Decimal("0"), Decimal("21.1")]
    assert measurements[1]["operator"] == "<" and measurements[1]["limit"] == "0.05"
    print(f"Measured nitrate values (mg/L): {', '.join(map(str, exact))}; "
          f"{len(measurements) - len(exact)} records without a measured value.")
    raw_rows = list(csv.reader(io.StringIO(fixture.read_text(encoding="utf-8"))))[1:]
    raw_unique = len({tuple(row) for row in raw_rows})
    print(f"Raw exact-row deduplication keeps {raw_unique} rows; rule-based cleaning keeps {len(rows)}.")
    print(json.dumps(report, ensure_ascii=True, indent=2))


def embed_evidence(output):
    browser = ROOT / "examples" / "evidence.html"
    fixture = json.dumps({
        "ledger": (output / "ledger.jsonl").read_text(encoding="utf-8"),
        "measurements": (output / "measurements.csv").read_text(encoding="utf-8"),
    }, ensure_ascii=True).replace("<", "\\u003c")
    source, count = re.subn(
        r'(<script type="application/json" id="fixture">).*?(</script>)',
        lambda match: match[1] + fixture + match[2],
        browser.read_text(encoding="utf-8"), flags=re.S,
    )
    if count != 1:
        raise ValueError("expected one embedded fixture in evidence.html")
    with browser.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(source)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--embed-evidence", action="store_true", help="Refresh the HTML's bundled sample.")
    args = parser.parse_args()
    if args.out:
        demo(args.out)
        if args.embed_evidence:
            embed_evidence(args.out)
    else:
        with TemporaryDirectory() as temporary:
            output = Path(temporary) / "run"
            demo(output)
            if args.embed_evidence:
                embed_evidence(output)
