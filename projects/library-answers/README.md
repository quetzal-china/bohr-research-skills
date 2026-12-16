# 86.7 究竟是哪一版？

BERT 两版的 MultiNLI 准确率读数相同。要引用对应的提升幅度，还要知道资料库里的文件是哪一版。这里先按题检索，保留所有可能的出处，再把每个关键句回查到授权文件中的具体位置。

| 摘要版次 | GLUE | 摘要所列提升 | MultiNLI | 摘要所列提升 |
|---|---:|---:|---:|---:|
| [BERT v1](https://arxiv.org/abs/1810.04805v1) | 80.4% | 7.6% | 86.7 | 5.6% |
| [BERT v2](https://arxiv.org/abs/1810.04805v2) | 80.5% | 7.7% | 86.7% | 4.6% |

单位标记照录自 arXiv 摘要元数据。初版 PDF 的 86.7 后有百分号。只看这几句无法确定完整基线、切分和改动原因。另一个问题用 [SQuAD 论文](https://arxiv.org/abs/1606.05250v2) 的逻辑回归结果说明，为不同研究得到的 F1 读数要先核对数据集和评价协议。

## 在本机验证

Python 3.10+。默认演示只用标准库，从项目目录运行。

```sh
python examples/demo.py --out run
python skill/cite.py run/library run/order.json run/ledger.json --verify
python tools/pack_check.py
python -m pytest -v
```

打开 run/comparison.md 并排查看版次、指标、数值、提升、基线与定位。run/ledger.json 保存全文档摘要哈希、授权范围、候选片段、缺证项和逐句核对记录。再次验证需要保留输入并使用相同环境。重新生成时请用新目录。

- 数据来自三份公开摘要的短摘录。演示操作单、行政修订号、备份副本、禁读条目和错挂反例为自编测试材料。默认定位为摘录行号。
- 在可读资料中查询 86.7，命中 3 条路径、2 个版次。限定 v2 后仅 1 条路径，旧版不会当作新版引用。工单有 7 条主张逐一找到锚点，包括不同问题对同一处证据的复用。越界引用、交叉错挂旧 GLUE 分数和旧 MultiNLI 增益的 3 项控制均留待复核。搜索不到的费用信息和拒绝访问的备忘录有不同状态。
- 文本定位通过仍需审阅原句。检索词可能漏掉同义表达。该示例只验证这批材料中的文件和引文关系。

## 对照原始 PDF

可把 [BERT v1 PDF](https://arxiv.org/pdf/1810.04805v1) 和 [BERT v2 PDF](https://arxiv.org/pdf/1810.04805v2) 保存为 originals/v1.pdf 与 originals/v2.pdf。安装可选 PyMuPDF 后执行下列命令。演示仅复制原件，PDF 未随项目分发。

```sh
python examples/demo.py --pdf-dir originals --out pdf-run
```

实测 PyMuPDF 2.2 的两版摘要都在物理第一页第六文本块，按块内偏移分别定位。若排版、解析器版本或原文变化，需回到页面复核文本块和断词。

## 用自己的资料

按 [调用说明](skill/METHOD.md) 准备授权清单和问题，参考 [最小操作单](skill/order-example.json)。工具不发送查询或上传文件。输出仍包含可读资料的局部内容和操作单信息，分享前须核对权限。研究判断与恢复步骤见 [Skill](skill/SKILL.md)。

