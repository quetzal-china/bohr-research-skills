"""Check page and column anchors on a local ACL N19-1423 PDF without redistributing it."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skill/scripts"))
from ledger import build, clean, pdf

SHA = "987545ffb087f1ece898142c403a516baeabeb70ce19089397fac6f7db12c3d4"


def sample(source, out):
    if pdf is None:
        raise SystemExit("Install PyMuPDF for this PDF example.")
    if hashlib.sha256(source.read_bytes()).hexdigest() != SHA:
        raise SystemExit("The PDF differs from the checked edition. Review layout before using this example.")
    out.mkdir(parents=True, exist_ok=False)
    folder = out / "input"
    folder.mkdir()
    path = folder / "paper.pdf"
    shutil.copyfile(source, path)
    marks = []
    with pdf.open(path) as doc:
        for page in doc:
            selected = set()
            text = clean(page.get_text())
            for block in page.get_text("blocks"):
                lines = [clean(s) for s in block[4].splitlines() if clean(s)]
                if block[2] - block[0] < 160 or len(lines) < 4:
                    continue
                column = "left" if block[2] < 305 else "right" if block[0] > 303 else None
                if not column or column in selected:
                    continue
                for first, second in zip(lines, lines[1:]):
                    if min(len(first), len(second)) < 28 or not first[-1].isalpha() or not second[0].isalpha():
                        continue
                    quote = first + " " + second
                    if text.count(quote) != 1:
                        continue
                    marks.append(dict(path=path.name, sha256=SHA, quote=quote, page=page.number + 1,
                                      type="demo", tags=[column], url="https://aclanthology.org/N19-1423/"))
                    selected.add(column)
                    break
    records = out / "marks.json"
    records.write_text(json.dumps(marks, indent=2, ensure_ascii=False), encoding="utf-8")
    result = build(folder, out / "index", records)
    positions = set()
    for item in result["annotations"]:
        if item["anchor"] != "anchored":
            continue
        column, = item["export"]["tags"]
        boxes = item["matches"][0]["line_boxes"]
        if len(boxes) == 2 and all(b[2] < 305 if column == "left" else b[0] > 303 for b in boxes):
            positions.add((item["page"], column))
    print(json.dumps({"sampled": len(marks), "two_lines_in_expected_column": len(positions),
                      "review": len(result["review"])}))
    if len(positions) != 32 or len(marks) != 32:
        raise SystemExit("Inspect the recorded boxes, selection and extraction version.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    sample(args.pdf, args.out)
