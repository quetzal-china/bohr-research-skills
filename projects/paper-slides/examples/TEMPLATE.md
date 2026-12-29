# 重建空白演示模板

这是一种可选的测试方法。已有会议模板时，直接在其副本上准备所需页和对象即可。下列 JavaScript 只生成空白布局与表头占位文本，包含两张原生表及五页讲者备注。模板作者可调整颜色、版式和字体。不会下载字体、背景或论文。

本机使用 Node.js 24 和已获授权的 @oai/artifact-tool 2.8.134。仅在具备该依赖的环境中将下段保存为 skeleton.cjs，运行 `node skeleton.cjs seminar.pptx`。路径必须是新文件。没有此依赖仍可按 README 准备同样的空白模板，并使用标准库脚本填充。

```js
// Optional blank template fixture. All sample evidence remains in separate text files.
async function main(){
const {Presentation,PresentationFile}=await import('@oai/artifact-tool');
const target=process.argv[2]||'research-template.pptx';
if(require('node:fs').existsSync(target)) throw new Error('Use a fresh template path');
function makeSlot(layout,options){
 const {type,index,name,position,style}=options;
 const box=layout.placeholders.add({name,position,type,index,text:name,geometry:'textbox'});
 box.text.style=style;
 for(let level=0;level<10;level++){
  box.levelsStyles.push({level,paragraphStyle:{marginLeft:0,indent:0,bulletCharacter:'',tabStops:[]}});
 }
 return box;
}
const p=Presentation.create({slideSize:{width:1280,height:720}});
const m=p.masters.add("Research seminar");
const plans=[
['Question',[
 ['Title','title',72,174,1120,185,45,'#19363B',true],['Subtitle','subtitle',76,390,1084,142,24,'#15705C'],['Source','body',76,620,1080,45,11,'#36515C']
]],
['Observation',[
 ['Title','title',65,54,1150,100,33,'#19363B',true],['Subtitle','subtitle',67,172,1120,114,21,'#344B4F'],['Reading','body',67,312,1145,114,32,'#10654F',true],['Caveat','body',67,474,1125,120,20,'#344B4F'],['Source','body',67,630,1145,50,11,'#36515C']
]],
['Comparison',[
 ['Title','title',65,54,1150,92,33,'#19363B',true],['Subtitle','subtitle',67,158,1140,90,20,'#344B4F'],['Caveat','body',67,515,1140,92,19,'#344B4F'],['Source','body',67,630,1145,50,11,'#36515C']
]]
];
const layouts=plans.map(([name,entries])=>{
 const l=p.layouts.add(name); l.setParentLayoutId(m.id);
 const slots=entries.map(([name,type,left,top,width,height,size,color,bold=false],index)=>makeSlot(l,{name,type,index,position:{left,top,width,height},style:{typeface:"Arial",fontSize:size+'pt',alignment:'left',verticalAlignment:'top',wrap:'square',insets:0,bold,color}}));
 return [l,slots];
});
for(const k of [0,1,2,2,1]){
 const [l,slots]=layouts[k],page=p.slides.add({layoutId:l.id});
 page.background.fill='#FBFAF7';
 for (let i=0;i<slots.length;i++)page.placeholders.add({type:plans[k][1][i][1],name:plans[k][1][i][0],index:i,text:plans[k][1][i][0]});
 if(k===2){
 const table=page.tables.add({rows:3,columns:3,left:67,top:258,width:1145,height:210,columnWidths:[525,310,310],values:[['Measure','Condition','Condition'],['Measure','Cell','Cell'],['Measure','Cell','Cell']]});
 table.styleOptions={headerRow:true,bandedRows:false};
 for(let i=0;i<3;i++){table.rows[i].height=70;for(let j=0;j<3;j++){
 let c=table.getCell(i,j);c.fill=i===0?'#18383B':i===1?'#E4EEE8':'#F0F4F2';
 c.text.style={typeface:'Arial',fontSize:i===0?'18pt':'20pt',bold:!i||!!j,color:!i?'#FFFFFF':j?'#10654F':'#18383B',alignment:j?'right':'left',verticalAlignment:'middle',insets:{left:18,right:18,top:6,bottom:6}};
 }}}
 page.speakerNotes.text='Speaker notes';
}

const pptx=await PresentationFile.exportPptx(p);await pptx.save(target);

}
main().catch(error=>{console.error(error);process.exitCode=1});

```
