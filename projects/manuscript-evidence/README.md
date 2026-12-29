# 学术稿件的事实与口径复核

<p align="left">
  <img src="https://img.shields.io/badge/Python-3.10%2B%20Stdlib-55524C?style=flat-square&labelColor=141413" alt="Python 3.10+ Stdlib">
  <img src="https://img.shields.io/badge/Offline%20Tests-24%20passed-2B5E4E?style=flat-square&labelColor=141413" alt="24 passed">
  <img src="https://img.shields.io/badge/Pack%20Check-PASS%20(12%20files)-2B5E4E?style=flat-square&labelColor=141413" alt="Pack Check PASS">
  <img src="https://img.shields.io/badge/Interactive-Offline%20HTML%20Viewer-C85D3E?style=flat-square&labelColor=141413" alt="Offline HTML Viewer">
</p>

> [!TIP]
> **核心亮点（Highlights）**
> - **数值未变但口径已变**：同一均值显示为 `42.1 ppb`，前稿按 `4673/111` 天计算、修订稿按 `4887/116` 天计算；通过稳定键绑定与 `changed_scope_keys` 精准拦截“数字相同却漏改解释”的隐蔽修订错误。
> - **离线双版本审阅页**：提供单文件浏览器 [双版本阅读页](examples/review.html)，逐格核对两版计算式、自由度与稿件落点（测速稿 37 处、空气质量稿 19 处）。
> - **独立统计复算**：零外部依赖实现双侧 t 分位数与分组条件性 95% 置信区间复算，并与 Rdatasets 253 条公开记录逐行核对。

同为 **42.1 ppb**，一稿按 111 天计算，修订稿按 116 天计算。作者需要知道哪些段落的解释随之改变。

下载 [双版本阅读页](examples/review.html) 后用浏览器离线打开，选择「纽约臭氧」的 `mean`，核对两版计算式，再切到「连续测速」的 `cluster_ci`，查看区间、自由度和同稿落点。可直接阅读两份编辑稿：[测速实验](examples/speed-draft.md) · [空气质量](examples/ozone-draft.md)。

---

## 快速开始（Quickstart）

[Agent 使用指南](skill/SKILL.md)介绍从材料组织、证据判断到章节交稿的步骤。手稿需要复用一条事实时，可用 [登记表](skill/facts.csv) 为数字、单位、必要的范围条件和引文分配稳定键，在 [Markdown 模板](skill/sample.md) 中标明落点。工具以 UTF-8 工作，使用 Python 3.10+ 标准库。

```sh
python skill/bind.py skill/sample.md skill/facts.csv output/first
python examples/demo.py --out output/papers
python examples/present.py output/read.html
python -B -m pytest -p no:cacheprovider -v
python tools/pack_check.py
```

使用未占用的输出路径，测试另需 `pytest`。示例产物位于 `output/papers` 下。每篇两个版本，各含可编辑的 `draft.md` 和逐条回查的 `evidence.json`。v2 增加 `changes.diff`。修订时把作者改动先合回模板，在新调用中加 `--previous 旧版目录`。登记值或分析口径改变后，先审 `changed_value_keys` 和 `changed_scope_keys`，再核对实体文件与上下文。详见 [字段与限制](skill/METHOD.md)。

---

## 两次版本复核

原始数据均为公开记录。两版稿件是本项目自编的修订情境。所有统计值均来自原始记录及声明的分析规则。

| 材料 | 前稿 | 修订稿 | 读者可复核的差异 |
|---|---|---|---|
| 纽约 1973 年 5–9 月空气质量 | 六列均有观测，`4673/111` | Ozone 可用，`4887/116` | 两个均值均显示为 `42.1 ppb`。数值文本相同，分母及筛选依据改变。153 个日期中 37 天缺臭氧读数。 |
| Michelson 于 1879 年的测速 | 按原实验编号截取前四组 | 采用全部五组，每组 20 次 | 按实验均值计算，平均值由 `299857.6` 更新为 `299852.4 km/s`。五组的条件性 95% 区间为 `[299809.7, 299895.1] km/s`。 |

