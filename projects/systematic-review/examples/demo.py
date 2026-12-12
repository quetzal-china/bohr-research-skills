"""Replay the frozen public source review and verify it with independent SQL."""

import argparse
import json
import sys
from pathlib import Path

from darcy_case import ROOT, packet
from independent_check import verify

sys.path.insert(0, str(ROOT.parent / "skill" / "scripts"))
from review import assemble, render


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT.parent / "demo-output")
    args = parser.parse_args()
    case = packet()
    result = assemble(case)
    independent = verify(case, result)
    args.out.mkdir(parents=True, exist_ok=True)
    for file, data in (("ledger.json", case), ("review.json", result), ("independent-check.json", independent)):
        (args.out / file).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (args.out / "review.md").write_text(render(result), encoding="utf-8")
    print(json.dumps(independent))


if __name__ == "__main__":
    main()
