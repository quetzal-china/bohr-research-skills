"""Source-bound segment review for English to Chinese research translations."""
import argparse
from collections import Counter
import hashlib
from html import escape
import json
from pathlib import Path
import re
import unicodedata as ud
import xml.etree.ElementTree as ET


CITATION = re.compile(r"\[\s*\d+(?:\s*[,–−-]\s*\d+)*\s*\]")
NUMBER = re.compile(r"[+−-]?(?:\d+(?:\.\d+)?|\.\d+)(?:[Ee][−+-]?\d+)?\s*(?:%|kPa|MPa|mV|μm|nm|mm|cm|kg|mg|ms|ppm|ppb|°C|K\b)?")
COMPARISON = re.compile(r"(?:<=|>=|!=|≤|≥|≠|<|>)\s*" + NUMBER.pattern)
SCRIPT = re.compile(r"[\^_]\{[^{}]*\}")
RELATIONS = [
    ("minimum", r"\b(?:minimum|minimal|smallest)\b", r"最小|最少|最低|下限|极小|最短"),
    ("maximum", r"\b(?:maximum|maximal|largest)\b", r"最大|最多|最高|上限|极大|最长"),
    ("not_all", r"\bnot all\b", r"并非(?:所有|全|都)|不全|不都|未必都|非全部"),
    ("not_significant", r"\bnot (?:statistically )?significant\b",
     r"不(?:具有?|具备)?(?:统计(?:学)?(?:意义|显著性)|显著)|无统计|未(?:达|见).*显著|没有统计"),
    ("hedging", r"\b(?:could|might|possibly|suggests?|appears? to)\b", r"可能|也许|或许|可|提示|似乎|有望|看来"),
    ("exception", r"\b(?:except(?:ion)?|apart from|excluding)\b", r"除|例外|不含|不计"),
    ("only", r"\bonly\b", r"仅|只|唯|才"),
    ("lower_bound", r"\bat least\b", r"至少|不低于|不少于|以上|≥|>="),
    ("strict_greater", r"\b(?:larger|greater|more) than\b", r"大于|高于|多于|超过|>(?!=)"),
]


def normalized(v):
    return ud.normalize("NFC", v).replace("％", "%").replace("−", "-").replace("，", ",")


def compact(v):
    return re.sub(r"\s+", "", normalized(v))


def text_hash(source):
    return hashlib.sha256(source.encode("utf8")).hexdigest()


def jats_text(node):
    """Keep literal superscript and subscript roles. Preserve complex formulas as visible review tokens."""
    tag = node.tag.split("}")[-1]
    if tag in {"inline-formula", "disp-formula", "math", "graphic"}:
        return "[[inspect:" + node.get("id", tag) + "]]"
    content = (node.text or "") + "".join(jats_text(child) + (child.tail or "") for child in node)
    if tag in {"sup", "sub"}:
        return ("^{" if tag == "sup" else "_{") + content + "}"
    return content


def load_jats(path):
    """For already authorized local, plain JATS XML; DOCTYPE external definitions are not fetched."""
    raw = path.read_bytes()
    if b"<!ENTITY" in raw.upper():
        raise ValueError("Use a trusted JATS file without custom entity declarations")
    return ET.fromstring(raw)


def raised_digits(blocks):
    """Approximate layout for unrotated PDF spans. Validate against the rendered page."""
    lines=[]
    shifts=[]
    for block in blocks:
        if block.get("type",0)!=0:
            continue
        for line in block["lines"]:
            previous=None
            parts=[]
            for span in line["spans"]:
                t=span["text"]
                if previous and t.isdigit() and span["size"]<.85*previous["size"]:
                    shift=span["origin"][1]-previous["origin"][1]
                    if abs(shift)>=previous["size"]*.12:
                        shifts.append((t,round(shift,2)))
                        t=("^{" if shift<0 else "_{")+t+"}"
                parts.append(t)
                previous=span
            lines.append("".join(parts))
    return "\n".join(lines),shifts


