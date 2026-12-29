"""Same records, three comparison rules. No network unless --live is requested."""
from collections import Counter
from decimal import Decimal
from itertools import combinations
from pathlib import Path
import argparse
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "skill"))
from matrix import compare, write
from source_check import verify


def audit(data, report):
    rows = report["observations"]
    basic = []
    material = []
    for a, b in combinations(rows, 2):
        if a["source_document_id"] == b["source_document_id"]:
            continue
        if not a["unit"] or a["unit"] != b["unit"]:
            continue

        def same(k):
            return a["cells"][k]["normalized"] == b["cells"][k]["normalized"]

        if same("metric") and same("pollutant") and same("task"):
            basic.append([a["id"], b["id"]])
            if same("material"):
                material.append(basic[-1])

    pairs = report["comparisons"]
    cross = [p for p in pairs if p["scope"] == "between_documents"]
    within = [p for p in pairs if p["scope"] == "within_document"]
    aligned = [p for p in within if p["status"] == "aligned"]
    checks = {c["id"]:c["status"] for c in report["claims"]}
    assert checks == {"unit-5":"unit_conflict", "unit-9":"unit_conflict",
                      "order":"order_conflict", "higher":"matches"}
    assert len(cross) == 76 and len(basic) == 36 and len(material) == 3
    assert not any("arithmetic" in p for p in cross)
    assert len(aligned) == 2
    assert report["coverage"] == dict(rows=14, scaled=10, pairs=91, common_unit=47, audit_only=5,
                                     aligned=2, review=7, separate=82, order_checks=2,
                                     order_conflicts=1, unit_conflicts=2)
    assert all(("arithmetic" in p) == (p["status"] == "aligned") for p in pairs)
    assert all("audit_only" not in p for p in cross)
    print("Scaled 10/14, common unit 47/91, reversed order 1/2, separate 82/91, review 7/91, aligned 2/91")
    print("Review-only local checks 5. No pooled values.")
    assert Decimal(aligned[1]["arithmetic"]["left_minus_right"]) == Decimal("3.40")
    assert Decimal(aligned[0]["arithmetic"]["left_minus_right"]) == Decimal("-1.2528")
    audit_count = Counter(c["state"] for r in rows for c in r["cells"].values())
    assert audit_count == {"located":134, "not_checked":2, "unresolved":2, "not_reported":2}
    print("Documents", len(data["documents"]), "observations", len(rows), "anchored cells", audit_count["located"])
    print("Cross-paper pairs", len(cross), "task/metric/unit/dye", len(basic),
          "also material", len(material), "all declared conditions", sum(p["status"] == "aligned" for p in cross))
    print("Same-material pairs held for context:", material)
    print("Claim checks:", checks)
    for p in aligned:
        print("Local arithmetic only", p["left"], "minus", p["right"], p["arithmetic"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--html-dir", type=Path, help="Saved PMC files named PMC<number>.html")
    mode.add_argument("--live", action="store_true", help="Compare to current public PMC HTML")
    parser.add_argument("--out", type=Path, help="New directory for the full comparison")
    args = parser.parse_args()
    packet = HERE / "dye.json"
    data = json.loads(packet.read_text(encoding="utf8"))
    if args.live or args.html_dir:
        assert verify(data, args.html_dir) == 88
        print("88 public text and cell anchors verified")
    report = write(packet, args.out) if args.out else compare(data)
    audit(data, report)


if __name__ == "__main__":
    main()

