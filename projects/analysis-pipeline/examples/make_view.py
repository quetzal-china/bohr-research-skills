"""Build a single-file readout from the same five-stage analysis. Uses the included UCI data."""
from pathlib import Path
import json
import sys
import argparse
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"skill"))
from workflow import run

TEMPLATE = """<!doctype html>
<html lang="zh-Hans"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>配方与龄期 · 三个分母的实验</title>
<style>
*{box-sizing:border-box}
body{margin:auto;padding:clamp(16px,4vw,48px);max-width:1100px;color:#233635;background:#faf9f5;font:16px/1.66 system-ui,sans-serif;font-variant-numeric:tabular-nums}
header,footer{font-size:13px;border-top:1px solid #233635;padding:12px 0}
header{display:flex;justify-content:space-between;flex-wrap:wrap;letter-spacing:.05em}
h1{font:600 clamp(27px,4vw,42px)/1.35 Georgia,"Songti SC",serif;margin:12px 0}h2{font-size:19px;margin:20px 0 8px}
p{margin:8px 0 16px}button,select{background:#fff;font:inherit;border:1px solid #4c695e;color:inherit;padding:.2em .65em}
button,select,summary{cursor:pointer}
button[aria-pressed=true]{background:#244943;color:white}a{color:#086a63}
nav{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
#bars{border-bottom:1px solid #789;padding:10px 0}
.line{display:grid;grid-template-columns:140px 1fr 106px;align-items:center;gap:10px;min-height:58px;border-top:1px solid #bdcbc5}
.line output{text-align:right;font-weight:700}
.track{height:28px;position:relative;background:linear-gradient(to right,transparent 49.8%,#627771 49.8%,#627771 50.2%,transparent 50.2%)}
.track i{position:absolute;height:8px;top:10px}
.small{font-size:14px;color:#435653}aside{padding:16px 18px;background:#e4eeeb;border-left:3px solid #185b57}
table{width:100%;text-align:right;font-size:14px;border-collapse:collapse}
th,td{border-bottom:1px solid #cbd0ca;padding:.35em .25em;overflow-wrap:anywhere}
td:first-child,th:first-child{text-align:left}
#detail{min-height:150px}
#records{max-height:340px;overflow:auto}
footer{margin-top:20px}summary{font-weight:650}button:focus-visible{outline:3px solid #d09041}
@media(max-width:540px){.line{grid-template-columns:95px 1fr 75px;gap:5px;font-size:14px}table{font-size:13px}body{font-size:15px}nav{gap:6px}button{padding:.3em .45em}label{display:block}#detail table{table-layout:fixed}#detail th:first-child{width:27%}#detail th{white-space:pre-line}}
</style>
<header><span>UCI · CONCRETE / 1,030 ROWS</span><span>组均值与共同配方</span></header>
<h1 id="title">分母变了，方向也会变吗？</h1>
<p>选两个龄期，比较第二组减第一组的抗压强度均值差。七种成分记录值全部相同才算同一配方。每条原始记录都能回查。</p>
<nav><label>第一组 <select id="a"></select> 日</label><label>第二组 <select id="b"></select> 日</label><button id="start">方向反转</button><button id="partial">无共同配方</button><button id="negative">少数负差</button></nav>
<section id="bars" aria-live="polite"></section>
<p class="small" id="scale"></p>
<aside id="comparison"></aside>
<h2>为什么不同？</h2>
<div id="detail"></div>
<details open><summary>逐个配方回查</summary>
<p class="small">原工作簿行号从 1 开始，含表头。配方各项依次为水泥、矿渣、粉煤灰、水、减水剂、粗骨料和细骨料，单位 kg/m³。空白组显示 —。</p>
<nav><label>显示 <select id="filter"><option value="both">共同配方</option><option value="single">未匹配配方</option><option value="all">全部</option></select></label><span id="total"></span></nav>
<div id="records"></div></details>
<p class="small">共同配方只是一组相同的输入数值。该表无法确定同一批试样、独立性、试验设计或养护条件。窗口选择与比较均属探索性分析。数值按 MPa 显示，差值按原始精度计算后舍入。</p>
<footer>I-Cheng Yeh · <a href="https://doi.org/10.24432/C5PK67">Concrete Compressive Strength</a> · <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>。本页将工作簿转成数值记录并重新分组。离线可用，点击来源才联网。</footer>
<script>
const data=__DATA__;
const id=x=>document.getElementById(x);
const ages=[...new Set(data.map(r=>r[1]))].sort((a,b)=>a-b);
for (let name of ['a','b']) for (let age of ages) id(name).append(new Option(age,age));
const mean=arr=>arr.length?arr.reduce((s,x)=>s+x,0)/arr.length:null;
const format=x=>x===null?'—':x.toFixed(3);
function group(age){
 const rows=data.filter(x=>x[1]===age), cells=new Map();
 for (const [n,d,key,v] of rows){if (!cells.has(key)) cells.set(key,[]);cells.get(key).push([n,v])}
 return {rows,cells,avg:k=>mean((cells.get(k)||[]).map(x=>x[1]))}
}
function set(a,b){id('a').value=a;id('b').value=b;id('filter').value='both';render()}
function render(){
 const a=+id('a').value,b=+id('b').value;
 for(const opt of id('b').options)opt.disabled=(+opt.value===a);
 if(a===b){id('b').value=ages.find(x=>x!==a);return render()}
 const x=group(a), y=group(b), all=[...new Set([...x.cells.keys(),...y.cells.keys()])];
 const common=all.filter(k=>x.cells.has(k)&&y.cells.has(k));
 const averages=g=>[mean(g.rows.map(r=>r[3])),mean([...g.cells.keys()].map(g.avg)),mean(common.map(g.avg))];
 const first=averages(x), second=averages(y);
 const diffs=first.map((v,i)=>v===null?null:second[i]-v);
 const labels=['所有记录','各组配方等权','共同配方等权'];
 const denominators=[[x.rows.length,y.rows.length],[x.cells.size,y.cells.size],[common.length,common.length]];
 const limit=Math.max(1,...diffs.map(Math.abs));id('bars').replaceChildren();
 diffs.forEach((v,i)=>{
 const line=document.createElement('div');line.className='line';
 const label=document.createElement('span');label.textContent=labels[i];
 const track=document.createElement('span');track.className='track';
 if(v!==null){const bar=document.createElement('i');const w=Math.abs(v)/limit*50;
 bar.style.width=w+'%';bar.style.left=(v<0?50-w:50)+'%';bar.style.background=v<0?'#a34726':'#08776a';track.append(bar)}
 const out=document.createElement('output');out.textContent=format(v);out.dataset.value=v===null?'':String(v);
 line.append(label,track,out);id('bars').append(line)
 });
 id('title').textContent=b+' 日减 '+a+' 日，'+(diffs[2]===null?'缺少共同配方':diffs[0]*diffs[2]<0?'方向反转':'三种口径怎么读？');
 id('scale').textContent='各行使用同一线性刻度，中心为零。左侧 −'+format(limit)+' MPa，右侧 +'+format(limit)+' MPa。';
 const extra=(g,h)=>[...g.cells.keys()].filter(k=>!h.cells.has(k));
 const desc=(g,h,age)=>{const only=extra(g,h);return only.length?age+' 日独有 '+only.length+' 种配方，等权均值 '+format(mean(only.map(g.avg)))+' MPa。':''};
 const plus=common.filter(k=>y.avg(k)>x.avg(k)).length,minus=common.filter(k=>y.avg(k)<x.avg(k)).length;
 id('comparison').textContent=(common.length?common.length+' 个共同配方中，'+plus+' 个正差，'+minus+' 个负差，'+(common.length-plus-minus)+' 个零差。':'两组没有共同配方，无法计算共同配方差。')+desc(x,y,a)+desc(y,x,b);
 const table=document.createElement('table');
 const tr=(tbl,vals,tag)=>{const row=document.createElement('tr');for (let v of vals){let cell=document.createElement(tag);cell.textContent=v;row.append(cell)}tbl.append(row)};
 tr(table,['口径',a+' 日\\n分母',b+' 日\\n分母',a+' 日\\n均值',b+' 日\\n均值'],'th');
 labels.forEach((v,i)=>tr(table,[v,...denominators[i],format(first[i]),format(second[i])],'td'));
 id('detail').replaceChildren(table);
 const shown=all.filter(k=>id('filter').value==='all'||(id('filter').value==='both')===(x.cells.has(k)&&y.cells.has(k)));
 id('total').textContent='共 '+shown.length+' 项';
 const rec=document.createElement('table');tr(rec,['配方','第一组行号 / 值','第二组行号 / 值','均值差'],'th');
 const list=(g,k)=>(g.cells.get(k)||[]).map(r=>r[0]+' / '+format(r[1])).join('，')||'—';
 for (const k of shown) tr(rec,[k.replaceAll('|',' '),list(x,k),list(y,k),x.cells.has(k)&&y.cells.has(k)?format(y.avg(k)-x.avg(k)):'—'],'td');
 id('records').replaceChildren(rec);id('records').scrollTop=0;
}
id('start').onclick=()=>set(56,100);id('partial').onclick=()=>set(1,56);id('negative').onclick=()=>set(270,365);
document.addEventListener('change',render);set(56,100)
</script></html>
"""


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination",type=Path)
    out=parser.parse_args().destination
    with tempfile.TemporaryDirectory() as temp:
        folder=Path(temp)/"run"
        source=HERE/"concrete.csv"
        plan=json.loads((HERE/"comparison.json").read_text(encoding="utf8"))
        run(source,HERE/"comparison.json",folder)
        table=json.loads((folder/"raw.json").read_text(encoding="utf8"))["rows"]
    values=[]
    for r in table:
        key="|".join(str(float(r[c])) for c in plan["key"])
        values.append([int(r["source_row"]),int(r[plan["axis"]]),key,float(r[plan["value"]])])
    with out.open("x",encoding="utf8",newline="\n") as f:
        f.write(TEMPLATE.replace("__DATA__",json.dumps(values,separators=(",",":"),allow_nan=False)))


if __name__=="__main__":
    main()

