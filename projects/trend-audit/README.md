# 研究前沿的口径复核

[打开离线实验](examples/explore.html)（下载后用浏览器打开） · [Agent 使用说明](skill/SKILL.md) · [自有数据接口](skill/METHOD.md)

**论文篇数增加，能断言议题占比上升吗？** 把 ACL 长文卷 2024 和 2025 年放在一起看。只搜题名里的 large language model 或复数，会发现多了 59 篇，但占比下降 6.34 个百分点。再允许 LLM 或 LLMs，结果就变成上升 1.53 个百分点。下面几组数字都来自同一批出版记录。

| 年份 | 长文卷记录 | 题名全称 | 另计有摘要全称佐证的题名缩写（累计） | 允许所有题名缩写（累计） | 题名或摘要中出现 |
|---|---:|---:|---:|---:|---:|
| 2021 | 571 | 0 | 0 | 0 | 2 |
| 2022 | 603 | 0 | 0 | 0 | 9 |
| 2023 | 911 | 23 | 24 | 24 | 91 |
| 2024 | 864 | 188 | 281 | 298 | 555 |
| 2025 | 1,602 | 247 | 499 | 577 | 1,116 |

### 从哪几条记录看起

- **2021–2022**　[KM-BART](https://aclanthology.org/2021.acl-long.44/) 的摘要已有全称。只用标题会把 2021 年记成零，无法据此判定该时期没有相关研究。
- **2023**　[跨语言对齐研究](https://aclanthology.org/2023.acl-long.346/) 的标题用缩写，摘要给出全称。它使这两种检索口径的计数开始分离。
- **2024–2025**　[BitDistiller](https://aclanthology.org/2024.acl-long.7/) 与 [公平性研究](https://aclanthology.org/2025.acl-long.5/) 都用缩写，研究问题不同。2025 年有 78 条仅题名缩写命中且摘要无全称。下一步需要逐条读方法和任务定义，区分研究对象、工具及对照基线。这里没有按关键词推断科学突破或研究空白。

### 两条复核路径

Python 3.10+ 标准库即可。pytest 只用于测试。只查看随附计数可断网运行下面的第一行。

```sh
python examples/demo.py
python -m pytest -q
python tools/pack_check.py
```

[ACL Anthology XML](https://github.com/acl-org/acl-anthology/tree/master/data/xml) 中取 2021.acl.xml 到 2025.acl.xml，按年份保存为 xml/2021.xml 等文件。按会议年保留 long 卷下的所有 paper，前言不计，[2023 年主席报告](https://aclanthology.org/2023.acl-long.911/)计入卷内记录。允许无 DOI 的论文，使用卷号与原文编号作为身份。[2024 年第 475 条](https://aclanthology.org/2024.acl-long.475/) 的 XML 摘要字段为空，仍保留题名和分母。2025 年[第 416 条](https://aclanthology.org/2025.acl-long.416/)把词首字母包在嵌套排版标记中，清理文本命令后可恢复命中。

第二条路径从各年公开卷页独立提取片段，例如 [2025 卷](https://aclanthology.org/volumes/2025.acl-long/)，保存为 pages/2025.html。脚本只核对同一书目库的两种表示。源文件更新或网页结构改变时，先检查摘要与解析差异，不能直接解释为研究变化。

```sh
python examples/demo.py --xml xml
python examples/check_pages.py pages
```

[快照](examples/presence.json)保留 XML 的 SHA-256 和每条记录的编号与位标记（1 题名全称、2 题名缩写、4 摘要全称、8 摘要缩写、16 摘要缺失）。离线示例按这些标记重放计数，不分发论文原文。词表比较属于同数据描述性分析，不提供人工主题归类或因果推断。