def split_checks(source, target, terms, segment):
    # Source-specific fixed spans can be formulas, literal units, equation labels or codes.
    src, dst = normalized(source), normalized(target)
    flags = []
    for key, regex in [("citation", CITATION), ("number_unit", NUMBER), ("bound_review", COMPARISON), ("script", SCRIPT)]:
        def counts(t):
            return Counter(compact(v) for v in regex.findall(t))
        left, right = counts(src), counts(dst)
        if left != right:
            flags.append(dict(check=key, missing=list((left-right).elements()),
                              additional=list((right-left).elements())))
    for literal in segment.get("fixed", []):
        if not literal or not compact(literal) or compact(literal) not in compact(source):
            raise ValueError(f"Unanchored fixed span: {segment['id']}")
        if compact(target).count(compact(literal)) != compact(source).count(compact(literal)):
            flags.append(dict(check="literal", expected=literal))
    for term in terms:
        if term.get("ids") is not None and segment["id"] not in term["ids"]:
            continue
        expr = r"(?<![A-Za-z0-9_])" + re.escape(term["en"]).replace(r"\ ",r"\s+") + r"(?![A-Za-z0-9_])"
        if re.search(expr, src, 0 if term.get("case_sensitive") else re.I):
            if not any(compact(w) in compact(dst) for w in term["zh"]):
                flags.append(dict(check="term", source=term["en"], expected=term["zh"]))
    for label, eng, chinese in RELATIONS:
        match = re.search(eng, src, re.I)
        if match and not re.search(chinese, dst):
            flags.append(dict(check="scope_review", cue=label, evidence=match[0]))
    if re.search(r"\b(?:not|no|never|neither|without)\b", src, re.I) and not re.search(r"无|不|并非|绝非|非所有|未|没|否|缺|排除", dst):
        flags.append(dict(check="polarity_review"))
    if "[[inspect:" in source:
        flags.append(dict(check="inspect_original"))
    return flags


def review(manifest, drafts):
    segments, terms = manifest["segments"], manifest.get("terms", [])
    if not isinstance(segments, list) or not segments:
        raise ValueError("Provide the complete set of requested source segments")
    for term in terms:
        if not isinstance(term["en"],str) or not term["en"].strip() or not isinstance(term["zh"],list) or not term["zh"] or any(
                not isinstance(t,str) or not t.strip() for t in term["zh"]):
            raise ValueError("Each term requires en and a nonempty zh list")
    def keyed(values):
        result = {}
        for row in values:
            label = row["id"]
            if not isinstance(label,str) or not label.strip() or label in result:
                raise ValueError("Empty or duplicate ID; retain both readings with distinct IDs")
            result[label] = row
        return result
    source, target = keyed(segments), keyed(drafts)
    if any(t.get("ids") is not None and (not isinstance(t["ids"],list) or not set(t["ids"])<=set(source)) for t in terms):
        raise ValueError("Glossary scope refers to an unknown segment")

    result = []
    for label, s in source.items():
        loc, text = s["locator"], s.get("source","")
        if not isinstance(loc,str) or not loc.strip():
            raise ValueError("Missing source locator")
        h = text_hash(text)
        context = text_hash(json.dumps([manifest["document"],loc,text,manifest.get("revision")],ensure_ascii=False,sort_keys=True))
        row = target.get(label,{})
        translation = row.get("zh","")
        if not isinstance(translation,str):
            raise ValueError("Each zh entry must be text")
        flags = []
        if not text.strip():
            flags.append(dict(check="unreadable_source"))
        if not translation.strip():
            flags.append(dict(check="missing_translation"))
        if row and row.get("source_sha256") and row["source_sha256"] != h:
            flags.append(dict(check="source_changed"))
        if row.get("context_sha256") and row["context_sha256"]!=context and not any(f["check"]=="source_changed" for f in flags):
            flags.append(dict(check="origin_changed"))
        if text.strip() and translation.strip():
            flags.extend(split_checks(text,translation,terms,s))
        if row.get("uncertain"):
            flags.append(dict(check="author_query",reason=row["uncertain"]))
        result.append(dict(id=label, locator=loc, source=text, source_sha256=h, context_sha256=context,
                           zh=translation, note=row.get("note",""), review=flags))
    missing = [r["id"] for r in result if not r["zh"].strip()]
    unresolved = [r["id"] for r in result if r["review"]]
    extra = sorted(target.keys()-source.keys())
    return dict(document=manifest["document"], segments=result, terms=terms, missing=missing,
                unresolved=unresolved, unknown_ids=extra, total=len(result),
                status="review" if unresolved or extra else "no_automatic_alert",
                checks_run="Segment-local literal checks and English-to-Chinese cues only. Human scope review required.")


