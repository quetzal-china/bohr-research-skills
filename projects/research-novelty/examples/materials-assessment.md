# 选题评估 · materials-ood-2026-public-demo

状态 completed

材料性质预测立项中，数据库跨版本评估是否已有实证先例？对化学族覆盖度做匹配后，跨版本误差差距还能否重复观察？

从创新声明移除一般性的跨版本评价。优先把贡献改写为可验证的覆盖度匹配实验；只有数据对齐和预先登记的保留量达标后，才运行固定模型对照。将匹配前后误差差、纳排比和按化学族的区间一并报告。

## 创新陈述

- C1 · 有同范围先例 · 使用数据库后续版本中的新增无机材料对既有材料性质模型做跨版本泛化评价，是拟议评估协议的创新。
  - 证伪条件 · 找到一项既有研究用早版训练或取模型、以后版新增材料作为持出样本并报告性能。
  - 同范围先例 10.1038/s41467-023-42992-y, 10.1038/s41524-023-01012-9
  - 相邻工作 未确认
- C2 · 存在近邻或部分重合 · 在测试样本量与训练分布的化学族覆盖度匹配后，量化跨版本相对同版本形成能 MAE 的剩余差距。
  - 证伪条件 · 找到同一材料数据库、同一形成能目标、匹配化学族覆盖度与样本数、并报告两种划分的配对 MAE 差异的研究。
  - 同范围先例 未确认
  - 相邻工作 10.1007/s00339-026-09940-1, 10.1038/s41467-023-42992-y, 10.1038/s41524-024-01426-z

## 来源与比较

