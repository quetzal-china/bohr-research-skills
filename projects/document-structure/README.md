# PDF 读序复核

**段落还没读完，工具就跳到了另一栏。** 打开[双栏次序回放](examples/order.html)（下载后直接用浏览器打开），看 Reimers 第 2 页。左栏后面还有三个长块，原始块顺序已经进入右栏。换成复排次序后，左右长块的逆序由 6 对降到 0 对。图中只展示几何位置，点击“查原页”才能看到实际论文。

本工具对已有文字层的近等宽双栏文档做块序复核。[Skill](skill/SKILL.md)指导 Agent 从真实文件中提取章节、文本、结构和位置，脚本保留原始块、候选角色、阅读顺序与页边区域。表格、公式、扫描和特殊字体仍需核原图。

## 使用

Python 3.10+。离线回放仅需标准库。处理 PDF 时优先调用 PATH 中的 Poppler pdfinfo 和 pdftotext，也可选用 PyMuPDF。具体字段见[运行说明](skill/METHOD.md)。

```sh
python examples/demo.py
python skill/layout.py paper.pdf layout.json --text reading.txt
python -m pytest -v
python tools/pack_check.py
```

进入 reading.txt 查物理页和段落 ID，再到 layout.json 定位原始块的行框、词框或 span。编号只在这次提取中有效。对受限材料先核许可，勿分发未获授权的全文或个人信息。

## 真实对照

同一组原件，先运行 Poppler 25.03.0 的 pdftotext -bbox-layout，保留它原来给出的块次序。候选只在同一批块上重排。没有人为打乱顺序。材料采集于 2026 年 12 月。

| 论文原件与文件名 | 页数 | 计分页 | 左右长块对 | 原生逆序 → 复排 | 改善 / 持平 / 退步（页） |
|---|---:|---:|---:|---:|---:|
| [BERT](https://aclanthology.org/N19-1423.pdf) bert.pdf | 16 | 16 | 381 | 13 → 7 | 2 / 14 / 0 |
| [BLEU](https://aclanthology.org/P02-1040.pdf) bleu.pdf | 8 | 8 | 69 | 9 → 1 | 2 / 6 / 0 |
| [Cho 等](https://aclanthology.org/D14-1179.pdf) encoder.pdf | 11 | 11 | 164 | 34 → 0 | 2 / 9 / 0 |
| [SQuAD](https://aclanthology.org/D16-1264.pdf) squad.pdf | 10 | 10 | 40 | 2 → 0 | 1 / 9 / 0 |
| [Reimers 与 Gurevych](https://aclanthology.org/D17-1035.pdf) reimers.pdf | 11 | 10 | 226 | 61 → 1 | 8 / 2 / 0 |
| [Attention Is All You Need v7](https://arxiv.org/pdf/1706.03762v7) attention.pdf | 15 | 0 | 0 | 单栏对照 | 无可评分块对 |

共 71 页，55 页有左右长块，880 个跨栏对中 119 → 9。前 3 篇用于开发。固定规则后加入 SQuAD 做留出、Reimers 补充复验、单栏论文做负对照。SQuAD 首页两对涉及右栏示例图内的文字，不能当作两处纯正文改进。Reimers 第 8 页、BERT 第 7、9、16 页和 BLEU 第 7 页仍有疑点。测试保留这些失败页。

**指标范围**　块含至少 3 行及 100 个字母，宽度至少纸张的四分之一，框完全在一侧，中心横坐标在页宽 40% 以左或 60% 以右。对满足条件的左、右块两两配对，右先左后记一个逆序。指标选择不读取预测角色。它反映左栏优先文档的横向跳转，可能包含脚注、题注和参考文献。没有衡量栏内次序、漏字、每个单元格，也不适用于跨栏表的逐行读法。仅 15 个计分页在此指标上改善，且单篇文献的贡献不均。不得将结果解读成全文识别率。

**独立解析器**　同 6 份文件也用 PyMuPDF 2.2 的原生 dict 顺序跑过。54 个计分页、1,026 个长块对，逆序 0 → 0。在该引擎的这组样本上没有额外读序收益。不同引擎文本块粒度不同。BERT 的原生页序还会把底部页码置于正文之前，页码隔离可单独核查。Poppler 输出中 BLEU 和 Cho 等的提取存在非法 XML 控制字节，分别为 1 与 19 个，输出记录替代字符、字节位置与原值。图像或公式内容须以原页为准。

## 复跑与数据边界

将原件按表中英文文件名置于本地 pdfs 目录。示例校验每一份文件的 SHA-256，按实际引擎重新读所有页面。使用不同版本的解析器，块数或次序可能变化。

```sh
python examples/demo.py --pdfs pdfs
python examples/demo.py --pdfs pdfs --engine pymupdf
python examples/render.py
```

最后一条从[几何快照](examples/geometry.json)重建回放页。快照只含原件链接与摘要哈希、页宽高、块序号和坐标、角色、行数与字母数，不分发论文全文。无参数示例从此快照复算分栏与逆序结果，不执行原始 PDF 抽取。网页不读取网络资源，本地可查全部 71 页，外链需联网。复用代码时请自行确认原始文献的访问许可。