def html(report):
    lines=['<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width">',
           '<title>逐句译稿</title><style>body{max-width:1050px;margin:auto;padding:4vw;font:17px/1.75 system-ui;color:#193839;background:#faf9f5;overflow-wrap:anywhere}article{border-top:1px solid #688;padding:1em 0;break-inside:avoid}div{display:grid;grid-template-columns:1fr 1fr;gap:1.5rem}p{white-space:pre-wrap}small{font-family:monospace}summary{color:#963519}h1{font:600 2em serif}@media(max-width:680px){div{display:block}}@media print{body{font-size:12pt}}</style>',
           '<h1>逐句译稿</h1>',escape(str(report["document"])),
           f'<p>原文 {report["total"]} 段，缺译 {len(report["missing"])} 段，需复核 {len(report["unresolved"])} 段。未触发提示的句子仍须检查主语、否定范围和推断强度。</p>']
    if report["unknown_ids"]:
        lines.append('<p>译稿中多出的编号 '+escape(str(report["unknown_ids"]))+'</p>')
    lines.append('<label><input type="checkbox" onchange="document.body.classList.toggle(\'alerts\',this.checked)">仅显示需复核的句子</label>　勾选的复核状态仅本页有效，请把结论写回译稿。')
    lines.append('<style>.alerts .clear{display:none}article:has(input:checked){background:#e9f1eb}</style>')
    for row in report["segments"]:
        style="check" if row["review"] else "clear"
        data={k:escape(str(v)) for k,v in row.items()}
        lines.append(f'<article class="{style}"><small>{data["id"]} · {data["locator"]}</small><div><p lang="en">{data["source"]}</p><p>{data["zh"] or "〔待译〕"}</p></div>')
        if row["note"]:
            lines.append('<p>译注　'+data["note"]+'</p>')
        if row["review"]:
            lines.append('<details open><summary>回查此处</summary>'+escape(json.dumps(row["review"],ensure_ascii=False))+'</details>')
        lines.append('<label><input type="checkbox">已回读此处</label></article>')
    return "\n".join(lines+["</html>"])


def export(manifest, drafts, dest):
    report=review(manifest,drafts)
    stale={draft["id"]:{k:draft[k] for k in ("source_sha256","context_sha256") if draft.get(k)}
           for draft in drafts if draft.get("zh","").strip() and draft["id"] in report["unresolved"]}
    dest.mkdir(parents=True,exist_ok=False)
    for name,obj in (("review.json",report),("resume.json",[
        {k:row[k] for k in ("id","source_sha256","context_sha256","zh","note")} |
        {"uncertain":next((f["reason"] for f in row["review"] if f["check"]=="author_query"),""),
         **stale.get(row["id"],{})}
        for row in report["segments"]])):
        (dest/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    (dest/"parallel.html").write_text(html(report),encoding="utf8")
    return report


if __name__ == "__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source",type=Path)
    ap.add_argument("draft",type=Path)
    ap.add_argument("output",type=Path)
    args=ap.parse_args()
    try:
        def read(path):
            return json.loads(path.read_text(encoding="utf-8-sig"))
        result=export(read(args.source),read(args.draft),args.output)
    except (ValueError,KeyError,TypeError,OSError) as err:
        ap.exit(2,f"Check input and output paths: {err}\n")
    print(result["status"],"total",result["total"],"missing",result["missing"],"review",result["unresolved"])

