# {{experiment.title}}

## 摘要

{{historical}}的 {{group_count}} 次实验共含 {{run_count}} 条读数。各实验等权时，平均测速值为 {{mean}}。若{{condition}}，总体均值的 {{level}} 条件置信区间为 {{cluster_ci}}。结果描述这批历史记录的精度，无法校正共同的系统误差。

## 材料与方法

R 数据集 morley 记录了 {{historical}}的测量{{data_ref}}。每次实验含 {{run_size}} 条连续读数。按实验编号及组内次序核对记录后，将 Speed 加回 {{offset}}，再以每次实验的均值为分析单位。推断所用的实验数为 {{group_count}}，标准误取组均值的样本标准差除以实验次数的平方根。区间采用双侧 Student t 分位数，自由度为 {{group_df}}。

## 结果

各次实验中，相邻读数的 Pearson 相关系数介于 {{min_r}} 和 {{max_r}} 之间。由于每组大小相同，逐读数平均也得到 {{mean}}。两种计算的差别体现在区间宽度上（表 {{table_id}}）。

**表 {{table_id}}　{{group_count}} 次实验中，分析单位选择对测速均值区间的影响**

| 分析单位 | 单位数 | 自由度 | 均值 | {{level}} 条件置信区间 |
|---|---:|---:|---:|---:|
| 实验均值（{{condition}}） | {{group_count}} | {{group_df}} | {{mean}} | {{cluster_ci}} |
| 单次读数（{{run_condition}}） | {{run_count}} | {{run_df}} | {{mean}} | {{run_ci}} |

表注　第一行用实验间差异估计均值的标准误。第二行仅用于敏感性分析。各置信限保留一位小数。{{@method}}

## 讨论

按单次读数计算的区间较窄。相邻相关性只描述序列结构，不能验证实验之间的独立性。组数有限，且记录不足以分辨实验条件、仪器校准与时间变化的影响。这些区间不能解释为真空光速的计量不确定度。

## 数据与参考文献

{{data_ref}} R Core Team. [Michelson Speed of Light Data]({{data_link}}). datasets 包，morley，Description 与 Format。本文采用实验编号 {{range}} 的记录，聚合及复算步骤随稿提供。

数据说明还将历史来源指向下列文献的表 {{historical_table}}。书目信息按 DOI 元数据核对，原表尚未逐行复核。本文数值均由数据表复算，文献只用于标识资料来源。

{{bibliography}}
