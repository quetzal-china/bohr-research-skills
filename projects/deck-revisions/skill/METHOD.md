# 原生文本片段的两步修改

Python 3.10+，编辑器只用标准库。适用于受信任的、未加密、未签名的常规 Transitional PPTX。仅支持现有 p:sp 内的普通 DrawingML 文本，备注仅限已有 body 占位符。表格、公式、域、图表、图片、SmartArt 和讲稿新建等另用适配工具。若文件含敏感信息，在授权环境操作，不公开扫描结果。

## 最小调用

在脚本目录下执行。假设本地已有 deck.pptx，第二页某一段包含带独立格式的数字。实际调用时用自己的文件与来源。相对证据路径从清单文件所在目录解析。

```sh
python revise.py scan deck.pptx > scope.json
python revise.py edit deck.pptx changes.json r1
python revise.py scan r1/revision.pptx > next.json
```

可以让 Agent 读取 scope.json 后写入清单。parent_sha256 复制扫描结果的整串哈希。target 按「文稿中页序 / slide 或 notes / 形状原 ID / 段序 / 普通 run 序」寻址。页序、段序和片段序从 1 起，包含隐藏页，顺序由 presentation.xml 与关系表决定。普通 run 是保留独立样式的一小段文字。context 是该段所有文字节点连接值，含原始空格，建议直接复制。相同文字重复出现时尤其要核对。跨段修改用多个明确地址，不做全稿搜索替换。隐藏页确获授权时在对应条目中加 `"allow_hidden": true`。

下面只示意格式，源证据取自自编小例子。notes.txt 的首行为 `Adjusted change = +0.70 ppm`。真实输入需更换文件、定位和文字。证据可附原 SHA-256，若指定，脚本要求原文哈希和行号同时匹配。

```json
{
  "parent_sha256": "从 scope.json 复制",
  "edits": [{
    "target": "2/slide/4/1/2",
    "old": "0.70",
    "context": "Seasonally adjusted change  0.70 ppm",
    "new": "+0.70",
    "reason": "补足变化方向",
    "evidence": [{"file": "notes.txt", "line": 1, "quote": "Adjusted change = +0.70 ppm"}]
  }]
}
```

选择新的可写输出目录，避免覆盖。示意结果为 r1/revision.pptx 与 r1/revision.json。后者包含父稿与交付稿哈希、正文及备注部件、每轮目标、来源哈希和同一读数可能出现的其他位置。无自动跨稿迁移。文件重存、拆分片段或重新排序后重新扫描，从实际父稿重新选择改动。第二轮以 r1/revision.pptx 输入，向 r2 写入。需要撤回时先验证 r1 文件 SHA-256 等于 r2/revision.json 的 parent，再取 r1 的完整文件继续，不用反向替换。

## 验收边界

- 包内未指定部件解压后逐字节比较。已修改部件复读并和按清单应用的 XML 比较。序列化可以改变 XML 声明或转义形式。文件整包哈希不能说明具体发生了哪些变化。
- 每条来源需有 UTF-8 相对路径、从 1 起的行号与该行内短引。PDF 应先导出标记了原文件、物理页码与表格范围的本地证据行并人工对照。数字需含上下文，纯单个数值短引会被拒绝。脚本只核对字面位置，不自动推断算术或语义。变更用语也可以引用工单。
- review_numbers 对普通文本中同一数字的其他位置发出提示。表格、图表和工作簿只列出待核范围，拆开的数字或图片文字可能漏报。需对照真实图表、脚注与备注，不能据此批量改写。
- 预览可用 PATH 内的 LibreOffice Impress 和可选的 Poppler pdftotext。运行 `python preview.py r1/revision.pptx preview-r1`，独立用户目录和临时文件在新输出目录内。失败保留 preview.json 和非零退出状态。成功时交付 preview.pdf，逐页检查折行、颜色与文字位置。text_checked 只说明普通文本可在同页提取，不证明可见性或画面正确。渲染缺失时不要报告已完成。另用原生应用或可靠的独立渲染器也可，保存后端、源稿哈希、页号与核验结果。
- 仅对自己有权处理的文件运行，最终按授权决定交付哪一版。脚本只负责局部修改，有缺页、版式迁移或新图表时，按 SKILL.md 另行完成相关步骤。

