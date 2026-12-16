"""Render the five-paper demonstration as one offline file."""
from pathlib import Path
import json
from html import escape
from demo import compare, audit, HERE


def make():
    data = json.loads((HERE/"dye.json").read_text(encoding="utf8"))
    report = compare(data)
    audit(data,report)
    rows = {r["id"]:r for r in report["observations"]}
    intro = """<!doctype html>
<html lang="zh-Hans"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>同一染料，为什么不能直接排名？</title>
<style>
*{box-sizing:border-box}body{max-width:1090px;margin:auto;padding:clamp(16px,4vw,52px);font:16px/1.7 system-ui,sans-serif;color:#172e34;background:#faf9f6;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
header{font:600 13px/1.7 monospace;display:flex;justify-content:space-between;border-bottom:1px solid;padding-bottom:10px}
h1,h2{font-family:"Songti SC",serif;line-height:1.35}h1{font-size:clamp(27px,4vw,44px)}h2{margin-top:1.8em}aside{background:#e7f0ed;padding:14px 20px;border-left:3px solid #126452}
ol{padding-left:1.25em}li{margin-bottom:.5em}.issue{color:#9e4011}
details{margin:.25rem 0;border-bottom:1px solid #bec6c3;padding:.4rem 0}summary{cursor:pointer;padding:5px 0;font-weight:600}
summary:focus-visible,a:focus-visible{outline:3px solid #006f70}a{color:#005e62}small{display:block;margin:16px 0}
.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:20px 0 15px}.grid div{border-top:2px solid #135849;font-size:14px}
.grid b{font-size:33px;display:block;color:#135849}table{border-collapse:collapse;width:100%;font-size:14px}td,th{padding:6px 4px;text-align:left;border-bottom:1px solid #dbe0dc;vertical-align:top}th{background:#e9eeec}
@media(max-width:580px){body{font-size:15px}td,th{font-size:12px}.grid div{font-size:12px}header{font-size:11px}}
</style>
<header><span>TiO₂ / METHYLENE BLUE</span><span>5 篇论文 · 14 条观测</span></header>
<h1>同一染料，为什么不能直接排名？</h1>
<p>14 条记录可以组成 76 个跨论文组合和 15 个同篇组合。逐步收紧跨论文字段后，还剩多少组能直接作差？</p>
<div class="grid"><div><b>36</b>任务、指标、单位与染料一致</div><div><b>3</b>再要求材料名称一致</div><div><b>0</b>再核对光源、浓度、用量与预算</div></div>
<aside>名称相同的三组 TiO₂ 对照，浓度分别写作 50 ppm、40 mg/L 和 5.0 mg/L，照射条件也不同。未确认密度时不能将 ppm 直接换为 mg/L。这里只说明所选记录无法直接合并。</aside>
<h2>两种容易漏掉的冲突</h2>
<ol>
<li><b class="issue">正文顺序与表格相反。</b> 论文 A 的正文写 <a href="#order">NTM1 &gt; NT</a>，表 1 中二者分别为 0.00993 与 0.01058 min⁻¹。按表计算，NT − NTM1 为 +0.03900 h⁻¹。保留两个出处，需核对勘误或原始拟合才可裁决。</li>
<li><b class="issue">数字一致，量纲不同。</b> 论文 D 的摘要与表 3 都写 <a href="#unit-5">0.00037</a> 和 <a href="#unit-9">0.00121</a>。摘要标 min⁻¹，表 3 标 m³/kJ。不能根据相同数字擅改其中一个单位。</li>
</ol>
<h2>还能比较什么？</h2>
<p>仅在给定条件下，论文 E 表 2 的去除率分别为 98.5% 和 95.10%，相差 <b>3.40 个百分点</b>。论文 A 中 NTM2 与 T 的速率常数相差 <b>1.25280 h⁻¹</b>。这些是同文内描述性差值，不能推断显著性或跨研究优势。</p>
<h2>哪些数字进入了比较？</h2>
<p>14 条观测中 10 条从 min⁻¹ 换成 h⁻¹。91 个组合中 47 个单位可对齐。核对全部条件后，82 组分列（90.1%）、7 组待核、2 组可作差。两个有明确顺序的正文主张中有一个逆序。待核的 5 个表内复算只用于检查原表，不进入结论。</p>
<h2>逐行检查原始字段</h2>
<p>展开查看 140 个字段中的 134 个定位和 6 个缺项。编号 @ 后为从 1 起计的 HTML 行与物理单元格，含表头。# 后为摘录序号。下列页面无需联网，点来源才访问原文。</p>
"""
    parts = [intro]
    def link(docid,c):
        pid=c.get("paragraph_id")
        if not pid:
            return escape(c.get("detail",""))
        section=pid.split("#")[0].split("@")[0]
        url=report["sources"][docid]["source"]+"#"+section
        return f'<a href="{escape(url)}" rel="noreferrer" target="_blank">{escape(pid)}</a>'
    for row in rows.values():
        docid=row["source_document_id"]
        data=row["cells"]
        marks=" · 待核" if row["issues"] or row["conflicts"] else ""
        parts.append(f'<details id="row-{escape(row["id"])}"><summary>{escape(row["id"])} · '
                     f'{escape(data["material"]["raw"])} · {escape(data["value"]["raw"])} '
                     f'{escape(data["units"]["raw"])}{marks}</summary>')
        parts.append(f'<small>{docid} · {escape(row["study"])} · {escape(row["version"])}</small>')
        parts.append('<table><tr><th>字段</th><th>原值</th><th>核对口径</th><th>定位或待核原因</th></tr>')
        for key,c in data.items():
            norm=c.get("normalized",c["state"])
            if key in {"units","value"} and row[key if key=="value" else "unit"] is not None:
                norm=row[key if key=="value" else "unit"]
            parts.append(f'<tr><td>{escape(key)}</td><td>{escape(c.get("raw","—"))}</td>'
                         f'<td>{escape(norm)}</td><td>{link(docid,c)}</td></tr>')
        parts.append('</table></details>')
    parts.append('<h2>正文核对</h2>')
    for check in report["claims"]:
        ref=check["evidence"]
        parts.append(f'<p id="{escape(check["id"])}">{escape(ref["raw"])} · '
                     f'{escape(check["status"])} · {link(ref["source_document_id"],ref)}</p>')
    parts.append('<h2>同一篇论文内的 15 个组合</h2><p>左值减右值。标为仅复算的行涉及有争议的数据。其余未对齐的行不计算差值。</p>')
    parts.append('<table><tr><th>左项</th><th>右项</th><th>用途</th><th>差值</th></tr>')
    for pair in report["comparisons"]:
        if pair["scope"] != "within_document":
            continue
        delta=pair.get("arithmetic") or pair.get("audit_only")
        label="可比较" if "arithmetic" in pair else "仅复算" if delta else "分列或待核"
        value=delta["left_minus_right"]+" "+delta["unit"] if delta else "—"
        parts.append("<tr>"+''.join(f"<td>{escape(v)}</td>" for v in
                     [pair["left"],pair["right"],label,value])+"</tr>")
    parts.append("</table>")
    parts.append('<details><summary>所有 91 个组合的比较理由</summary><table><tr><th>左项</th><th>右项</th><th>状态</th><th>原因</th></tr>')
    for pair in report["comparisons"]:
        parts.append("<tr>"+''.join(f"<td>{escape(v)}</td>" for v in
            [pair["left"],pair["right"],pair["status"]," / ".join(pair["reasons"]) or "所列字段已对齐"])+"</tr>")
    parts.append('</table></details><small>数据源与复算路径见 README。每个参数的标准名称由示例整理者标注，位置可回查。结果仅覆盖选定行和字段。</small></html>')
    return "\n".join(parts)


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    with args.output.open("x",encoding="utf8",newline="\n") as f:
        f.write(make())

