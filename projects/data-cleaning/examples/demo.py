"""Run the synthetic example and check the results against hand-calculated values."""

import argparse
import csv
import io
import json
import sys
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
    raw_rows = list(csv.reader(io.StringIO(fixture.read_text(encoding="utf-8"))))[1:]
    raw_unique = len({tuple(row) for row in raw_rows})
    print(f"Raw exact-row deduplication keeps {raw_unique} rows; rule-based cleaning keeps {len(rows)}.")
    print(json.dumps(report, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.out:
        demo(args.out)
    else:
        with TemporaryDirectory() as temporary:
            demo(Path(temporary) / "run")
