# 系统性文献综述 · darcy-fno-bounded-2026-12

在有限的二维稳态 Darcy 文献快照里，与 FNO 对照的数值误差结果在哪些条件下成立？评估设计能否横比？

处理状态 partial

## 证据结论

- 固定网格 · 原始 FNO · 原始 FNO 表4在抽取的两个同分辨率端点均低于 PCANN；这个结果的基线和任务条件可复核。 [FNO-85, FNO-421]
- 固定网格与超分辨率 · U-NO · U-NO 表1 两个网格端点的误差低于同表 FNO；表2的零样本跨网格对照也较低。超分辨率与同网格结果分别呈现。 [UNO-85, UNO-421, UNO-SR]
- PDEBench 的同参数比较 · β=1.0 时 U-Net 的 nRMSE 为 0.033，FNO 为 0.064。PDEBench 的 nRMSE 与其它论文报告的相对误差保留为单独分组。 [PDE-1, FNO-85, UNO-85]
- 数据效率及参数转移 · TU Delft · 在 400 个标注样本条件，加入物理残差训练后同分布相对 L2 从 0.160 降到 0.088，转移到 β=0.1 时由 7.782 到 7.834。转移下残差 MSE 从 2782 到 32，说明该设置中更低残差与更低解误差可以分离。 [DE-ID-400-L2, DE-OOD-400-L2, DE-OOD-400-RES]
- 跨研究结论 · 这组观测不足以给模型做全局顺序。控制条件、比较对象、指标或训练集不同；缺少统一方差和独立重复。下一步优先补查 PILNO 并统一实验定义。
- FNO 骨干物理损失 · 原始 PINO · 表1 Darcy 的三列均显示加入 PDE 损失时误差更小。表2只比较 DeepONet 和 PINO，不能用表2复算本文 FNO 骨干比较。原表中的倍率标签按原样登记。 [PI-LOW, PI-2X, PI-4X]

## 检索范围

2020–2026 英文公开原始研究；二维 Darcy 系数到稳态解；存在 FNO 的同实验数值对照。公开快照为定向发现的七份报告。

回取首次锁定的五份全文；补充查询所得最新候选只进入题录队列，保留待查。

- Q-A · Web search + arXiv PDF · 2026-12-12 · FNO Li Fourier Neural Operator parametric Partial Differential equations Table 1 Darcy relative L2 0.0108 0.0098 arxiv 2010.08895 · 目标记录回取；锁定早期基线 FNO 的 arXiv 文本。
- Q-B · Web search + arXiv PDF · 2026-12-12 · PDEBench Takamoto FNO 2D Darcy nRMSE table 2210.07182 arxiv; U-NO U-shaped neural operators Darcy relative L2 2d arxiv 2204.11127 PINO Darcy Table comparative relative errors · 按记录的论文标题与标识复查；观察到同一 FNO 记录再次命中。
- Q-C · Web search + TU Delft repository + arXiv · 2026-12-12 · arxiv PINO Physics Informed Neural Operator 2111.03794 Darcy FNO relative L2 Table 3 Darcy · 筛选原始 PINO、自训练对照及二手综述题录。
- Q-D · Web search + arXiv version history · 2026-12-12 · Physics-Informed Laplace Neural Operator for Solving Partial Differential Equations DOI Darcy PILNO; 2010.08895v1 arxiv Fourier Neural Operator v2 2020 date PDEBench · 题录版本补查。仅最新候选的摘要进入此快照，待全文。

## 筛选流转

- retrieved_records · 9 · R-FNO, R-FNO-AGAIN, R-FNO-V1, R-PDE, R-UNO, R-PINO, R-DELFT, R-REVIEW, R-PILNO
- duplicate_records · 1 · R-FNO-AGAIN
- alternate_version_records · 1 · R-FNO-V1
- reports_screened · 7 · FNO, PDE, UNO, PINO, DELFT, REVIEW, PILNO
- title_excluded_reports · 1 · REVIEW
- title_pending_reports · 0
- full_reports_sought · 6 · FNO, PDE, UNO, PINO, DELFT, PILNO
- full_reports_read · 5 · FNO, PDE, UNO, PINO, DELFT
- full_excluded_reports · 0
- full_pending_reports · 1 · PILNO
- included_reports · 5 · FNO, PDE, UNO, PINO, DELFT
- included_studies · 5 · S-DELFT, S-FNO, S-PDE, S-PINO, S-UNO

