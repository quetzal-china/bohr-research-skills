# 负载传感器的最大读数和最大分歧在哪里？

两条曲线几乎重合时，按相同输入比较，比盯着最高峰更容易定位需要回查的原始记录。这个项目提供可离线复算的对照表和面向实验结果解释的 [Skill](skill/SKILL.md)。

## 运行

Python 3.10+ 标准库。测试另需 pytest。进入此目录后运行以下命令，输出请用新目录。

~~~sh
python -B examples/demo.py --out runs/first
python -B tools/pack_check.py
python -B -m pytest -v
~~~

打开 runs/first/audit.json，在 groups[0].pairs 中能逐对查到原始值、位置、差值和阈值判断。也可以把自己的成对数据按[字段定义](skill/METHOD.md)整理，再运行以下命令。

~~~sh
python -B skill/scripts/contrast.py paired.csv report.json
~~~

## 复算 NIST Pontius 负载传感器校准读数

[数据说明](https://www.itl.nist.gov/div898/strd/lls/data/Pontius.shtml) · [原始数据](https://www.itl.nist.gov/div898/strd/lls/data/LINKS/DATA/Pontius.dat) · [附原始行号的 CSV](examples/pontius.csv)

从原文件第 61–80、81–100 行提取两段相同 x 序列，依次记为 reference 和 comparison。按第 2 列 x 对齐，第 1 列 y 计算后段减前段。两段只是文件排列，无法据此断言谁是标准仪器或哪次更早。[NIST 附页](https://www.itl.nist.gov/div898/strd/lls/data/LINKS/i-Pontius.shtml)说明 x 为载荷，y 为挠度。原表未列物理单位。保存原始字节后可额外核对 SHA-256 和全部 40 行。

~~~sh
python -B examples/demo.py --original Pontius.dat
~~~

| 问题 | 结果 | 原文件定位 |
|---|---|---|
| 走势 | 两段各 19 步全部递增，首尾变化分别为 +2.05825、+2.05777 | 61–80、81–100 |
| 最高响应 | x = 3000000，2.16844 与 2.16829，后段低 0.00015 | 80、100 |
| 最大绝对差 | x = 300000，0.21956 与 0.22018，后段高 0.00062 | 62、82 |
| 一致性 | 13 个正差、7 个负差，中位差 0.000085，MAD 0.000215 | 20 对 |

**异常判断。** 最大差位置的修正 Z 约为 1.68，20 对都未触发 [NIST 手册](https://www.itl.nist.gov/div898/handbook/eda/section3/eda35h.htm)介绍的 3.5 探索阈值。校准点的离散程度可能随 x 改变；每个 x 只有两条读数。未提供工程容差，无法判断是否超差。全程保留全部 40 条读数。

**原因与反证。** 首先核查错配。原表两段输入逐项一致，程序按 x 对齐与按原始序号逐对相减得到相同的 20 个差值，降低了本次整理错配的可能。差值正负并存，单一固定偏移无法独自解释所有差异。读数波动与条件漂移都可能存在，缺少时间和校准日志，无法区分。

**复核与下一步。** 打开原表第 62、82 行，核对第二列均为 300000，逐位相减得到 0.00062。若重算不符先核查版本与列顺序。若一致，先索取重复性限值、实际采集顺序和零点日志。经设备负责人确认量程、工时和安全条件后，建议在同等条件下复测该位置及相邻两点，交错采集并保留独立重复。若偏差随时间共同移动，优先查漂移；若集中在同一输入位置，再查局部响应。重复数和停止判据需依据允许误差与历史重复性确定。

本例演示来源完整性和两种查询的区别。NIST 认证的回归模型有独立用途，此处没有把任何点标作已知故障，也不据此推算竞赛评分。
