"""Build a standalone local reading-budget explorer from the scoring output."""
from pathlib import Path
import json
from demo import HERE, compare
from paired import describe

template=r'''<!doctype html>
<html lang="zh-CN">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>先读哪几篇 · WMT 质量估计</title>
<style>
*{box-sizing:border-box}
body{margin:0;color:#202d39;background:#fbfaf6;font:16px/1.6 system-ui,sans-serif;font-variant-numeric:tabular-nums}
main{max-width:1020px;margin:auto;padding:clamp(14px,4vw,48px)}
header{display:flex;justify-content:space-between;gap:12px;font:600 12px/1.6 monospace;letter-spacing:.05em;border-bottom:1px solid;padding-bottom:12px}
h1{font:600 clamp(26px,4vw,43px)/1.35 "Songti SC",serif;margin:28px 0 12px}
h2{margin:26px 0 8px;font-size:18px}
p{margin:8px 0}label{display:flex;gap:8px;align-items:center;white-space:nowrap;margin:6px 0;font-weight:600}
.controls{display:flex;flex-wrap:wrap;gap:8px 30px;align-items:center;border-block:1px solid #c3cacc;margin:18px 0;padding:10px 0}
select{background:#fff;padding:6px;color:inherit;border:1px solid #8ba1a5;font:inherit}
input{accent-color:#005e55;width:150px}
#totals{font-weight:600;color:#005e55}
#bars{display:grid;gap:8px;margin:16px 0}
.track{display:grid;grid-template-columns:minmax(134px,28%) 1fr 52px;gap:10px;align-items:center}
.track span:nth-child(2){background:#d9e0e0;height:20px}
.track b{display:block;background:#62798f;height:100%}.track:last-child b{background:#005e55}
.track span:last-child{text-align:right;font-weight:650}
#tip{padding:12px 16px;background:#eaf1ed}
#items{padding:0;list-style:none;line-height:1.5}
li{padding:9px 0;border-top:1px solid #becac8}
li header{padding:0;letter-spacing:0;border:none;align-items:baseline;font:inherit}
small{display:block;color:#4a5f68;overflow-wrap:anywhere}
a{color:#005e55;font-weight:600}
.hit{color:#005e55}.miss{color:#97470d}
label select{max-width:100%}
#lost{display:flex;flex-wrap:wrap;gap:10px}
@media(max-width:515px){body{font-size:14px}.track{gap:5px;grid-template-columns:135px 1fr 42px}.controls{display:block}.controls input{flex:1}li header{flex-wrap:wrap;gap:4px}}
</style>
<main>
<header><span>WMT · Quality Estimation</span><span>2021–2024</span></header>
<h1>先读哪几篇，才不漏掉参赛方法？</h1>
<p>每年从全卷论文里寻找列入质量估计任务场次的团队报告。拖动阅读预算，比较同样篇数下四个队列找回的报告数。</p>
<div class="controls">
<label>年份<select id="year"><option>2021</option><option>2022</option><option>2023</option><option>2024</option></select></label>
<label>先读<input id="k" type="range" min="1" max="20" value="10"><output id="count">10</output> 篇</label>
<label>展开<select id="method"><option value="facets">分层筛选</option><option value="expanded">扩词 BM25</option><option value="both_counts">题名与摘要 BM25</option><option value="title_counts">题名 BM25</option></select></label>
</div>
<div id="totals" aria-live="polite"></div>
<div id="bars"></div>
<p id="tip"></p>
<details><summary>命中差多少，能说明什么？</summary>
<p id="uncertainty"></p>
<small>2021、2022 两年每年各读 10 篇时，共有 14 篇两法都找到，5 篇只有分层找到，0 篇只有扩词找到，2 篇两法都漏。双侧精确配对检验 p = 0.0625，按两年分别整体交换 p = 0.5。两年材料无法证明稳定提升。区间为独立二项假设下的描述性 Wilson 区间，场次分组不能替代人工相关性审查。</small>
</details>
<h2>还没看到的参照论文</h2>
<div id="lost"></div>
<h2>阅读顺序与原文定位</h2>
<small>命中与否取自会议程序。右侧的筛选建议始终由分层方法生成。括号内为 XML 字段展平后的字符区间，起点从 0 算，终点不计。</small>
<ol id="items"></ol>
<small>同一年度只计第一卷中的论文。WMT 会议场次是复核参照，不能证明科研问题的全部相关性。未命中的论文仍可能有价值。固定同分按原始编号字符串升序。此页离线运行，只有点击编号和程序页才访问官方站点。</small>
</main>
<script>
const data=VIEW_DATA;
const get=id=>document.getElementById(id);
const create=(tag,txt)=>{const n=document.createElement(tag);n.textContent=txt;return n};
function link(label,url){const a=create('a',label);a.href=url;a.target='_blank';a.rel='noreferrer';return a}
const title={title_counts:'题名 BM25',both_counts:'题名与摘要 BM25',expanded:'扩词 BM25',facets:'分层筛选'};
const states={keep:'优先核对',review:'待复核',exclude:'规则排除'};
const tips={
2021:'第 91 和 96 篇未命中预设参与者词表，保留在待核区。将分层队列的阅读预算从 10 调到 16 即可找齐本年参照。真实筛查时无法事先知道完整名单。',
2022:'第 26 篇报告在通用翻译任务中使用了质量估计。分层法排到第 10，但它未列入目标场次。第 50 篇标题高度相关，摘要却说明它参加的是指标任务。',
2023:'第 52 篇是组织者报告，题名词面吻合。寻找参赛系统时单列，研究任务全貌时应重新考虑。',
2024:'第 40 篇题名只写 QEAPE。它在质量估计场次中，但研究问题若仅限评分估计，需另行裁决。'};
function refresh(){
 const y=get('year').value,m=get('method').value,k=Number(get('k').value),r=data[y];
 get('count').value=k;
 const hits=method=>r.orders[method].slice(0,k).filter(i=>r.reference.includes(i)).length;
 get('totals').replaceChildren(create('span',y+' 年共 '+r.orders.facets.length+' 篇，目标场次 '+r.reference.length+' 篇。'),link('核对程序第 '+r.page+' 页','https://aclanthology.org/'+y+'.wmt-1.0.pdf#page='+r.page));
 const bars=get('bars');bars.replaceChildren();
 for(const t of Object.keys(title)){
  const row=create('div','');row.className='track';
  const track=create('span',''),b=create('b','');b.style.width=(100*hits(t)/r.reference.length)+'%';track.append(b);
  row.append(create('span',title[t]),track,create('span',hits(t)+'/'+r.reference.length));bars.append(row)
 }
 get('tip').textContent=tips[y];
 get('uncertainty').textContent=y+' 年，固定先看 10 篇，场次找回率的 95% 参考区间为扩词 '+r.intervals.expanded+'，分层 '+r.intervals.facets+'。';
 const items=get('items'),lost=get('lost');items.replaceChildren();lost.replaceChildren();
 const anchor=i=>link('#'+i,'https://aclanthology.org/'+y+'.wmt-1.'+i+'/');
 const selected=r.orders[m].slice(0,k);
 for(const id of r.reference.filter(i=>!selected.includes(i)))lost.append(anchor(id));
 if(!lost.children.length)lost.textContent='这一场次的参照论文已全部出现。';
 selected.forEach((id,pos)=>{
  const [decision,flags]=r.records[id],yes=r.reference.includes(id);
  const item=create('li',''),head=create('header',''),left=create('span',(pos+1)+'. ');
  left.append(anchor(id));
  const hit=create('span',yes?'列入场次':'场次外');hit.className=yes?'hit':'miss';
  head.append(left,hit,create('span',states[decision]));
  const cues=flags.map(([kind,f,a,b,t])=>kind+' · '+(f==='title'?'题名':'摘要')+'['+a+','+b+') '+t).join('　');
  item.append(head,create('small',cues||'未命中分层词表，核对原文。'));items.append(item)
 })
}
document.addEventListener('input',refresh);
refresh()
</script>
</html>
'''


def html():
    data=json.loads((HERE/"projection.json").read_text(encoding="utf8"))
    report=compare(data)
    stats=describe(data)["annual"]
    view={}
    labels={"required":"条件","caution":"边界","exclude_title":"排除"}
    for y,r in report.items():
        first={i for order in r["orders"].values() for i in order[:20]}
        intervals={method:"–".join(f"{q:.1%}" for q in summary["wilson_95_at_10"])
                   for method,summary in stats[y]["methods"].items()}
        view[y]={"intervals":intervals,"orders":r["orders"],"reference":data[y]["reference"],"page":data[y]["program_pages"][0],
                 "records":{x["id"]:[x["decision"],[[labels[g],*v] for g in labels for v in x["cues"][g].values()]]
                            for x in r["queue"]["rows"] if x["id"] in first}}
    return template.replace("VIEW_DATA",json.dumps(view,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c"))


if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument("newfile",type=Path)
    dest=p.parse_args().newfile
    with dest.open("x",encoding="utf8",newline="\n") as out:
        out.write(html())

