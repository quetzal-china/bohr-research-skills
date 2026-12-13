# 阅读批注与版本核对

**同一篇论文的英法翻译 BLEU 究竟是 41.0 还是 41.8？** Vaswani 等在《Attention Is All You Need》的 [v1](https://arxiv.org/pdf/1706.03762v1) 与 [v7](https://arxiv.org/pdf/1706.03762v7) 中给出了以下数字。

| 原文位置 | v1 | v7 |
|---|---:|---:|
| 第 1 页摘要 | 41.0 | 41.8 |
| 第 8 页表 2，Transformer (big) 的 EN-FR 列 | 41.0 | 41.8 |
| 第 8 页正文 | 41.0 | 41.0 |

**v7 内部存在冲突。** 检索 41.0 也会在 v7 命中。引用时应说明版本、页和位置，不能用第 8 页正文替换第 1 页摘要，也无法仅凭这两份文件确定哪个数字正确。

## 运行

Python 3.11+。文本示例仅使用标准库。在本项目目录执行：

    python examples/demo.py --out run
    python skill/scripts/ledger.py verify run/out/ledger.json run/input --marks run/marks.json
    python skill/scripts/ledger.py find run/out/ledger.json 英法 41.0
    python skill/scripts/ledger.py find run/out/ledger.json 英法 41.0 --include-review

文本示例只覆盖首页摘要。三条外部笔记中两条记录含 41.0。正常检索仅找到一条有原文支持的 v1 首页笔记。开启复核后可看到另一条路径已换版的模拟记录。run/out/notes.md 可编辑，run/out/ledger.json 保留原始批注、各文件摘要、路径别名与异常原因。每次用新目录运行。

## 在两版真实 PDF 上复查

将 [v1.pdf](https://arxiv.org/pdf/1706.03762v1) 和 [v7.pdf](https://arxiv.org/pdf/1706.03762v7) 分别以此名称保存在 papers/。项目不分发原始 PDF。安装可选解析器，并执行以下命令：

    python -m pip install pymupdf==2.2 pytest
    python examples/demo.py --pdf-dir papers --out pdf-run
    python skill/scripts/ledger.py find pdf-run/out/ledger.json Highlight
    python skill/scripts/ledger.py find pdf-run/out/ledger.json 英法 摘要 --page 1
    python skill/scripts/ledger.py find pdf-run/out/ledger.json v7 冲突 --page 8
    python -m pytest -v
    python tools/pack_check.py

两份原始 PDF 均未检出原生批注。脚本先回读两版指定页的六处引文，记录原版哈希与归一化字符偏移到 pdf-run/originals.json，再另存副本并在 v1 首页添加一处演示高亮。外部笔记与高亮均为本示例添加。PDF 示例另有两条第 8 页的冲突笔记，保留表 2 与正文的不同数据。核对表头与行名仍需查看原图。相同字节的别名仅抽取一次。此例检验已知版本差异，未评价整体阅读质量或节时。

## 处理自己的文献

使用 [Skill](skill/SKILL.md) 和 [导入格式与最小示例](skill/METHOD.md)。自动定位覆盖 PDF 水平标记和 UTF-8 文本、Markdown、PDF 的外部引文记录。手写、无文本层、Word 和网页需额外处理。历史版本缺少依据时保留待核，不用当前摘要代填。原文件、导出记录和索引可能含个人信息，请在允许的环境下处理。
