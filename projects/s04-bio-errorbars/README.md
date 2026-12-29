# S04 · 生物学样本量与误差线规范出图 (`s04-bio-errorbars`)

<p align="left">
  <img src="https://img.shields.io/badge/Python-3.9%2B-55524C?style=flat-square&labelColor=141413" alt="Python 3.9+">
  <img src="https://img.shields.io/badge/Offline%20Tests-13%20passed-2B5E4E?style=flat-square&labelColor=141413" alt="13 passed">
  <img src="https://img.shields.io/badge/Pack%20Check-PASS-2B5E4E?style=flat-square&labelColor=141413" alt="Pack Check PASS">
  <img src="https://img.shields.io/badge/Standard-Nature%20%2F%20Cell%20STAR-C85D3E?style=flat-square&labelColor=141413" alt="Nature / Cell STAR">
</p>

> [!TIP]
> **核心亮点（Highlights）**
> - **杜绝伪重复**：技术重复先聚合到生物学个体，所有散点、样本量 `n` 与统计误差均基于独立生物学个体计算；配对设计自动执行全组 listwise 缺失剔除。
> - **线性与对数口径严格分离**：对数尺度在 `log10` 空间聚合技术重复并计算均值与 `SD` / `SEM` / `95% CI`（t 分布，`df = n - 1`），再还原为几何均值与不对称误差线。
> - **几何逆推级可核验**：标准 `gid` 标签（`pts-*`、`mean-*`、`err-*`、`pair-*`）与精确 `width_cm`，测试直接解析最终 `figure.svg` 坐标并反推所有统计量与 `numpy`/`scipy` 逐项核对。

将定量生物实验原始长表（`raw.csv`）与实验设计说明（`design.json`）直接转化为符合 Nature Portfolio / Cell Press 规范的可编辑矢量图（`figure.svg`）、600 dpi 位图（`figure.png`）与英文图注（`caption.txt`）。

[Agent Skill 规范](skill/SKILL.md) · [作品与验收说明](skill/SUBMISSION.md)

---

## 快速开始（Quickstart）

```sh
python -X utf8 skill/make_plot.py <raw.csv> <design.json> <output_dir>
```

运行依赖：Python 3.9+ 标准库以及 `matplotlib`、`numpy`、`scipy`。

---

## 核心特性

- **生物学个体优先**：技术重复先聚合到生物学个体，所有散点、样本量 `n` 与统计误差均基于生物学个体计算；非配对设计按 `(group, unit)` 独立识别，配对设计自动执行全组 listwise 缺失剔除。
- **线性与对数口径严格区分**：对数尺度先对原始测量值取 `log10`，在 `log10` 空间聚合技术重复并计算均值与 `SD` / `SEM` / `CI95`（t 分布，`df = n - 1`），再还原至原单位绘制于对数纵轴。
- **可逆推核验的 SVG**：`svg.fonttype = 'none'`、Arial 字体、`6–8 pt` 字号、精确宽度等于 `width_cm` 且高度 `<= 8 cm`，为散点（`pts-*`）、均值（`mean-*`）、误差线（`err-*`）、配对连线（`pair-*`）添加标准 `gid`。
- **规范英文图注**：严格对应中心度量（`arithmetic mean` vs `geometric mean`）、唯一误差线类型（`SD` / `SEM` / `95% CI`）、`unit_name` 与各组确切 `n`，以及技术重复聚合和配对剔除规则。

---

## 本地验证（Verification）

```sh
python -B -m pytest -v -p no:cacheprovider tests/test_s04.py
python -B tools/pack_check.py
```

| 检查项 | 执行命令 | 实测结果 |
|---|---|---|
| 自动化回归测试 | `python -B -m pytest -p no:cacheprovider -q tests/test_s04.py` | `13 passed`（含 SVG 坐标逆算核对与 7 类复杂边界组合） |
| Skill 打包规范检查 | `python -B tools/pack_check.py` | `PACK_CHECK PASS`（UTF-8 纯文本，无 `cv2` 或私有路径） |
