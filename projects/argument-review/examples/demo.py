"""OPERA example: check short abstract excerpts against their cited revisions."""
from argparse import ArgumentParser
from html.parser import HTMLParser
from pathlib import Path
import json
import sys
from tempfile import TemporaryDirectory
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skill/scripts"))
from anchor import audit

URL = "https://arxiv.org/abs/1109.4897"
EXCERPTS = {
    "v1": r"of (60.7 $\pm$ 6.9 (stat.) $\pm$ 7.4 (sys.)) ns was measured.",
    "v4": "of (6.5 +/- 7.4(stat.)((+8.3)(-8.0)sys.))ns was measured",
}
SHARED = "baseline of about 730 km"


class Abstract(HTMLParser):
    def __init__(self):
        super().__init__()
        self.active = False
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag == "blockquote" and "abstract" in dict(attrs).get("class", "").split():
            self.active = True

    def handle_data(self, data):
        if self.active:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag == "blockquote":
            self.active = False


def fetch(version):
    parser = Abstract()
    with urlopen(URL + version, timeout=15) as response:
        parser.feed(response.read().decode("utf-8"))
    return "".join(parser.parts)


def demo(folder, live=False):
    texts = {}
    sources = {}
    for v, fragment in EXCERPTS.items():
        texts[v] = fetch(v) if live else SHARED + "\n…\n" + fragment
        filename = v + ".txt"
        (folder / filename).write_text(texts[v], encoding="utf-8")
        sources[v] = {"file": filename, "origin": URL + v + " Abstract"}
    # The two crossed pairs test attribution, not a defect in the paper.
    checks = []
    for target in texts:
        for original, fragment in EXCERPTS.items():
            checks.append({
                "id": original + "_in_" + target, "status": "pass",
                "anchors": [{"source": target, "quote": fragment}],
            })
        checks.append({"id": "common_in_" + target, "status": "pass",
                       "anchors": [{"source": target, "quote": SHARED}]})
    spec = {"case_id": "opera-revisions", "scope": "abstracts" if live else "short excerpts",
            "sources": sources, "checks": checks}
    report = audit(spec, folder)
    for check in report["checks"]:
        quote = check["anchors"][0]["quote"]
        check["also_found_in"] = [v for v, text in texts.items() if quote in text]
    assert set(report["needs_review"]) == {"v4_in_v1", "v1_in_v4"}
    assert all(len(x["also_found_in"]) == (2 if x["id"].startswith("common") else 1)
               for x in report["checks"])
    report["interpretation"] = (
        "The timing estimates differ between revisions. The shared baseline alone does not "
        "identify a revision. Do not treat the two abstracts as conflicting passages in one paper."
    )
    return report


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Fetch both public abstracts from arXiv")
    parser.add_argument("--out", type=Path, help="New local directory for the evidence")
    args = parser.parse_args()
    if args.out:
        args.out.mkdir(exist_ok=False, parents=True)
        result = demo(args.out, args.live)
        (args.out / "anchors.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        with TemporaryDirectory() as d:
            result = demo(Path(d), args.live)
    print(json.dumps({"scope": result["scope"], "pairs": len(result["checks"]),
                      "pending": result["needs_review"], "interpretation": result["interpretation"]}, indent=2))
