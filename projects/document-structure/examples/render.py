"""Render interactive document geometry offline. No PDF text is copied into this page."""
from demo import *


def main():
    data=json.loads((HERE/"geometry.json").read_text(encoding="utf8"))
    view={}
    for key,source in data.items():
        records=[]
        for page in source["pages"]:
            blocks=page["blocks"]
            result=order(blocks,page["width"],page["height"])
            labels=anchors(page)
            def pick(keys):
                return [int(k.split(".b")[1]) for k in keys if k in labels]
            points=[[int(b["id"].split(".b")[1]),*[round(v,1) for v in b["box"]],
                     labels.get(b["id"],"-")] for b in blocks]
            values,_=evaluate([page])
            records.append({"boxes":points,"size":[page["width"],page["height"]],
                            "native":pick([b["id"] for b in blocks]),"after":pick(result["reading_order"]),
                            "before":values.get("raw"),"fixed":values.get("reordered"),
                            "pairs":values.get("pairs"),"method":result["method"]})
        view[key]={"pages":records,"url":source["url"]}
    html="""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>PDF 双栏顺序回放</title>
<style>
*{box-sizing:border-box}body{max-width:1040px;margin:auto;background:#f7f6f1;color:#1d3638;padding:clamp(14px,4vw,38px);font:16px/1.6 system-ui,sans-serif;font-variant-numeric:tabular-nums}
h1{font:600 clamp(25px,4vw,40px)/1.4 serif;margin:.6em 0 .25em}p{margin:.5em 0}
header{border-bottom:1px solid;padding-bottom:.6em;font-size:13px;letter-spacing:.12em}
.controls{display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin:18px 0}
select,button{font:inherit;background:white;color:inherit;border:1px solid #658587;padding:4px 8px}
button:not(:disabled){cursor:pointer}button:disabled{opacity:.45}
main{display:grid;grid-template-columns:1fr 1fr;gap:16px;text-align:center}
svg{width:100%;max-height:54vh;display:block;margin:8px auto}
h2{font-size:16px;margin:.5em 0 0}strong,a{color:#08635d}aside{font-size:14px;margin:10px 0}
#legend{color:#742f1c}#result{font-size:18px;font-weight:600}
@media(max-width:600px){main{gap:7px}h2{font-size:14px}body,.controls{font-size:14px}}
</style><header>DOCUMENT STRUCTURE · 01 / 物理页回查</header>
<h1>段落读到一半，跳到了另一栏？</h1>
<p>同一份 PDF、同一组 Poppler 文本块。沿编号阅读长块，比较读序变化。</p>
<div class="controls"><label>论文 <select id="paper"></select></label><label>物理页 <select id="num"></select></label>
<button id="next">下一张有逆序的页面</button><a id="original" target="_blank" rel="noreferrer">查原页 ↗</a></div>
<div id="result" aria-live="polite"></div>
<main><section><h2>Poppler 原序</h2><div id="first"></div></section><section><h2>复核后</h2><div id="second"></div></section></main>
<aside id="legend">浅灰为其他区块。灰蓝点线表示长块之间的次序，橙线标出从右栏转回左栏的相邻步。逆序数统计全部左右长块对，单次跳转可能牵涉多个块对。</aside>
<p id="method"></p><aside>坐标来自真实 PDF。每栏内位置不变。标题、表格和公式不凭这个指标判对错。阈值详见 README。页面本身无外部请求，只在点击查原页时打开出版方或 arXiv。</aside>
<script>
const state=REPLACE_DATA, get=id=>document.getElementById(id);
for(const key of Object.keys(state))get('paper').add(new Option(key.toUpperCase(),key));
function choose(){
 let n=get('num');n.replaceChildren();let records=state[get('paper').value].pages;
 records.forEach((_,i)=>n.add(new Option(i+1,i)));
 n.value=String(Math.max(0,records.findIndex(p=>p.before>p.fixed)));update()
}
function draw(page,ids,where){
 const rects=new Map(),[w,h]=page.size;
 let svg='<svg role="img" aria-label="论文段落位置与阅读序号" viewBox="0 0 '+w+' '+h+'"><rect width="100%" height="100%" fill="white"/>';
 for(const [id,x,y,u,v,label] of page.boxes){
  rects.set(id,[x,y,u,v,label]);
  svg+='<rect x="'+x+'" y="'+y+'" width="'+(u-x)+'" height="'+(v-y)+'" fill="'+(label==='-'?'#e9ecea':'#c2e4dc')+'" stroke="white"><title>Block '+id+'</title></rect>';
 }
 const points=ids.map(id=>{const [x,y,u,v,label]=rects.get(id);return [label==='L'?x-24:u+24,(y+v)/2,label,id]});
 points.forEach(([x,y,t],i)=>{
  if(!i)return;const [a,b,prev]=points[i-1],back=prev==='R'&&t==='L';
  svg+='<line x1="'+a+'" y1="'+b+'" x2="'+x+'" y2="'+y+'" stroke="'+(back?'#b73817':'#78939c')+'" stroke-width="'+(back?5:2)+'" stroke-dasharray="'+(back?'none':'6 4')+'"/>'
 });
 points.forEach(([x,y,t,id],i)=>{
  svg+='<g><title>Block '+id+'</title><circle cx="'+x+'" cy="'+y+'" r="16" fill="#0e4f51"/><text text-anchor="middle" x="'+x+'" y="'+(y+7)+'" fill="white" font-size="21">'+(i+1)+'</text></g>'
 });
 get(where).innerHTML=svg+'</svg>'
}
function update(){
 const book=state[get('paper').value], index=Number(get('num').value), page=book.pages[index];
 get('result').textContent=page.pairs?page.pairs+' 个长块对 · 逆序 '+page.before+' → '+page.fixed:'本页无双侧长块对，不评分';
 get('method').textContent=({native:'证据不足以分两栏，保留原序。',native_uncertain:'版面有歧义，保留原序，建议检查。',two_columns_native:'双栏有序，保留原序。',two_columns:'按横带复排，栏内块保留相对次序。'})[page.method];
 get('original').href=book.url+'#page='+(index+1);
 draw(page,page.native,'first');draw(page,page.after,'second');
 get('next').disabled=!book.pages.some((p,i)=>p.before>0&&i!==index)
}
get('next').onclick=()=>{
 const pages=state[get('paper').value].pages,current=Number(get('num').value);
 for(let k=1;k<pages.length;k++){let i=(current+k)%pages.length;if(pages[i].before>0){get('num').value=String(i);update();return}}
};
get('paper').onchange=choose;get('num').onchange=update;choose();
</script></html>"""
    (HERE/"order.html").write_text(html.replace("REPLACE_DATA",json.dumps(view,separators=(",",":"))),
                                   encoding="utf8",newline="\n")


if __name__=="__main__":
    main()