在同一批登记及稿件中，只比较 `mean` 的显示值会漏掉臭氧均值的分母变化。完整记录还能看到六月计入天数仍为 9，但筛选条件改变。文字差异本身可以看出总天数的变化，口径复核则直接把计算式附回仍显示相同均值的两个位置。

测速修订稿有 37 个登记落点，空气质量修订稿有 19 个。落点包括数值、引用和未显示的上下文标志。一次复用一条登记能避免在表格与摘要中单独输入不同数值。证据表无法判断作者提供的数值本身是否正确。要求同一行显示前提时，可在 `requires` 填入对应键。测试用自编错例移除限定语并保留全部数字，结果提示回查。

---

## 原始证据与复算

- [R morley 说明](https://stat.ethz.ch/R-manual/R-devel/library/datasets/html/morley.html)给出量纲、减去 299000 的编码、测量年份及五组设计。[R 源码镜像数据表](https://raw.githubusercontent.com/wch/r-source/trunk/src/library/datasets/data/morley.tab)以 `Expt` 和 `Run` 定位。[Stigler 书目](https://api.crossref.org/works/10.1214/aos/1176343997)仅核题录。历史论文原表未逐行校读。
- [R airquality 说明](https://stat.ethz.ch/R-manual/R-devel/library/datasets/html/airquality.html)给出测点和时间窗。[R 源码镜像数据表](https://raw.githubusercontent.com/wch/r-source/trunk/src/library/datasets/data/airquality.tab)以 `Month`、`Day` 定位。保留有 Ozone 的日期与保留六列都有值的日期是两个问题。数据不足以判定缺测机制。
- 两表另与 Rdatasets 导出 [morley](https://github.com/vincentarelbundock/Rdatasets/blob/master/csv/datasets/morley.csv)、[airquality](https://github.com/vincentarelbundock/Rdatasets/blob/master/csv/datasets/airquality.csv) 逐行比对，253 条记录在处理行名和缺失符号后全部一致。它们是相同数据的两种表示。

默认离线示例读 [充分统计量与源哈希](examples/statistics.json)。若要从实际数据执行，可将两张表原样放在 `raw` 目录，保留原文件名，并运行 `python examples/demo.py --raw raw`。也可选择 `python examples/demo.py --live` 读取上方两份公开表格。镜像更新或换行变化造成哈希不符时，先复查原始数据及导出格式。

[复算代码](examples/recompute.py)对各实验等权，以组均值标准差除以实验组数的平方根计算标准误。用余弦积分与二分法求双侧 t 分位数，限定于两个版本所需的四个自由度。用 SciPy 另算四个分位数和两版区间，一位小数下结果均一致。把各读数看成独立时的较窄区间仅描述假设敏感性。组间漂移、系统误差和独立性均不能由这几组数据充分判定。两种区间均不用于推断真空光速。

---

## 使用边界

章节设计、推论和文字来自作者或 Agent。绑定工具本身不解析全部 Word、图像或音视频，不访问私人资料库，也不检查引文是否足以支持结论。示例不测真实人工节时、评审意见或平台分数。审计产物包含原始登记内容，分享前请逐项核对权限。

---

## 验证清单（Verification）

| 检查项 | 执行命令 | 实测结果 |
|---|---|---|
| 离线回归测试 | `python -B -m pytest -p no:cacheprovider -q` | `24 passed`（含口径变更拦截、前提缺失告警与统计复算） |
| Skill 打包规范检查 | `python -B tools/pack_check.py` | `PACK_CHECK PASS`（12 UTF-8 files, 45,833 bytes） |
| 交互式双版本审阅页 | 浏览器打开 `examples/review.html` | 离线查看 37 + 19 处落点与双版本计算式差异 |
