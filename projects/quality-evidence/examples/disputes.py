"""Walk through two AI appraisal disagreements and one new source anchor."""
from pathlib import Path
from copy import deepcopy
import json
from demo import HERE, review


def reconcile(initial):
    """Only contested checks are replayed. Earlier labels are retained in the input."""
    paired = deepcopy(initial)
    # Paraphrases of the second critical reading. Source locations mapped by the example author.
    paired["votes"].extend([
        {"reviewer": "second-ai", "check": "3", "status": "unknown", "anchors": [],
         "why": "第 8 页提示 RTE 开发集和统计量，但给出的摘录没有明确绑定评价指标。",
         "need": "查看数据集和评价定义。"},
        {"reviewer": "second-ai", "check": "6", "status": "unknown", "anchors": [],
         "why": "所提方法的早停规则不能证明每一行都使用相同预算。",
         "need": "对照各行训练、早停和调参记录。"}
    ])
    before = review(paired)
    update = deepcopy(paired)
    doc = update["document"]
    key = "p3/3.1/RTE 指标定义"
    doc["units"][key] = "Accuracy"
    update["votes"][2]["anchors"].append({"doc": doc["id"], "version": doc["version"],
                                           "locator": key, "quote": doc["units"][key]})
    update["votes"][2]["why"] = "第 3 页定义 RTE 用准确率。第 8 页同一行数值之差按原表点数报告，未另行推断尺度。"
    update["decisions"] = [{"check": "3", "by": "example-author", "select": "illustrative-reading",
                            "reason": "补查第 3 页指标定义与第 8 页数据集表头。"}]
    after = review(update)
    assert before["protocol_sha256"] == after["protocol_sha256"]
    assert before["document_sha256"] != after["document_sha256"]
    assert before["rows"][2]["status"] == before["rows"][5]["status"] == "unknown"
    assert after["rows"][2]["status"] == "supported"
    assert after["rows"][5]["status"] == "unknown"
    return before, after, doc


if __name__ == "__main__":
    import argparse
    from demo import verify_pdf
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf-dir", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    original = json.loads((HERE / "evidence.json").read_text(encoding="utf8"))[-1]
    old, new, evidence = reconcile(original)
    if args.pdf_dir:
        total = verify_pdf(evidence, args.pdf_dir)
        import pymupdf
        with pymupdf.open(args.pdf_dir / "mosbach.pdf") as doc:
            line = " ".join(doc[2].get_text().split())
            assert "Accuracy is used to measure performance on RTE." in line
        print("Page 3 RTE definition verified", total, "location checks with the added definition")
    if args.out:
        with args.out.open("x", encoding="utf8") as f:
            json.dump({"first": old, "updated": new}, f, ensure_ascii=False, indent=2)
    for index in [2, 5]:
        a, b = old["rows"][index], new["rows"][index]
        print(a["check"]["dimension"], a["status"], "->", b["status"], b["flags"])

