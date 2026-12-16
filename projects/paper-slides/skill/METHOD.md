# 可选的页级证据工具

Python 3.10+ 标准库。以 Skill 目录为工作目录。脚本只读原件，输出请指定新文件，运行中使用单独工作目录。脚本不自动总结文章。由 Agent 负责阅读、配图、论断含义、单位和条件，程序复核已标注的对应关系。

## 最小试跑

```sh
python story.py facts.json outline.json pages.json
```

两个输入是自编示例，预期一页，标记自动替换成约定条件的差值 2.5，时间 25 秒。页计划含原文行、公式与定位，差值沿用单位，百分率差用百分点。小样用于检查接口，正式工作要改为实际工单和原文证据。

证据是数组。id 为以英文字母开头的唯一标识，value 用字符串保留精度。source 为文件或 URL，version 为版次，locator 为读者可重找的坐标，scope 是比较的共同条件，metric、unit 与 row 分别是指标、单位和实验条件。无数字的证据可用文字 value 和 text 单位。先核图表行列、缩写和脚注定义，再填写这些字段。

页计划含 audience、总秒数 seconds、页数上限 max_slides 和按顺序的 slides。每页指定 role、seconds、fields、notes，可用 refs 列补充定性出处，limits 记录局限。文本写 [[a]] 引用单元，写 [[a minus b]] 求同源、同版本、同范围、同指标和同单位之差。程序不能从自然语言判断“下降”与“上升”，数值更新后必须复读整句。自由文本中的数字留作提示。可选 source_versions 为 source 到 version 的映射，设定后只允许使用列明的文献和版次。若同文多版需并列展示，为各版指定不同来源路径。

matrix 可选，由 label、conditions 和 rows 组成。行是指标，列是实验条件，rows 的键是已标注指标名称，值是按列顺序的 ID 数组。程序检查行、列与标签能否对应。图、公式、原始工作簿以及没有绑定的对象请在母版副本中另行编辑和目视核对。

## 将计划填入实际模板

```sh
python bind.py inspect prepared.pptx
python bind.py build prepared.pptx facts.json outline.json talk.pptx mapped.json
python bind.py verify prepared.pptx facts.json outline.json talk.pptx rechecked.json
```

脚本服务于已有页面骨架的模板。只有母版或样页数量不合要求时，先在实际模板副本内建立一页对应一项计划。用目标编辑器填入简单占位文本，保留需要的字体、段落和颜色。每页加入原生演讲备注。在对应页插入一张有表头与首列的原生表，不合并单元格，每格先写任意占位文本。表格尺寸必须与计划一致。无须绑定的图片或对象不动，另查其内容和权限。

inspect 显示每页名称、#索引、布局与表数量。在 fields 使用唯一对象名；也可以给页计划加 slots，例如 {"Title":"#0","Finding":"#1"}。layout 可选，填 inspect 中的版式部件路径。最小示例需要一页，标题框名 Title、正文框名 Finding、带备注，且有一张 2 行 3 列表。只使用单一格式的纯文本框，程序沿用第一个文本运行的格式，其他文本运行清空。不要绑定多层列表、域代码、超链接、数学公式和混排样式。备注正文由当前计划替换。保留源文件另存；其他位置可能有旧内容，必须目视检查。二次编辑后重新运行 verify。

## 实际预览

```sh
python render.py mapped.json talk.pptx inspection
python render.py mapped.json talk.pptx inspection-other --pdf exported.pdf
```

第一条自动调用 PATH 中的 LibreOffice Impress 和 Poppler（pdftotext、pdftoppm）。第二条使用目标软件实际导出的文件和 Poppler。二选一。请确认 PDF 确实源于该稿，脚本校验可编辑稿哈希、页数、可选中文本和重复数字，再导出 PNG。文本遗漏、字形差异或图片化输出均需复核。即使全部可查，仍需看每页位图。没有这些软件时直接用本地可用软件导出和目视检查。

只有已标注的内容进入校验。原文证据、自由陈述、演讲逻辑、表格可比性、权限及可读性仍由使用者确认。脚本报错时按定位检查，换新文件重试，或直接编辑并保留真实验证记录。

