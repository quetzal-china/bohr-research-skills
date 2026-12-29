# 文献研究质量评价 · 最好的一次能代表平常吗？

<p align="left">
  <img src="https://img.shields.io/badge/Python-3.10%2B%20Stdlib-55524C?style=flat-square&labelColor=141413" alt="Python 3.10+ Stdlib">
  <img src="https://img.shields.io/badge/Offline%20Tests-27%20passed-2B5E4E?style=flat-square&labelColor=141413" alt="27 passed">
  <img src="https://img.shields.io/badge/Pack%20Check-PASS%20(11%20files)-2B5E4E?style=flat-square&labelColor=141413" alt="Pack Check PASS">
  <img src="https://img.shields.io/badge/Interactive-Offline%20HTML%20Viewer-C85D3E?style=flat-square&labelColor=141413" alt="Offline HTML Viewer">
</p>

> [!TIP]
> **核心亮点（Highlights）**
> - **峰值 vs. 典型表现严格拆解**：回查 [Mosbach 等 v1 表 1](https://arxiv.org/pdf/2006.04884v1#page=8)（25 随机种子 RTE 开发集：均值 `52.3`、最大值 `71.1`，差值 **18.8 分**），防止后续引用将择优峰值误当作典型均值。
> - **交互式离线复核表**：内置单文件 [离线复核表 (recheck.html)](examples/recheck.html)，支持切换“仅摘要 → 加入方法与表格 → 复评两项分歧 → 补查指标定义”，直观呈现 18 项检查点由 `1 → 15` 项获证及 3 项仍缺证的证据消融过程。
> - **可选原始 PDF 逐页校验**：核心流程仅用 Python 3.10+ 标准库；可选配合 PyMuPDF 验证原始 PDF SHA-256 与物理页内短语唯一性。

下载 [离线复核表](examples/recheck.html) 后用浏览器打开。选择 Mosbach 等，依次切换「加入方法与表格摘录」「复评两项分歧」「补查指标定义后」。观察测量一项怎样恢复判断，训练预算一项为何仍待查。页面仅在点击论文链接时联网。

对同一实验，峰值、典型运行、预算内择优后能得到的结果分别回答不同问题。这个工具把目标主张、检查点和原文位置放在一起，按证据范围重放判断。适用于团队审阅和检索结果的初筛。文献类型及关键维度由使用者确定。

[工作流规范 (SKILL.md)](skill/SKILL.md) · [数据接口与字段](skill/METHOD.md) · [离线复核表](examples/recheck.html)

---

## 快速开始（Quickstart）

Python 3.10+，主流程只用标准库。运行测试需要 `pytest`。下列示例输出到新路径。

```sh
python examples/demo.py
python examples/disputes.py --out adjudication.json
python skill/review.py skill/sample.json sample-result.json
python tools/pack_check.py
python -B -m pytest -p no:cacheprovider -v
```

### 用原始 PDF 逐页检查（可选）

下载上述三份指定版本 PDF 为 `originals/bert2.pdf`、`originals/dodge.pdf`、`originals/mosbach.pdf`。可选安装 PyMuPDF（核查环境 2.2）。数字页码从 PDF 首页算 1。示例先验证 SHA-256，再核对物理页内短语的唯一性，采用 NFKC、空白归一和英文小写字母间行末断词拼接。PDF 重排、扫描件或文件不同应重新人工核对。原始 PDF 不随仓库发布。

```sh
python examples/demo.py --pdf-dir originals
python examples/disputes.py --pdf-dir originals
```

---

## 一个可查的差值

[Mosbach 等 v1，第 8 页表 1](https://arxiv.org/pdf/2006.04884v1#page=8)列出 25 个随机种子的 RTE 开发集结果。该表标作 Devlin 等的实现，标准差、均值、中位数、最大值依次为 `7.2`、`52.3`、`47.3`、`71.1`。最大值比均值高 **18.8 个表内分数点**。均值和峰值同时列出，风险在于后续引用时把其中一个当成另一个。不能据此指控原作者选择性隐瞒，也不能把该行当作 Devlin 原文中的报告值。

- [Devlin 等 v2，第 6 页](https://arxiv.org/pdf/1810.04805v2#page=6)写明主实验中按开发集选择模型。[第 8 页](https://arxiv.org/pdf/1810.04805v2#page=8)另有五次运行的开发集均值，不能用它补齐主表的随机重复次数。
- [Dodge 等 v1，第 3 页](https://arxiv.org/pdf/2002.06305v1#page=3)报告初始化与数据顺序的交叉试验，三项任务各 625 次，另一个任务 225 次。`25 × 25` 个组合不能当作 625 个独立初始化。[图 1](https://arxiv.org/pdf/2002.06305v1#page=4)把最佳表现和试验预算联系起来。

---

## 证据消融与分歧复评

[示例数据](examples/evidence.json)保留短摘录、位置、文件哈希和示例判断。按相同的 18 个预设检查点，保留摘要片段时仅 1 项判断仍具所列锚点，加入预选方法和表格片段后有 15 项，另 3 项仍缺证据。这个消融实验只能检验已有判断对证据范围的依赖。摘录由作者选择，判断也是预先编写的，既未测量完整摘要所能支持的全部信息，也未获得人工准确率或平台分数。

在第 3 篇上额外让另一 AI 阅读不含篇名和原始标签的摘录说明。脚本只重放两处有异议的判定，第二次意见经简写，定位由示例作者整理。测量项在补查 [第 3 页 RTE 定义](https://arxiv.org/pdf/2006.04884v1#page=3)后有据可查。早停描述本身不足以证明各方案享有相同调参预算，报告项保留分歧。第二次阅读没有独立调取原文，提问略有改写，不能解释为盲测准确率或人类评审一致性。

---

## 在自己的检索结果中使用

按 [工作流](skill/SKILL.md) 记录来源、相关性及遗漏，按 [接口](skill/METHOD.md) 提交每篇的单位文本和逐项判断。桌面脚本检查用户提供的文本和位置，不会代为检索、读取未授权原文或判断论证语义。引文出现只能支持字面定位，仍需审阅者核对原表、反证和研究问题。

---

## 验证清单（Verification）

| 检查项 | 执行命令 | 实测结果 |
|---|---|---|
| 离线回归测试 | `python -B -m pytest -p no:cacheprovider -q` | `27 passed`（覆盖 18 项检查点消融、分歧复评与锚点哈希校验） |
| Skill 打包规范检查 | `python -B tools/pack_check.py` | `PACK_CHECK PASS`（11 UTF-8 files, 53,606 bytes / 52.4 KB） |
| 交互式离线复核页 | 浏览器打开 `examples/recheck.html` | 单文件离线切换摘要/方法表/分歧复评与定义补查状态 |
