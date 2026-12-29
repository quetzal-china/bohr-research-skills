# 筛查优先级 · 先读哪篇才能找到参赛方法？

[下载离线实验](examples/budget.html) 后在浏览器打开，试着把 2021 年的阅读预算从 10 篇调到 16 篇。另见 [Agent 使用说明](skill/SKILL.md) 和 [自有数据接口](skill/METHOD.md)。

研究问题是还原 WMT 质量估计任务场次中的参赛团队报告。组织者总结、通用翻译任务提交和指标评测论文也会写到质量估计。将题名和摘要中的任务、作者角色、相邻任务和排除条件分开核对，可以看到某篇论文被排在该位置的依据，也能找到边界外仍值得读的报告。

## 四年全卷回放

按年度各取 WMT 第一卷全部 paper 节点。用各年程序 PDF 的 Quality Estimation Task 标题至下一场次标题之间的论文作为独立参照，按规范化题名与 XML 匹配。同年同样的条目和阅读预算，程序分组不进入排序。每格是分别先看 **6 篇 / 10 篇** 能看到的目标场次论文数。

| 年度与程序 | 全卷 | 场次篇数 | 题名 BM25 | 题名摘要 BM25 | 扩词 BM25 | 分层队列 |
|---|---:|---:|---:|---:|---:|---:|
| [2021，第 28–29 页](https://aclanthology.org/2021.wmt-1.0.pdf#page=28) | 121 | 12 | 5 / 6 | 5 / 8 | 6 / 7 | 6 / 10 |
| [2022，第 22–23 页](https://aclanthology.org/2022.wmt-1.0.pdf#page=22) | 125 | 9 | 5 / 8 | 4 / 8 | 5 / 7 | 6 / 9 |
| [2023，第 25–26 页](https://aclanthology.org/2023.wmt-1.0.pdf#page=25) | 100 | 6 | 5 / 6 | 3 / 3 | 5 / 5 | 6 / 6 |
| [2024，第 20–21 页](https://aclanthology.org/2024.wmt-1.0.pdf#page=20) | 133 | 3 | 2 / 3 | 2 / 3 | 3 / 3 | 3 / 3 |
| 合计 | 479 | 30 | 17 / 23 | 14 / 22 | 19 / 22 | **21 / 28** |

先阅读 2023、2024 的记录并定下[筛选条件](examples/protocol.json)，再看 2021、2022 的题名、摘要和场次。在这两个较早年份中，每年先读 10 篇时，分层法找到 19/21，扩词对照找到 14/21。扩词是追加的敏感性对照，用所有必需和偏好词并集扩展原检索短句。BM25 分词和计算均采用同一脚本。同分按记录编号字符串升序，2022 年题名法第 6 名跨越并列边界，两条均在参照中，互换不影响命中数。原编号只用于平局，不按论文邻近位置判断主题。

**工作量边界**　分层规则给出 29 条优先、412 条待核、38 条规则排除。前十提高的是在有限阅读预算下找到目标的数量。没有证据表明所有待核都能免读，也没有计量审查用时。程序分组独立于脚本且可复核，但对科学相关性只能提供间接参照。同一会议跨年结果不能证明其他主题有同样表现。

## 两法比较有多稳？

2021、2022 年的 21 篇参照中，每年先读 10 篇，分层多找回 5 篇，扩词单独找回 0 篇。双侧精确 McNemar 检验为 p = 0.0625，以年份整体交换则 p = 0.5。只读 3 篇时两法持平。不能据此宣称稳定提升。详见[逐年区间、多预算富集度和秩相关](examples/PAIRED.md)及[分歧与漏项审查](examples/DISAGREEMENTS.md)。

## 三个值得复核的判断

- [2021 年第 91 篇](https://aclanthology.org/2021.wmt-1.91/) 与 [第 96 篇](https://aclanthology.org/2021.wmt-1.96/) 分列第 16 和第 12。前者摘要只谈预测方法，后者使用词表未覆盖的 submitted。两篇进入待核，读到第十篇就停会漏掉。
- [2022 年第 26 篇](https://aclanthology.org/2022.wmt-1.26/) 是通用翻译任务报告。文中也谈质量估计，题名摘要同时满足两组短语，误排到了第 10。沿证据读回第一句可发现任务错位。[同年第 50 篇](https://aclanthology.org/2022.wmt-1.50/) 标题写质量估计，但摘要的指标任务线索使其列入待核。
- [2024 年第 40 篇](https://aclanthology.org/2024.wmt-1.40/) 讨论 QEAPE，被列入目标场次。若研究只关心质量分数估计，应另定纳排标准，不能直接沿用场次判据。

## 离线运行

Python 3.10+ 标准库即可。单元测试另需 pytest。下列输出路径需未占用。

```sh
python examples/demo.py --out annual.json
python examples/paired.py
python skill/triage.py skill/sample.json queue.json
python tools/pack_check.py
python -m pytest -v
```

annual.json 保留各法顺序、逐条证据、截断线并列和漏读项。示例把出版记录 ID 视为独立候选，专门验证排序。自有数据可用 triage.py 处理重复行、版本冲突和双意见，另见测试中的构造样例。

## 从出版社材料重算

[特征快照](examples/projection.json) 只保存查询词计数、文档长度、规则命中的短片段及其原文偏移、材料哈希和场次范围。排序使用各年 features，reference 单独用于核对。原始摘要全文和 PDF 不随作品分发，无法从快照恢复全部上下文。

1. 从 [ACL Anthology 数据目录](https://github.com/acl-org/acl-anthology/tree/master/data/xml) 获取 2021.wmt.xml 到 2024.wmt.xml，另存为 originals/2021.xml 至 originals/2024.xml。论文 ID 对应 https://aclanthology.org/2021.wmt-1.91/ 这样的记录。位置是 XML 对应 title 或 abstract 节点的 itertext() 拼接后字符序号。
2. 下载表格中的四份程序 PDF，另存为 originals/2021.pdf 至 originals/2024.pdf。可选的 --pdf 核对使用 PyMuPDF 2.2 的 pymupdf 接口，仅用于外部材料复算。
3. 原文变更时先查哈希和差异。--originals 会重新提取特征并与快照逐行核对，--pdf 进一步核对指定页的程序分组。网页可以重建到新路径。

```sh
python examples/demo.py --originals originals
python examples/demo.py --originals originals --pdf
python examples/make_view.py local-budget.html
```