## 逐报告判定

- FNO · Li 等原始 FNO · 题录 原始研究，可能有二维 Darcy 的 FNO 数值对照。
  - 全文 查到符合任务范围的同实验基线对照。 · §5.2 与附录表4 / PDF p15。 [原文](https://arxiv.org/pdf/2010.08895v3)
- PDE · Takamoto 等 PDEBench · 题录 原始研究，可能有二维 Darcy 的 FNO 数值对照。
  - 全文 查到符合任务范围的同实验基线对照。 · §4、附录 D.4、表8 / PDF p31。 [原文](https://arxiv.org/pdf/2210.07182)
- UNO · Rahman 等 U-NO · 题录 原始研究，可能有二维 Darcy 的 FNO 数值对照。
  - 全文 查到符合任务范围的同实验基线对照。 · §4.4、表1 与表2 / PDF p9。 [原文](https://arxiv.org/pdf/2204.11127)
- PINO · Li 等原始 PINO · 题录 原始研究，可能有二维 Darcy 的 FNO 数值对照。
  - 全文 §3 确认 FNO 骨干。表1给出 Darcy 的纯数据与数据加 PDE 损失成对误差。表2为另一项对照。 · §3 / PDF p7、§4.1 表1 / PDF p12。 [原文](https://arxiv.org/pdf/2111.03794)
- DELFT · TU Delft 数据效率研究报告 · 题录 原始研究，可能有二维 Darcy 的 FNO 数值对照。
  - 全文 查到符合任务范围的同实验基线对照。 · 图2、表4a / PDF p10；表5a / PDF p21。 [原文](https://repository.tudelft.nl/file/File_2ef614e3-4424-4fd2-850d-797386ba7efa?preview=1)
- REVIEW · 架构和训练方法综述 · 题录 题名和摘要表明为二手综述，未作为本例原始研究。
- PILNO · 2026 Journal of Computational Physics 最新候选 · 题录 原始研究，可能有二维 Darcy 的 FNO 数值对照。
  - 全文 已发现真实题录，本例尚未回取该版本全文；保留待审而不定为不合格。 · DOI 落地页摘要。 [原文](https://www.sciencedirect.com/science/article/abs/pii/S0021999126006406)

## 按结局与研究设计保留的证据

### 方程残差 · Residual MSE · 标注样本量参数转移

- DE-OOD-20-RES · PINO 133，FNO 5282 reported MSE。n=20，ρ=0.1，三种子；β=0.1 转移 · 表5a / PDF p21。 [原文](https://repository.tudelft.nl/file/File_2ef614e3-4424-4fd2-850d-797386ba7efa?preview=1)
- DE-OOD-400-RES · PINO 32，FNO 2782 reported MSE。n=400，ρ=0.1，三种子；β=0.1 转移 · 表5a / PDF p21。 [原文](https://repository.tudelft.nl/file/File_2ef614e3-4424-4fd2-850d-797386ba7efa?preview=1)
- DE-OOD-2000-RES · PINO 22，FNO 2786 reported MSE。n=2000，ρ=0.1，三种子；β=0.1 转移 · 表5a / PDF p21。 [原文](https://repository.tudelft.nl/file/File_2ef614e3-4424-4fd2-850d-797386ba7efa?preview=1)

### 方程残差 · Residual MSE · 标注样本量同分布比较

- DE-ID-20-RES · PINO 132，FNO 5334 reported MSE。n=20，ρ=0.1，三种子；同分布拆分 · 表4a / PDF p10。 [原文](https://repository.tudelft.nl/file/File_2ef614e3-4424-4fd2-850d-797386ba7efa?preview=1)
- DE-ID-400-RES · PINO 29，FNO 2849 reported MSE。n=400，ρ=0.1，三种子；同分布拆分 · 表4a / PDF p10。 [原文](https://repository.tudelft.nl/file/File_2ef614e3-4424-4fd2-850d-797386ba7efa?preview=1)
- DE-ID-2000-RES · PINO 20，FNO 2841 reported MSE。n=2000，ρ=0.1，三种子；同分布拆分 · 表4a / PDF p10。 [原文](https://repository.tudelft.nl/file/File_2ef614e3-4424-4fd2-850d-797386ba7efa?preview=1)

### 解预测误差 · Relative L2 · 标注样本量参数转移

- DE-OOD-20-L2 · PINO 7.464，FNO 7.665 ratio。n=20，ρ=0.1，三种子；β=0.1 转移 · 表5a / PDF p21。 [原文](https://repository.tudelft.nl/file/File_2ef614e3-4424-4fd2-850d-797386ba7efa?preview=1)
- DE-OOD-400-L2 · PINO 7.834，FNO 7.782 ratio。n=400，ρ=0.1，三种子；β=0.1 转移 · 表5a / PDF p21。 [原文](https://repository.tudelft.nl/file/File_2ef614e3-4424-4fd2-850d-797386ba7efa?preview=1)
- DE-OOD-2000-L2 · PINO 7.837，FNO 7.89 ratio。n=2000，ρ=0.1，三种子；β=0.1 转移 · 表5a / PDF p21。 [原文](https://repository.tudelft.nl/file/File_2ef614e3-4424-4fd2-850d-797386ba7efa?preview=1)

### 解预测误差 · Relative L2 · 标注样本量同分布比较

- DE-ID-20-L2 · PINO 0.201，FNO 0.228 ratio。n=20，ρ=0.1，三种子；同分布拆分 · 表4a / PDF p10。 [原文](https://repository.tudelft.nl/file/File_2ef614e3-4424-4fd2-850d-797386ba7efa?preview=1)
- DE-ID-400-L2 · PINO 0.088，FNO 0.16 ratio。n=400，ρ=0.1，三种子；同分布拆分 · 表4a / PDF p10。 [原文](https://repository.tudelft.nl/file/File_2ef614e3-4424-4fd2-850d-797386ba7efa?preview=1)
- DE-ID-2000-L2 · PINO 0.065，FNO 0.132 ratio。n=2000，ρ=0.1，三种子；同分布拆分 · 表4a / PDF p10。 [原文](https://repository.tudelft.nl/file/File_2ef614e3-4424-4fd2-850d-797386ba7efa?preview=1)

### 解预测误差 · Relative error · 同网格固定拆分

- UNO-85 · U-NO† 0.73，FNO 0.87 %。s=85 · 表1 / PDF p9。 [原文](https://arxiv.org/pdf/2204.11127)
- UNO-421 · U-NO† 0.57，FNO 0.78 %。s=421 · 表1 / PDF p9。 [原文](https://arxiv.org/pdf/2204.11127)

### 解预测误差 · Relative error · 同网格固定拆分

- FNO-85 · FNO 0.0108，PCANN 0.0299 ratio。s=85 · 表4 / PDF p15。 [原文](https://arxiv.org/pdf/2010.08895v3)
- FNO-421 · FNO 0.0098，PCANN 0.0299 ratio。s=421 · 表4 / PDF p15。 [原文](https://arxiv.org/pdf/2010.08895v3)

### 解预测误差 · Relative error · 零样本网格转移

- UNO-SR · U-NO† 8.3，FNO 23.9 %。s=85 训练，s=421 测试 · 表2 / PDF p9。 [原文](https://arxiv.org/pdf/2204.11127)

### 解预测误差 · Solution error · 低网格数据配高网格物理损失

- PI-LOW · FNO 数据+PDE 5.23，FNO 仅数据 5.41 %。列 low；沿用原表标签；1,000 个低分辨率训练样本 · 表1 / PDF p12。 [原文](https://arxiv.org/pdf/2111.03794)
- PI-2X · FNO 数据+PDE 1.56，FNO 仅数据 9.01 %。列 2×；沿用原表标签；1,000 个低分辨率训练样本 · 表1 / PDF p12。 [原文](https://arxiv.org/pdf/2111.03794)
- PI-4X · FNO 数据+PDE 1.58，FNO 仅数据 9.46 %。列 4×；沿用原表标签；1,000 个低分辨率训练样本 · 表1 / PDF p12。 [原文](https://arxiv.org/pdf/2111.03794)

### 解预测误差 · nRMSE · 同参数独立评价

- PDE-1 · U-Net 0.033，FNO 0.064 ratio。β=1.0 · 表8 / PDF p31。 [原文](https://arxiv.org/pdf/2210.07182)

### 资源用量 · Training memory · 报告内资源测量

- UNO-MEM · U-NO† 166，FNO 214 MB。单训练实例反传，表1按多种分辨率报告平均值 · 表1 / PDF p9。 [原文](https://arxiv.org/pdf/2204.11127)

## 证据质量与适用范围

- FNO · split · met · 说明同网格训练测试和训练、测试数。 · §5.2
- FNO · contrast · met · FNO 与 PCANN 位于相同网格列。 · 表4
- FNO · metric · met · 以相对误差报告，抽取无量纲原值。 · §5 与表4
- FNO · variance · unclear · 所抽取表格未给逐列跨随机种子方差。 · 表4
- PDE · split · met · 给出数据生成条件与评测分割。 · §4；附录 D.4
- PDE · contrast · met · 在相同 β 与指标行并列 U-Net 和 FNO。 · 表8
- PDE · metric · met · 明确区分 nRMSE 和边界等指标。 · 附录 E
- PDE · variance · unclear · 所抽取 Darcy 基线表为点值。 · 表8
- UNO · split · met · 2,000 个模拟中 250 个用于测试，并有验证选权重。 · §4.4
- UNO · contrast · met · 比较相同训练/测试分辨率条件。 · 表1、表2
- UNO · metric · met · 误差以百分数报告；超分辨率无需再训练。 · 表1、表2表注
- UNO · variance · concern · 一般实验说明三次重复，表2数值没有逐格不确定性。 · §4.3、表1、表2
- PINO · split · met · 说明训练 1000 个低分辨率实例及 500 个测试实例。 · §4.1 / PDF p12
- PINO · contrast · met · 共同 FNO 骨干上比较是否加入 PDE 损失。 · §3 / PDF p7，表1 / PDF p12
- PINO · metric · concern · 表头 low、2×、4× 与文中 11、61、211 网格未表述为同一倍率口径，保留原列名。 · 表1与其前段 / PDF p12
- PINO · variance · met · 说明 Darcy 误差的均值与标准误基于 500 个测试实例。 · §4.1 / PDF p12
- DELFT · split · met · 区分同分布的标注量和平移后的 β=0.1。 · 图2、§4.4、附录 D
- DELFT · contrast · met · 固定标注量分别比较相同 FNO 骨干上的两个目标。 · 表4a、表5a
- DELFT · metric · met · 相对 L2 衡量预测，PDE 残差 MSE 衡量一致性。 · 表4a、表5a表注
- DELFT · variance · concern · 报告三种子，方差是种子间波动，不能解释为独立研究间方差。 · 图2、表5a表注
- coverage · 仅是七份定向发现候选的有限快照，五份报告纳入，一份正文未核。无法据此估计查全率。
- bias · 作者团队可能复用常见 Darcy 数据族；多个分辨率或标注量来自同报告。存在数据集依赖、筛选者单一和出处选择偏倚。
- gaps · 需核查 PILNO 全文与新研究，补齐每项共同拆分、指标归一化和跨随机种子可比区间。现有证据不支持汇总效应。

## 变更记录

- 1.1 · 为后续版本与题录补查保留候选。原纳排与质量量表保持有效。
- PINO · exclude · include · §3 / PDF p7；表1 / PDF p12 · 独立复核找到表1的 FNO 骨干对照。初筛只留意了表2，按原规则纠正。
