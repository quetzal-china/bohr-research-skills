"""Offline replay of three source-limited literature appraisals."""
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
import argparse
import json
import sys
import hashlib
import unicodedata
import re

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "skill"))
from review import review


def verify_pdf(doc, folder):
    import pymupdf
    path = folder / (doc["id"] + ".pdf")
    if hashlib.sha256(path.read_bytes()).hexdigest() != doc["pdf_sha256"]:
        raise ValueError(f"{path.name}: source revision differs. Inspect before replay.")
    with pymupdf.open(path) as pdf:
        for key, quote in doc["units"].items():
            page = int(key.split("/")[0][1:])
            text = unicodedata.normalize("NFKC", pdf[page - 1].get_text())
            text = " ".join(re.sub(r"(?<=[a-z])-\n(?=[a-z])", "", text).split())
            if text.count(quote) != 1:
                raise ValueError(f"{key}: inspect source or PDF extraction order")
    return len(doc["units"])


def subset(data):
    copy = deepcopy(data)
    doc = copy["document"]
    doc["units"] = {k: v for k, v in doc["units"].items() if k.startswith("p1/")}
    return copy


def counts(report):
    return sum(row["status"] not in ("unknown", "na") for row in report["rows"])


def report_all(cases):
    return [(review(subset(c)), review(c)) for c in cases]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf-dir", type=Path, help="Optional versioned originals, see README")
    parser.add_argument("--out", type=Path, help="Write reports to a new directory")
    args = parser.parse_args()
    cases = json.loads((HERE / "evidence.json").read_text(encoding="utf8"))
    if args.pdf_dir:
        print("original page fragments verified", sum(verify_pdf(c["document"], args.pdf_dir) for c in cases))
    results = report_all(cases)
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
    for before, after in results:
        assert before["protocol_sha256"] == after["protocol_sha256"]
        label = after["source"]["id"]
        print(label, "retained judgments (abstract excerpts / expanded excerpts)",
              counts(before), counts(after), after["grade"])
        if args.out:
            (args.out / (label + ".json")).write_text(
                json.dumps({"abstract_excerpts": before, "expanded_excerpts": after}, ensure_ascii=False, indent=2),
                encoding="utf8")
    assert [(counts(a), counts(b)) for a, b in results] == [(0, 4), (1, 5), (0, 6)]
    _, mean, _, maximum = map(Decimal, cases[-1]["document"]["units"]["p8/表 1 Devlin 行 RTE"].split())
    assert maximum - mean == Decimal("18.8")
    print("RTE development set; maximum minus mean, score points", maximum - mean)
    print("Illustrative readings. Counts measure support for recorded judgments, not human agreement.")


if __name__ == "__main__":
    main()

