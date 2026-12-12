"""Render the public materials example, optionally checking live publisher text."""

import argparse
import json
import sys
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

from materials_case import ROOT, packet

sys.path.insert(0, str(ROOT.parent / "skill" / "scripts"))
from assemble import assess, markdown, norm


LIVE_URLS = {
    "ROB": "https://www.nature.com/articles/s41524-023-01012-9",
    "RED": "https://www.nature.com/articles/s41467-023-42992-y",
    "MDH": "https://www.nature.com/articles/s41524-024-01426-z",
    "DISC": "https://arxiv.org/abs/2308.14920",
    "RARE": "https://link.springer.com/article/10.1007/s00339-026-09940-1",
}


class DocumentText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.fragments = []

    def handle_data(self, data):
        self.fragments.append(data)


def verify_live(case):
    for source in case["sources"]:
        if not source["evidence"]:
            continue
        request = urllib.request.Request(LIVE_URLS[source["id"]], headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(request, timeout=20) as response:
            parser = DocumentText()
            parser.feed(response.read().decode("utf-8"))
        content = norm(" ".join(parser.fragments))
        for evidence in source["evidence"]:
            if norm(evidence["quote"]) not in content:
                raise ValueError(f'{source["id"]}/{evidence["id"]} changed or could not be located')
            print(f'Live match {source["id"]}/{evidence["id"]}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT.parent / "demo-output")
    parser.add_argument("--verify-live", action="store_true")
    args = parser.parse_args()
    case = packet()
    if args.verify_live:
        try:
            verify_live(case)
        except (OSError, ValueError, urllib.error.URLError) as error:
            parser.exit(1, f"Public source verification failed: {error}\n")
    result = assess(case, ROOT)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "packet.json").write_text(json.dumps(case, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (args.out / "assessment.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (args.out / "assessment.md").write_text(markdown(result), encoding="utf-8")
    for claim in result["main_result"]["claims"]:
        print(f'{claim["id"]}: {claim["decision"]}')
    print(f'Demo written to {args.out}')


if __name__ == "__main__":
    main()
