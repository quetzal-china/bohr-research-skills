"""Run both recorded lookups and check the expected outcomes."""

import argparse
import json
import subprocess
import sys
from pathlib import Path


EXAMPLES = Path(__file__).resolve().parent
REPLAY = EXAMPLES.parent / "skill" / "scripts" / "replay.py"


def run(manifest_name, output):
    subprocess.run(
        [sys.executable, str(REPLAY), str(EXAMPLES / manifest_name), "--out", str(output)],
        check=True,
    )
    return json.loads(output.read_text(encoding="utf-8"))


def verify(output_dir):
    complete = run("manifest.json", output_dir / "three-source.json")
    degraded = run("manifest-bad-route.json", output_dir / "bad-route.json")
    counts = complete["coverage"]
    lookup = next(
        work for work in complete["works"]
        if work["work_id"] == "doi:10.1371/journal.pone.0265545"
    )
    observed = (complete["status"], counts["input_rows"], counts["unique_works"])
    if observed != ("complete", 4, 2):
        raise ValueError(f"Unexpected three-source result: {observed}")
    if lookup["sources"] != ["crossref", "europepmc", "publisher"]:
        raise ValueError("The known item did not reconcile across all three sources")
    pmcid = lookup["fields"]["pmcid"]["selected"]
    if (pmcid["value"], pmcid["pointer"]) != ("PMC8970383", "/resultList/result/0/pmcid"):
        raise ValueError("Europe PMC identifier or evidence pointer differs from the retained response")
    if degraded["status"] != "partial" or degraded["uncertainty"]["incomplete_query_ids"] != ["europepmc-bad-route"]:
        raise ValueError("The recorded HTTP 404 did not surface as expected")
    print(f"Complete: 4 rows → 2 works from three sources. {output_dir / 'three-source.json'}")
    print(f"Partial: original mis-cased Europe PMC request returned HTTP 404. {output_dir / 'bad-route.json'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=EXAMPLES.parent / "build" / "demo")
    args = parser.parse_args()
    verify(args.out_dir)
