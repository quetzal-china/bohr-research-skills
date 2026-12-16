"""Build the standalone visualization from direct point evaluations."""
from demo import run, trial
import json
from pathlib import Path


def build():
    d=run()
    reports=[]
    for row in d["design"]["plans"]:
        k=row["plan"]
        ns=list(map(int,d["contract"]["plans"][k]))
        series=d["observed"].get(k,{}).get("runs",[])
        reports.append(dict(plan=k,grids=ns,cost=row["cost"],issues=row["reasons"],
                            results=[dict(k=x["k"],values=[round(v,12) for v in x["means"]],
                                          state="miss" if x["missed"] else "caught" if x["wrong"] else "review" if x["refer"] else "ok")
                                     for x in series if x["phase"]==0]))
    return HTML.replace("DATA_HERE",json.dumps(reports,separators=(",",":")))


HTML="""<!doctype html>
<html lang="zh-Hans">
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>三个网格都算错时 · 采样实验</title>
<style>
*{box-sizing:border-box}body{margin:0 auto;padding:4vw;max-width:1020px;background:#f8f7f1;color:#20393c;font:16px/1.7 system-ui,sans-serif;font-variant-numeric:tabular-nums}
header{border-bottom:1px solid;display:flex;justify-content:space-between;font:600 13px monospace;padding-bottom:12px}
h1{font:600 clamp(28px,4vw,44px)/1.4 serif;margin:1em 0 .1em}
select,button{font:inherit;background:white;color:inherit;border:1px solid #bcc7c4;cursor:pointer;padding:5px 8px}
button:focus-visible,select:focus-visible{outline:3px solid #124789}#row{margin:1.2em 0;border-top:1px solid;border-bottom:1px solid;padding:1em 0}
#chart{display:grid;grid-template-columns:repeat(16,1fr);gap:5px;margin:1em 0}
#chart button{padding:6px 0;border:none}
.ok{background:#e4e9e3}.miss{background:#a3361c;color:white}.caught{background:#00695d;color:white}.review{background:#f2da8d}
#chart [aria-pressed=true]{outline:3px solid #101919;outline-offset:1px}#detail{min-height:80px;padding:12px;background:#e4e9e3}
small{display:block;margin-top:25px}#limits{margin:1em 0;font-size:.95em}
@media(max-width:650px){#chart{grid-template-columns:repeat(8,1fr)}header{font-size:11px}body{font-size:14px}}
</style>
<header><span>NUMERICAL DESIGN / 01</span><span>64 个整数频率</span></header>
<h1>三个读数相同，积分就对了吗？</h1>
<p>计算 cos(2πkx) 在 [0,1] 的积分。正整数 k 的解析值为 0。试试第 48 格，看误差如何避开核查。</p>
<label>切换采样方案 <select id="choice"></select></label>
<button id="next">对照 C20</button>
<div id="row" aria-live="polite"></div>
<div>砖红＝漏检　绿＝检出主值错误　黄＝主值正确仍转核　灰＝正确放行</div>
<div id="chart"></div>
<div id="detail" aria-live="polite"></div>
<div id="limits">补充反例：k=80 时，8、16、20 三个网格全部返回 1。C20 零漏检仅限登记范围。增加网格会提高核查成本。</div>
<small>数据来自离线演示的零相位试验。每个频率单独分配 48 次求值，不跨网格复用点。拒绝条件为均值极差超过 10⁻¹⁰。所有方案均返回 16 点网格的主值或转核。</small>
<script>
const data=DATA_HERE;
const el=id=>document.getElementById(id), sel=el('choice');
const labels={ok:'正确放行',review:'正确主值仍需核查',caught:'检出错误',miss:'错误通过'};
for(const r of data)sel.add(new Option(r.plan+' · '+r.grids.join(' / '),r.plan));
let active=48;
function show(){
 const r=data.find(x=>x.plan===sel.value);
 const count=s=>r.results.filter(x=>x.state===s).length;
 el('row').textContent='每输入 '+r.cost+' / 48 次 · '+(r.issues.length?'超预算且排不进预约窗，未测':'错误放行 '+count('miss')+' 次 · 检出主值错误 '+count('caught')+' 次 · 正确主值转核 '+count('review')+' 次');
 const box=el('chart');box.replaceChildren();
 const render=()=>{
  const p=r.results[active-1];
  el('detail').textContent=p?'k = '+active+'　'+p.values.map((v,i)=>r.grids[i]+' 点均值 '+(v===0?0:v)).join('　')+'　→ '+labels[p.state]:'选取符合上限的方案，查看真实测量。';
  Array.from(box.children).forEach((b,i)=>b.setAttribute('aria-pressed',String(i+1===active)))
 };
 for (const x of r.results){const b=document.createElement('button');b.textContent=x.k;b.className=x.state;
 b.setAttribute('aria-label',x.k+' '+labels[x.state]);b.onclick=()=>{active=x.k;render()};box.append(b)}
 render()
}
sel.value='B';sel.onchange=show;el('next').onclick=()=>{sel.value='C20';show()};show()
</script></html>"""


if __name__=="__main__":
    Path(__file__).with_name("grids.html").write_text(build(),encoding="utf8",newline="\n")


