"""Generate the local query explorer from the same evidence used by the CLI."""
import json
from pathlib import Path
from demo import HERE, evaluate
from publisher_check import ANCHORS


def render():
    data=json.loads((HERE/"excerpts.json").read_text(encoding="utf8"))
    report=evaluate(data)
    links={}
    for doc in data["sources"]:
        url="https://journals.plos.org/plosone/article?id="+doc["doi"]+"#article1."
        links[doc["source_id"]]={p["paragraph_id"]:url+anchor
             for p,anchor in zip(doc["paragraphs"],ANCHORS[doc["source_id"]],strict=True)}
    graph=report["graph"]
    package=dict(links=links,nodes=graph["nodes"],articles=graph["sources"])
    package["answers"]={k:dict(status=q["status"],direct=q["claims"],context=q["context"],
                                paths=q["paths"],links=q["links"]) for k,q in report["queries"].items()}
    return PAGE.replace("__DATA__",json.dumps(package,ensure_ascii=False,separators=(",",":")).replace("<",r"\u003c"))


PAGE="""<!doctype html>
<html lang="zh-CN">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>同一个数据库，两项研究</title>
<style>
*{box-sizing:border-box}
body{margin:auto;max-width:1120px;padding:clamp(18px,4vw,48px);font:16px/1.6 system-ui,sans-serif;color:#152929;background:#f5f4ee}
small,header{letter-spacing:.04em;font-size:.83rem}
header{display:flex;justify-content:space-between;border-bottom:2px solid #152929;padding-bottom:12px;gap:12px;flex-wrap:wrap}
h1,h2,blockquote{font-family:Georgia,"Songti SC",serif;line-height:1.45}
h1{font-size:clamp(1.7rem,4vw,3rem);margin:.7em 0 .1em}
h2{font-size:1.3rem;margin:0 0 .7em}p{margin:0 0 1em}button{font:inherit}
nav{display:grid;grid-template-columns:repeat(3,1fr);border-top:1px solid #86938b;border-left:1px solid #86938b;margin:1.5em 0}
button{padding:12px 14px;border:none;border-bottom:1px solid #86938b;border-right:1px solid #86938b;text-align:left;background:none;color:inherit;cursor:pointer}
button[aria-pressed=true]{background:#0c5b53;color:white}
button:focus-visible,a:focus-visible{outline:3px dashed #b9572f;outline-offset:2px}
#lead{border-left:4px solid #9c451f;padding:.1em 1em}
article{background:white;padding:clamp(12px,3vw,25px);border-bottom:1px solid #86938b;margin:1em 0}
.path{display:flex;align-items:center;gap:.5em;flex-wrap:wrap;margin-bottom:12px}
.node{padding:.15em .5em;background:#e1efe9;overflow-wrap:anywhere;font-weight:600}
.rel{font-family:monospace;color:#455a5a}
.block{color:#8b360d;font-weight:600}
details{border-top:1px solid #bbc3bf;margin:.8em 0;padding-top:.5em}
summary{cursor:pointer}blockquote{margin:.8em 0;font-size:1.06rem}
a{color:#05554c;overflow-wrap:anywhere}
footer{font-size:.9em;border-top:1px solid #86938b;padding-top:1em}
@media(max-width:650px){nav{grid-template-columns:repeat(2,1fr)}button{font-size:.9em;padding:.8em .5em}small{font-size:.78em}article{padding:14px}}
</style>
<header><b>RESEARCH NOTES　/　双篇证据图</b><span>PLOS ONE　2015 × 2022</span></header>
<h1>同一个数据库，两项研究</h1>
<p>2015 年的网络研究能引用 2022 年的开放获取率吗？从数据库名称出发，沿着各自的样本和条件查看结果。</p>
<nav id="tabs" aria-label="研究问题"></nav>
<section aria-live="polite"><h2 id="question"></h2><p id="lead"></p></section>
<div id="answers"></div>
<footer><p>六次查询基于两篇 CC BY 4.0 论文的节选及阅读标注。下列链接需联网，其他功能均可离线运行。引文能定位，不代表关系含义已由程序证实。</p><div id="credits"></div></footer>
<script>
const data=__DATA__;
const labels={
 inputs:['01　共同来源','两项研究都使用了什么数据库？','两项研究都使用 Web of Science。选择来源相同，研究对象不同。'],
 shares:['02　追踪 43.4%','哪一个样本能直接连到 43.4%？','两条样本记录只有一条连到该结果。比较组另见同段 46.6%。点击下方的证据和样本限制分别复核。'],
 leak:['03　只看早期论文','只看 2015 年研究，还能得到 43.4% 吗？','无法建立该路径。仅按产品名连接会多得到一条误配。下方只找到早期样本的来源，缺少比例边。'],
 without:['04　明确排除','2015 年纳入了 Scopus 吗？','作者明确写明缺少该数据库。排除证据不进入纳入清单。'],
 cited:['05　他人研究','2022 年文章是否亲自做了这项覆盖比较？','此处是对先前工作的转述。节选未显示作者独立完成该比较。'],
 limits:['06　原因未定','数据库间的差异可以归因于什么？','小型国内期刊是作者提出的解释之一。文献类型的影响也未能确定。两者都不支持直接因果结论。']
};
const roles={direct:'原文直接报告',excluded:'原文明确排除',reported:'转述文献',hypothesis:'可能性说明',uncertain:'仍待确认'};
const by=id=>document.getElementById(id);
function put(p,tag,text,cls=''){let a=document.createElement(tag);a.textContent=text;a.className=cls;p.append(a);return a}
function link(p,url,text){let a=put(p,'a',text);a.href=url;a.target='_blank';a.rel='noreferrer'}
function cite(parent,e,intro){
 let block=put(parent,'details','');block.open=intro==='关系证据';
 put(block,'summary',intro+' · '+e.source_id+' / '+e.paragraph_id);
 put(block,'blockquote',e.quote);
 link(block,data.links[e.source_id][e.paragraph_id],'回到出版商原段落 ↗')
}
function show(key){
 const a=data.answers[key],box=by('answers');box.replaceChildren();
 by('question').textContent=labels[key][1];by('lead').textContent=labels[key][2];
 for(const b of by('tabs').children)b.setAttribute('aria-pressed',String(b.dataset.key===key));
 const edges=a.direct.concat(a.paths.flatMap(pair=>[pair[1]]),a.context);
 for(const e of edges){
  let area=put(box,'article','');let record=e.evidence.source_id;
  put(area,'small',(record==='network'?'2015 · Šubelj et al.':'2022 · Basson et al.')+'　'+roles[e.role],e.role==='direct'?'':'block');
  let flow=put(area,'div','','path');
  put(flow,'span',data.nodes[e.from].label,'node');put(flow,'span','→ '+e.predicate+' →','rel');put(flow,'span',data.nodes[e.to].label,'node');
  put(area,'p',e.condition);cite(area,e.evidence,'关系证据');for(const x of e.qualifiers)cite(area,x,'样本限制');
  for(const id of [e.from,e.to])cite(area,data.nodes[id].mentions[0],'节点来源 · '+id)
 }
 for(const item of a.links){
  let scope=put(box,'details','');put(scope,'summary','对齐判定 · '+item.decision);
  put(scope,'p',item.reason);
  for(const e of item.evidence)cite(scope,e,'定义位置')
 }
}
for(const key of ['inputs','shares','leak','without','cited','limits']){
 let b=put(by('tabs'),'button',labels[key][0]);b.dataset.key=key;b.onclick=()=>show(key)
}
for(const doc of data.articles){
 let p=put(by('credits'),'p',doc.authors.join(', ')+'. ');link(p,'https://doi.org/'+doc.doi,doc.title)
}
link(by('credits'),'https://creativecommons.org/licenses/by/4.0/','CC BY 4.0 · 节选与图谱标注')
show('shares')
</script>
</html>"""


if __name__=="__main__":
    (HERE/"inspect.html").write_text(render()+"\n",encoding="utf8",newline="\n")

