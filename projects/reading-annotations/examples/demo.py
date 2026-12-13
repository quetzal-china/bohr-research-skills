"""Walk through an arXiv version change using short excerpts or the two PDFs."""
import argparse
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skill/scripts"))
from ledger import build, clean, digest, find, locate, pdf


def check_original(path, version, score):
    """Read each claim back from its page before adding any demonstration marks."""
    evidence = {"version": version, "sha256": digest(path),
                "source": f"https://arxiv.org/pdf/1706.03762{version}", "locations": []}
    with pdf.open(path) as doc:
        evidence["original_annotations"] = sum(len(list(page.annots() or [])) for page in doc)
        assert f"1706.03762{version}" in doc[0].get_text()
        assert "Table 2:" in doc[7].get_text() and "EN-FR" in doc[7].get_text()
        texts = [clean(doc[i].get_text()) if i in (0, 7) else "" for i in range(8)]
        for page, label, quote in (
            (1, "abstract", f"BLEU score of {score}"),
            (8, "Table 2 / EN-FR", f"Transformer (big) 28.4 {score}"),
            (8, "body", "BLEU score of 41.0"),
        ):
            hits = locate(texts, quote, page)
            assert len(hits) == 1, (version, page, quote, hits)
            evidence["locations"].append({"section": label, "quote": quote,
                                          "page": page, "offset": hits[0]["offset"]})
        assert bool(locate(texts, "BLEU score of 41.0", 1)) == (version == "v1")
        evidence["table_body_conflict"] = score != "41.0"
    return evidence


def demo(folder, pdf_dir=None):
    incoming = folder / "input"
    incoming.mkdir(parents=True)
    records = []
    originals = []
    for version, score in (("v1", "41.0"), ("v7", "41.8")):
        quote = f"BLEU score of {score}"
        if pdf_dir:
            path = incoming / f"{version}.pdf"
            source = pdf_dir / path.name
            originals.append(check_original(source, version, score))
            if version == "v1":
                with pdf.open(source) as doc:
                    page = doc[0]
                    annot = page.add_highlight_annot(page.search_for(quote, quads=True))
                    annot.set_info(content="Demo: compare EN-FR in the two abstracts.")
                    annot.update()
                    doc.save(path)
            else:
                shutil.copyfile(source, path)
        else:
            path = incoming / f"{version}.txt"
            path.write_text(quote, encoding="utf-8")
        records.append({"type": "reading_note", "path": path.name, "page": 1,
                        "url": f"https://arxiv.org/abs/1706.03762{version}", "sha256": digest(path),
                        "quote": quote, "note": "英法翻译在本版首页摘要报告多少？",
                        "tags": ["英法", "摘要", version]})
    # A stale sidecar remains in the collection after replacement of its target.
    records.append(dict(records[0], path=records[1]["path"]))
    if pdf_dir:
        (folder / "originals.json").write_text(json.dumps(originals, indent=2), encoding="utf-8")
        for location in originals[1]["locations"][1:]:
            records.append(dict(records[1], page=8, quote=location["quote"].split()[-1],
                                note="英法翻译的表格与正文数字冲突，引用时须注明位置。",
                                tags=["英法", "v7", "冲突", location["section"]]))
    shutil.copyfile(incoming / records[0]["path"], incoming / "copy.bin")
    marks = folder / "marks.json"
    marks.write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")
    ledger = build(incoming, folder / "out", marks)
    original = list(find(ledger, ["摘要", "英法", "41.0"]))
    revised = list(find(ledger, ["摘要", "英法", "41.8"]))
    assert len(original) == len(revised) == 1
    assert original[0]["path"] == records[0]["path"] and len(original[0]["aliases"]) == 2
    assert revised[0]["path"] == records[1]["path"]
    assert [a["anchor"] for a in ledger["annotations"] if a["anchor"] != "anchored"] == ["version_changed"]
    if pdf_dir:
        native = list(find(ledger, ["Highlight"]))
        assert len(native) == 1 and native[0]["quote"] == records[0]["quote"], ledger["annotations"][0]
        conflict = list(find(ledger, ["v7", "冲突"], page=8))
        assert len(conflict) == 2 and all(a["page"] == 8 for a in conflict)
        assert {a["quote"].split()[-1] for a in conflict} == {"41.0", "41.8"}
        stale = next(a for a in ledger["annotations"] if a["anchor"] == "version_changed")
        assert stale["matches"] == []  # The same phrase on another page cannot rescue this anchor.
    print(json.dumps({"pdf": bool(pdf_dir), "abstract_v1_v7": [a["quote"] for a in original + revised],
                      "all_abstract_exports_with_41.0": sum("41.0" in e["quote"] and e["page"] == 1 for e in records),
                      "anchored_abstract_exports_with_41.0": len(original),
                      "v7_page8_table_body_conflict": originals[1]["table_body_conflict"] if pdf_dir else None,
                      "review": ledger["review"]}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf-dir", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
        demo(args.out, args.pdf_dir)
    else:
        with TemporaryDirectory() as tmp:
            demo(Path(tmp), args.pdf_dir)
