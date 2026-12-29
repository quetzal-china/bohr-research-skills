# 论文论证审查 · 同一篇论文的两个结果，是否构成矛盾？

<p align="left">
  <img src="https://img.shields.io/badge/Python-3.10%2B%20Stdlib-55524C?style=flat-square&labelColor=141413" alt="Python 3.10+ Stdlib">
  <img src="https://img.shields.io/badge/Offline%20Tests-21%20passed-2B5E4E?style=flat-square&labelColor=141413" alt="21 passed">
  <img src="https://img.shields.io/badge/Pack%20Check-PASS%20(10%20files)-2B5E4E?style=flat-square&labelColor=141413" alt="Pack Check PASS">
  <img src="https://img.shields.io/badge/Mode-Offline%20%2B%20Optional%20Live-C85D3E?style=flat-square&labelColor=141413" alt="Offline + Optional Live">
</p>

> [!TIP]
> **核心亮点（Highlights）**
> - **跨版本归属核验**：对照 OPERA 中微子论文 [v1](https://arxiv.org/abs/1109.4897v1) 与 [v4](https://arxiv.org/abs/1109.4897v4) 公开摘要，将 `60.7 ns` 与 `6.5 ns` 精确归属到对应版本，排除“同稿内在矛盾”的误判。
> - **逐字锚点与哈希溯源**：`skill/scripts/anchor.py` 输出精确 `lines`、`chars`、上下文摘录、`also_found_in` 列表与文本 SHA-256 哈希，确保修订稿复查时底本一致。
> - **零依赖标准库**：核心运行与离线示例仅使用 Python 3.10+ 标准库，同时支持 `--live` 模式实时拉取公开 arXiv 摘要比对。

一个可交给 Agent 的审稿方法，附带独立运行的引文回查工具。适用于作者自查、审稿复核和版本修订检查。核心是把结论连回原文、方法和图表，记录能为作者辩护的限定，再给出修改范围。

[审查步骤 (SKILL.md)](skill/SKILL.md) · [可运行示例指南](skill/GUIDE.md) · [离线演示脚本](examples/demo.py)

---

## 快速开始（Quickstart）

Python 3.10+。运行时仅用标准库，测试需要 `pytest`。在本目录运行。

```sh
python -B examples/demo.py
python -B examples/demo.py --live --out runs/opera
python -B tools/pack_check.py
python -B -m pytest -p no:cacheprovider -v
```

第一条离线使用三段短摘录，省略部分已显式分隔。第二条可选，从 arXiv 读取两份公开摘要，保存原始抽取文本和 `anchors.json` 到新目录。两种运行都检查三个片段在两版中的六组归属。另列逐字检索的版本列表 `also_found_in`，便于复查。测试中刻意交换的归属不是论文中的错误。网络失败时可改用离线模式，离线字符位置仅相对节选。

---

## 先看一次真实的版本核查

OPERA 合作组关于中微子速度测量的论文，在 [2011 年第 1 版摘要](https://arxiv.org/abs/1109.4897v1)和 [2012 年第 4 版摘要](https://arxiv.org/abs/1109.4897v4)中报告了不同的时间估计。若只保留论文编号，读者可能把两个结果错误地放到同一份稿件下。

| 要查的原文片段 | v1 摘要 | v4 摘要 | 可作出的判断 |
|---|---|---|---|
| 约 730 km 的基线 | 有 | 有 | 这部分无法区分版本 |
| 包含 60.7 ns 的估计及误差 | 有 | 未定位 | 引用这个估计应标注首版 |
| 包含 6.5 ns 的估计及误差 | 未定位 | 有 | 末版不能用首版的数字代替 |

**审查记录**　两个时间估计分别见各版摘要第 4 句。两者来自不同版本，排除“同稿内在矛盾”。若综述中笼统写“论文给出两个互相冲突的结果”，可改为“首版与第四版摘要报告的时间估计分别为 60.7 ns 和 6.5 ns，以下引用注明对应版本。”正式数值引用还应保留原版的不确定度。变化原因待对照两版的正文校准与系统误差说明，不能从这几句推断作者动机。这个例子只检查摘要中的版本归属。

---

## 换成自己的稿件

1. 将 [skill/](skill/) 作为一个 Skill 安装，或直接把 [审查步骤](skill/SKILL.md) 及论文交给 Agent。可要求“审查摘要和讨论的核心结论，分别回查图表、识别假设与引用来源，列出确认的问题、排除项和待查项，给出可直接替换的句子”。
2. 把每个版本分别保留为 UTF-8 文本，附上章节和原页映射。按 [可运行示例](skill/GUIDE.md) 写出审查项，再执行 `python -B skill/scripts/anchor.py plan.json located.json`。输入文件的相对路径从 `plan.json` 所在目录计算。
3. 用输出的 `lines`、`chars` 和上下文回看原件。遇重复引句就扩展上下文。复查修订稿时保留旧记录，用文本 SHA-256 验证是否仍是原版。确认主张归属、证据强度及修改建议后再交稿。

工具只校验定位。它无法判断“有引用”是否等同“引用支持结论”，也不会自动给缺陷定级。扫描页、公式上下标和复杂表格仍需核原页。当前未测量审稿时间、通用检出率或模型相对增益。

---

## 维护

1.0 版。改动定位规则后复跑文档示例、数值边界、重复片段、文件更换和公开双版本示例。反馈可附可公开的最小片段、来源版本及预期行号，请勿附未公开稿件。

---

## 验证清单（Verification）

| 检查项 | 执行命令 | 实测结果 |
|---|---|---|
| 离线回归测试 | `python -B -m pytest -p no:cacheprovider -q` | `21 passed`（覆盖版本归属、重复片段、数值边界与文件哈希变更） |
| Skill 打包规范检查 | `python -B tools/pack_check.py` | `PACK_CHECK PASS`（10 UTF-8 files, 60,432 bytes / 59.0 KB） |
| 离线双版本回放 | `python -B examples/demo.py` | 仅用 Python 3.10+ 标准库离线复核 6 组摘要版本归属 |
