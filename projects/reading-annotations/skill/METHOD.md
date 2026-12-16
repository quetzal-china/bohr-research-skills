# 导出和查证

最小示例。准备一个仅含 a.txt 的目录 docs，文件为 UTF-8 文本“实验条件见附录”。演示从当前文件创作一条新笔记，有意区分新建与历史导入。在 skill 目录运行：

    python -c "import pathlib,hashlib,json; p=pathlib.Path('docs/a.txt'); print(json.dumps([dict(path=p.name,sha256=hashlib.sha256(p.read_bytes()).hexdigest(),page=1,type='highlight',quote='条件见附录',note='查原始设置',tags=['方法'])]))" > marks.json
    python scripts/ledger.py build docs run --marks marks.json
    python scripts/ledger.py verify run/ledger.json docs --marks marks.json
    python scripts/ledger.py find run/ledger.json 方法 --page 1

使用 UTF-8 终端（Windows PowerShell 旧版本可改用 PowerShell 7）。示意结果：一条 anchored，页 1，归一化字符偏移 2；检索返回该条 ID、原标记、定位及上下文。verify 只核对输入路径、内容和导出哈希，非零退出时另建索引，保留旧结果复查。它不能代替权限或语义复核。

## 数据契约

原生 PDF 标记按各自四边形抽取。外部引文比对 PDF 文本层，跨行时检查每行能否唯一回到同一文本块的连续水平行。两行水平重合至少较短行的一半，纵向起点相距较高行的 0.5 到 1.65 倍时保留锚点和 line_boxes（整行坐标）。这些阈值只用于分派复核。跨栏、跨块、行位置不明时保留 check_pdf_reading_order。若双栏使原句无法连续命中，回看页面，按列记录位置。--page 仅挑选已定位到指定物理页的条目。表格和段落可能报告不同数字，按位置保留，不拿其他页填空。

遇到规定不得复制的 PDF，只登记文件和权限，状态为 copy_restricted。完全覆盖标记选区或整行的不透明矩形，在关闭批注渲染后内部仍是一片纯色时，标记为 check_visibility。查看原页后再决定是否采信。只检测常见矩形覆盖，复杂蒙版、局部遮挡、重复行、批注层遮盖、透明图层和无有效文字层的图像仍需人工检查。此检测不用于安全脱敏，原导出可能仍含文字。

- --marks 指向目录外的 UTF-8 JSON 数组。每条记录 path 为输入目录相对路径，使用 /；sha256 为标记产生时原文件的字节摘要；quote 为原文，page 为可选的从 1 起的页号。TXT、MD 以换页符分隔，PDF 按物理页。引文不能跨页。保留 type、note、color、tags、entity、project、date、url、原始 ID 等附加字段。无法证明版本时省略哈希，候选保留。
- ledger.json 的 files 含路径、文件模式、字节数、摘要、处理状态与重复指向；annotations 含原生 PDF 的页、对象编号、顶点、颜色和标注者信息，或整个外部 export 记录。原生位置是 PyMuPDF 未旋转页面、左上角原点、单位点。文本锚点按 NFC 和连续空白归一后在指定页做区分大小写的唯一子串匹配，offset 从 0 开始。原生高亮按每个水平矩形内的字形中心抽取，几何覆盖只表明选中区域，连字、跨行断词及阅读顺序仍需核看。对缺失、歧义、旋转、无文本页和版本变化保留 review。扫描页不自动 OCR。源文件无标记时 partial，避免误称已完成阅读。
- notes.md 是可编辑摘录。补充判断另存，以批注 ID 和旧新值记录修订。相同文件哈希形成路径别名；不同外部记录不会仅因引文相同而合并。导出变化会改变条目 ID，跨导出追踪须保留原始 ID 和映射。
- 二次查询前先 verify。find 默认检索已定位的引文、读者笔记、路径、别名、标记信息与导出检索字段，采用不区分大小写的子串交集。颜色、时间或作者的解释仍以原文为准。检索无匹配不能证明资料中不存在该主题。
- 操作只在新目录创建 ledger.json 和 notes.md，输出目录已存在即拒绝。恢复时使用另一个新目录重建，核对原文件未变，再撤下本次新建的两份结果；保留手改内容。导出和 PDF 元数据可能含人名或私有笔记，仅在原授权范围内使用。
