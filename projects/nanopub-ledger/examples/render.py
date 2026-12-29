"""Generate the self-contained result viewer without distributing the source PDFs."""
from pathlib import Path
import json
import sys
import tempfile
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"skill"))
from emit import write

HTML="""<!doctype html><html lang="zh-Hans"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>同一个 1.148 · 两个独立断言</title>
<style>
*{box-sizing:border-box}body{margin:0 auto;padding:clamp(16px,4vw,56px);max-width:1100px;background:#f4f1ea;color:#142f34;font:16px/1.65 system-ui,sans-serif;font-variant-numeric:tabular-nums}
header{border-bottom:2px solid #183a40;display:flex;justify-content:space-between;gap:1em;flex-wrap:wrap;padding-bottom:.8em;font:600 14px monospace}
h1{font:600 clamp(30px,4.2vw,54px)/1.3 "Songti SC",serif;margin:27px 0 15px}p{margin:.5em 0 1em}
.controls{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:18px 0}legend{font-weight:bold}
button,select{background:transparent;font:inherit;color:inherit;padding:7px 14px;border:1px solid #91a2a2;cursor:pointer}
button[aria-pressed=true]{background:#14393f;color:white}button:hover,button:focus-visible{outline:2px solid #af5735}
main{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin-top:12px}article{min-width:0;border-top:3px solid #1c6969;padding:16px;background:#e4eeea}
article+article{border-color:#a14d26;background:#f0e4d9}h2{font-size:21px;margin:0}h3{font-size:16px;margin:15px 0 0}
strong{font-size:32px;display:inline-block;margin-right:8px}summary{cursor:pointer}
code,pre{font:13px/1.55 monospace;white-space:pre-wrap;overflow-wrap:anywhere}pre{background:#fff;padding:12px;max-height:320px;overflow:auto}
small{display:block;overflow-wrap:anywhere}a{color:#124e59}
#note{border-left:4px solid #a14d26;padding:6px 12px;margin-top:20px}
@media(max-width:650px){main{grid-template-columns:1fr}body{font-size:15px}.controls{gap:6px}button{padding:6px 12px}}
</style>
<header><span>TRAPPIST-1 / EVIDENCE</span><span>7 颗行星 · 2 篇论文 · 28 个断言</span></header>
<h1>1.148 表示质量，还是半径？</h1>
<p>在 Grimm 等人的表 2，行星 g 的两个中心值恰好相同。换一个物理量，单位、误差和引用坐标都会改变。点击任一行星或切换原文核对。</p>
<section class="controls"><label for="doc">来源</label><select id="doc"><option value="grimm">Grimm 等 · v1 · 表 2</option><option value="agol">Agol 等 · v2 · 表 6</option></select></section>
<section class="controls" id="planets">行星</section>
<div id="note" aria-live="polite"></div>
<main id="cards"></main>
<p><small>本文按来源保留不同估计。误差项按各表原始方向记录，未将它们转换成统一置信区间。Grimm 表 2 的半径援引 Delrez 等人。目录抄录与论文一致，也不能视为独立实验复现。点击原始页码时需要联网。</small></p>
<script>
const data=PAYLOAD;
const by=id=>document.getElementById(id);
let selected="g";
function add(parent,tag,s){const x=document.createElement(tag);x.textContent=s;parent.append(x);return x}
function render(){
 const key=by("doc").value;
 const rows=data.filter(r=>r.cell.subject==="TRAPPIST-1 "+selected&&r.cell.source===key);
 rows.sort((a,b)=>a.cell.relation.localeCompare(b.cell.relation));
 for(const b of by("planets").querySelectorAll('button'))b.setAttribute("aria-pressed",String(b.textContent===selected));
 const size=new Set(rows.map(r=>r.cell.value)).size;
 by("note").textContent="按文献、行星与中心值去重可得 "+size+" 个键，按物理量拆解可得 2 个独立断言。";
 const container=by('cards');container.replaceChildren();
 rows.forEach(r=>{
  const c=r.cell,s=r.source;
  const part=add(container,'article','');
  add(part,'h2',c.subject+" · "+(c.relation==='mass'?'质量':'半径'));
  const val=add(part,'div','');add(val,'strong',c.value+" "+c.unit);add(val,'span',"−"+c.minus+" / +"+c.plus);
  add(part,'h3','原始单元格');add(part,'code',c.raw);
  add(part,'small',c.locator);
  const link=add(part,'a','打开论文 · '+s.version);link.href=s.url+'#page='+(key==='grimm'?6:21);link.rel='noreferrer';link.target='_blank';
  add(part,'h3','断言标识符');add(part,'small',r.id);
  const det=add(part,'details','');add(det,'summary','核查四图与 N-Quads');
  add(det,'small','Head · 结构与图名　Assertion · 测量　Provenance · 坐标和原文　PublicationInfo · 离线导出者');
  add(det,'pre',r.quads);
  const download=add(det,'a','导出这条记录');download.download=r.file;download.href=URL.createObjectURL(new Blob([r.quads],{type:'application/n-quads'}));
 });
}
for(const letter of 'bcdefgh'){const b=add(by('planets'),'button',letter);b.onclick=()=>{selected=letter;update()}}
function update(){for(const a of by('cards').querySelectorAll('a[download]'))URL.revokeObjectURL(a.href);render()}
by('doc').onchange=update;render();
</script></html>"""


def render():
    with tempfile.TemporaryDirectory() as work:
        folder=Path(work)/"output"
        index=write(json.loads((HERE/"tables.json").read_text(encoding="utf8")),folder)
        for row in index["records"]:
            row["quads"]=(folder/row["file"]).read_text(encoding="utf8")
    data=json.dumps(index["records"],separators=(",",":"),ensure_ascii=False).replace("<","\\u003c")
    return HTML.replace("PAYLOAD",data)


if __name__=="__main__":
    (HERE/"inspect.html").write_text(render(),encoding="utf8",newline="\n")