- ROB · include · 直接检验 Materials Project 跨版本泛化。 [A critical examination of robustness and generalizability of machine learning prediction of materials properties](https://doi.org/10.1038/s41524-023-01012-9)
- RED · include · 直接用新增材料作为跨版本测试，也研究训练集冗余。 [Exploiting redundancy in large materials datasets for efficient machine learning with less data](https://doi.org/10.1038/s41467-023-42992-y)
- MDH · include · 研究随机划分与相似度冗余偏差。 [MD-HIT: Machine learning for material property prediction with dataset redundancy control](https://doi.org/10.1038/s41524-024-01426-z)
- DISC · include · 材料发现前瞻评价的边界近邻，摘要区分两类不同目标。 [Matbench Discovery — A framework to evaluate machine learning crystal stability predictions](https://arxiv.org/abs/2308.14920)
- DISC-JOURNAL · exclude · 记录同一工作的期刊版本，本例证据取自公开预印本，独立工作数只计一次。 [A framework to evaluate machine learning crystal stability predictions](https://doi.org/10.1038/s42256-025-01055-1)
- RARE · include · Materials Project 形成能完整案例，以稀有元素切分评价分布偏移。 [Interpretable formation-energy structure from composition, density, and band-gap descriptors](https://doi.org/10.1007/s00339-026-09940-1)
- SHIFT · pending · 索引提示有化学族留出与等样本量随机对照。出版社正文未能核查，组合对照和目标尚未判定。 [A controlled framework for chemistry-shift evaluation in descriptor-based materials screening](https://www.sciencedirect.com/science/article/pii/S092702562600546X)

### C1 × ROB

- object · same · 早版及新版测试来自 Materials Project 材料数据库。 [ROB/E1 (Abstract)]
- target · same · 目标是判断早版训练的模型面对新版新增材料的泛化性能。 [ROB/E1 (Abstract)]
- method · same · 训练数据取自 2018 版，测试材料取自 2021 版。 [ROB/E1 (Abstract)]
- comparison · same · 被测模型是 2018 版训练的模型，用新材料作持出评价。 [ROB/E1 (Abstract)]
- evaluation · same · 文章实际评价新版试样的预测性能退化。 [ROB/E1 (Abstract)]

### C1 × RED

- object · same · 研究大型材料性质数据集中的材料结构。 [RED/E1 (Discussion)]
- target · same · 比较跨版本新增材料上的性质预测表现。 [RED/E1 (Discussion)]
- method · same · 新版新增条目直接作为 OOD 测试集。 [RED/E1 (Discussion)]
- comparison · same · 以既有训练集为基础，新增材料不用于训练。 [RED/E1 (Discussion)]
- evaluation · same · 实际比较不同训练集在跨版本测试集上的预测性能。 [RED/E1 (Discussion)]

### C2 × ROB

- object · same · 使用 Materials Project 早版训练并测较新版。 [ROB/E1 (Abstract)]
- target · unknown · 所引片段报告整体泛化退化，尚需抽取具体形成能子表。
- method · unknown · 这个结果本身无法确认样本数及化学族覆盖匹配。
- comparison · same · 文章报告了历史版本训练与最新数据库评价。 [ROB/E1 (Abstract)]
- evaluation · unknown · 需核对是否以拟议的配对 MAE 和化学族重采样定义估计量。

### C2 × RED

- object · same · 研究覆盖 Materials Project 的版本留出任务。 [RED/E1 (Discussion)]
- target · same · 研究包括形成能等性质预测目标。 [RED/E2 (Results · Dataset selection)]
- method · different · 文章比较训练样本裁剪策略，本提案固定训练并匹配测试集。 [RED/E1 (Discussion)]
- comparison · same · 同时考察 ID 数据与后续新增材料。 [RED/E1 (Discussion)]
- evaluation · unknown · 没有从所引段确认配对 MAE 差及按族区间。

### C2 × MDH

- object · same · 研究使用 Materials Project 结构与性质数据。 [MDH/E2 (Fig. 1)]
- target · same · 工作明确覆盖组成或结构表示下的形成能预测。 [MDH/E1 (Abstract)]
- method · different · 处理重复性的方法是相似性去冗余，本提案在测试端匹配覆盖度。 [MDH/E1 (Abstract)]
- comparison · unknown · 摘要引用不足以确认与拟议数据库版本设定完全同口径。
- evaluation · unknown · 需核对按化学族重采样的配对区间。

### C2 × DISC

- object · unknown · 工作评估前瞻材料发现，与指定数据库两版匹配范围尚未对齐。
- target · different · 主任务评估热力学稳定性，拟议主要指标对应形成能回归。 [DISC/E1 (Abstract)]
- method · unknown · 摘要未说明拟议化学族覆盖匹配。
- comparison · unknown · 摘要未说明同版本对后续版本的匹配对照。
- evaluation · unknown · 稳定性任务与形成能 MAE 差不能直接互换。

### C2 × RARE

- object · same · 材料来自 Materials Project。两版数据的精确边界需另核。 [RARE/E2 (§3.2)]
- target · same · 比较形成能预测误差和分布偏移。 [RARE/E1 (§3.3 / Fig. 3a)]
- method · different · 稀有元素定义域外集合。本提案匹配化学族覆盖度后研究时间维度。 [RARE/E1 (§3.3 / Fig. 3a)]
- comparison · different · 比较稀有元素与 IID 测试；本提案比较同版本持出与后续版本新增。 [RARE/E1 (§3.3 / Fig. 3a)]
- evaluation · unknown · 已报告绝对误差分布，需查是否使用配对的按族重采样区间。

## 可行性

- 数据库版本保留及版本划分有实证先例 · verified · 核对拟用两个快照的下载许可、哈希和公开标签。 [RED/E1]
- 两版中形成能参考、单位和条目 ID 有可信映射 · unknown · 固定快照和每原子单位，核对 ID、结构近重和重复材料的能量校准。未通过则停。
- 化学族覆盖匹配后保有足够重叠 · assumption · 匹配前冻结元素集作为化学族规则，报告丢弃比例与保留族数；不足以估计区间时只交付可行性统计。
- 基线可在研究组预算内复跑 · unknown · 先用固定组成描述符和单个 CPU 回归模型做限时小试。记录数据、训练和留出推理成本，再确定完整预算。

## 不确定性

- biases · 不同论文的泛化降幅无法直接合并。相对于同一数据的减量模型，和相对于早版模型的部署退化是两类问题。 [ROB/E1, RED/E1]
- gaps · 找到跨版本评价先例，尚无足够证据判断当前定义的匹配对照是否已有实现。下一步先取得 SHIFT 正文，核对等样本量对照、化学族分层与时间切分，再追踪近邻引用链。 [RED/E1, MDH/E1, RARE/E1]
- unknowns · 没有在此演示中下载形成能快照、训练模型或测算 MAE。F2、F3、F4 仍待小试。

## 原文摘录

- ROB/E1 · Abstract · “ML models trained on Materials Project 2018 can have severely degraded performance on new compounds in Materials Project 2021”
- RED/E1 · Discussion · “Using new materials in newer database versions as the out-of-distribution test set”
- RED/E2 · Results · Dataset selection · “formation energy, band gap, and bulk modulus data”
- MDH/E1 · Abstract · “a redundancy reduction algorithm for material datasets. Applying MD-HIT to composition- and structure-based formation energy and band gap prediction problems”
- MDH/E2 · Fig. 1 · “Materials Project (MP)”
- DISC/E1 · Abstract · “the disconnect between thermodynamic stability and formation energy”
- RARE/E1 · §3.3 / Fig. 3a · “the rare-element OOD subset displays a broader error distribution than the IID test set”
- RARE/E2 · §3.2 · “DFT-derived quantities in the Materials Project dataset”

## 变更记录

- 将常规数据库版本留出从拟议创新改为既有比较基线。 RED 展示相同类别的先例。 [RED/E1]
- 同期刊与预印本归为一个 Matbench Discovery 研究。 同一基准与研究团队。 [DISC/E1]

## 检索与筛选

- scope · 检索原始研究中明确评估材料性质或晶体稳定性泛化的工作。以公开同行评议期刊文章为主，检索截至 2026-12-12。示例为针对性查证。
- include · 直接使用数据库版本划分、材料相似性或晶体稳定性前瞻划分并报告评价的原始研究。
- exclude · 镜像和早期版本、应用新闻、纯软件使用指南、只报告随机拆分的研究。
- stop · 找到并核查直接版本留出、相似性对照和目标不同的邻近基准后做一轮针对性检索。保留无法打开的最近邻，对匹配对照的先例留待确认。
- 2026-12-12 · Web search / publisher · Li 2023 materials machine learning benchmark data redundancy out of distribution leave one cluster out material project Nature · 核对跨版本鲁棒性、数据冗余与 MD-HIT 三篇出版社全文的相关段。
- 2026-12-12 · Web search / arXiv · Matbench Discovery benchmark machine learning energy thermodynamic stability WBM train on Materials Project doi Riebesell · 查到 Matbench Discovery 期刊与预印本；选用公开预印本摘要说明近邻任务的目标差异。
- 2026-12-12 · Web search / Springer / ScienceDirect · Materials Project formation energy prediction temporal split matched chemical families test size coverage stratified mean absolute error benchmark composition distribution shift · 核查两项 2026 近邻。Springer 全文可读，ScienceDirect 页面正文未成功获取，留作待核查候选。
