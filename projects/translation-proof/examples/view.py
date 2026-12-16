"""Render the selected passages and all disclosed proofing controls to an offline page."""
from pathlib import Path
import json
from demo import proof_trials,read

LAYOUT="""<!doctype html>
<html lang="zh-Hans"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>原文里的 4 在哪里？ · 双语译稿复查</title>
<style>
*{box-sizing:border-box}
body{max-width:1120px;margin:auto;padding:clamp(16px,5vw,70px);background:#f8f7f3;color:#17363b;font:16px/1.7 system-ui,sans-serif;overflow-wrap:anywhere}
header,nav{display:flex;gap:10px;align-items:center;justify-content:space-between;flex-wrap:wrap;border-bottom:1px solid #8c9b99;padding-bottom:14px}
header{font:600 14px/1.7 monospace;color:#355d5f}h1{font:600 clamp(32px,4vw,50px)/1.4 "Songti SC",serif;margin-bottom:0}
article{display:grid;grid-template-columns:1fr 1fr;gap:3%;padding:10px 0}
select{font-size:16px;max-width:100%;padding:.45em .75em;border:1px solid #41716b;border-radius:3px;background:white;color:inherit}
label,small{font-size:.91rem;display:block;color:#415865}
input{accent-color:#006952;transform:scale(1.35);margin-right:.6rem}
h2{font:600 16px system-ui;margin:12px 0}article p{margin:.25em 0;font-size:1.14em}
#verdict{color:#84330b;font-weight:600}aside{padding:.9em 1.2em;background:#e5efeb;margin:15px 0}
aside p{margin:.3em 0}summary{cursor:pointer}
footer{border-top:1px solid #9aa9a6;padding-top:1em;margin-top:2em;font-size:.85em}
#page{margin-top:.75rem}a{color:#175555}
@media(max-width:740px){article{display:block}nav{display:block}label{margin-bottom:.6em}select{width:100%}}
</style>
<header><span>RESEARCH TRANSLATION · 01</span><span>PLOS ONE / 2015</span></header>
<h1>原文里的 4 在哪里？</h1>
<p>原 PDF 第 3 页里，4 比 10 的基线上移了 4.42 pt。平铺提取会把一万写成一百零四。下面用 ^{…} 标明上标，用 _{…} 标明下标。</p>
<nav><label>校对案例<br><select id="which"></select></label><label><input id="change" type="checkbox" checked>显示刻意改动的译文</label></nav>
<small id="page"></small>
<article><section><h2>原文</h2><p id="en" lang="en"></p></section><section><h2 id="state">译文</h2><p id="zh"></p></section></article>
<aside aria-live="polite"><p id="verdict"></p><p id="cue"></p><p id="note"></p></aside>
<details><summary>回到正确译文</summary><p id="answer"></p></details>
<p>共 6 条真实短引。12 处改动均为校验用的自编反例，每次只改一个位置。数字多重集核对提示 2 处，逐句检查提示 10 处。最后两个案例不触发自动提醒，需回读原句。样例结果不能推算真实翻译质量。</p>
<footer><p id="credit"></p><a href="https://doi.org/10.1371/journal.pone.0127390" rel="noreferrer">打开原文</a> · <a href="https://creativecommons.org/licenses/by/4.0/" rel="noreferrer">许可</a></footer>
<script>
const data=DATA;
const el=id=>document.getElementById(id);
const names=['指数落到基线','严格不等式','部分否定','引用次序','统计显著性','可能变为断言','术语漂移','小数点错位','等号被改写','极值方向','真值与样本值','数据库比较范围'];
const pages=[3,3,6,8,9,12];
el('credit').textContent=data.document;
for (let i=0;i<names.length;i++)el('which').add(new Option((i+1)+' · '+names[i],i));
function draw(){
 const i=Number(el('which').value), e=data.trials[i], j=data.segments.findIndex(r=>r.id===e.segment);
 const s=data.segments[j], t=data.zh.find(r=>r.id===e.segment), changed=el('change').checked;
 el('page').textContent='PDF 第 '+pages[j]+' 页 · '+s.locator;
 el('state').textContent=changed?'改动后译文':'对照译文';
 el('en').textContent=s.source;
 el('zh').textContent=changed?t.zh.replace(e.replaced,e.replacement):t.zh;
 el('answer').textContent=t.zh;
 el('verdict').textContent=changed?(e.flags.length?'逐句核对已提示 · '+e.flags.map(f=>f.check).join(' / '):'逐句核对漏报，请看下方差异'):'当前显示对照译文';
 el('cue').textContent=changed?('数字多重集'+(e.numeric_bag?'也有差异':'未见差异')+'。本次改动为「'+e.replaced+'」改为「'+e.replacement+'」。'):'对照译文无自动提示，仍需语义审核。';
 el('note').textContent='译注　'+t.note;
}
document.addEventListener('change',draw);draw()
</script></html>
"""


def render():
    m,d=read("source.json"),read("zh.json")
    payload=dict(document=m["document"],segments=m["segments"],zh=d,trials=proof_trials(m,d))
    return LAYOUT.replace("=DATA;","="+json.dumps(payload,ensure_ascii=False).replace("<",r"\u003c")+";")


if __name__=="__main__":
    Path(__file__).with_name("proof.html").write_text(render(),encoding='utf8',newline='\n')

