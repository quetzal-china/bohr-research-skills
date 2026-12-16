# 一份数据，两种区间

**看 54 台织机中相同的 9 个差值，5 个点态区间不含零，调整到同时区间后一个也没有。** [下载区间图](examples/intervals.html)后用浏览器打开。切换口径，点击任意对比即可逐条回查读数。离线页只展示固定示例，新的数据可用 [分析 Skill](skill/SKILL.md) 复算。

## 从 R 源数据到可核验结果

[R 数据字典](https://github.com/wch/r-source/blob/trunk/src/library/datasets/man/warpbreaks.Rd)把观测定义为相同纱线长度下的一台织机，源自 Tippett（1950，第 106 页）。[R 源记录](https://github.com/wch/r-source/blob/trunk/src/library/datasets/data/warpbreaks.R)与 [Rdatasets CSV](https://vincentarelbundock.github.io/Rdatasets/csv/datasets/warpbreaks.csv) 的 54 组数值与因子已逐项核对。示例保留公开读数及其行序，未复制 R 程序。数据来源与原版信息见 [R datasets](https://stat.ethz.ch/R-manual/R-devel/library/datasets/html/warpbreaks.html)。

| 字段 | 含义 | 处理口径 |
|---|---|---|
| rownames | 源记录序号 | 用于回查，无法凭此验证随机化或独立性 |
| breaks | 每台织机断纱次数 | 离散计数，保留相同读数 |
| wool | 羊毛种类 | 按 A、B 分层 |
| tension | 张力档位 | L、M、H，按后者减前者报告 |

此数据未见缺失，每格 9 条。将织机作为独立单位，分层做 6 项张力均值差及 3 项两层之间的差中差。采用 Welch–Satterthwaite 近似；[分析计划](examples/plan.json)定义九项双侧比较，校正采用 Bonferroni。在相同观测、效应、自由度、双侧检验下切换单项和同时口径，点估计不变。

| 对比 | 点估计（次/台） | 单项 95% 区间 | 同时 95% 区间 | 原始 p | 校正 p |
|---|---:|---:|---:|---:|---:|
| A，M−L | −20.556 | [−35.200, −5.911] | [−43.318, 2.207] | 0.01011 | 0.09102 |
| B，M−L | 0.556 | [−9.087, 10.198] | [−14.010, 15.121] | 0.90430 | 1.00000 |
| (B，M−L) − (A，M−L) | 21.111 | [4.306, 37.916] | [−3.838, 46.060] | 0.01623 | 0.14611 |

**如何解读**　A 组的 M 档平均比 L 档少约 20.6 次。B 与 A 的对应差中差约为 +21.1 次。若同时关注全套比较，九个区间均包含零，无法据此断言存在交互，也无法证明相等。数据字典未给生产意义阈值、随机分配细节或完整采样方案，结论不推到其他工厂。

**哪些条件值得怀疑**　六格均为小样本计数，样本 SD 不同。中位数 Levene p≈0.0232。各格 Shapiro 未拒绝，不能确认正态。单项 A 的 M−L 在附加可交换假设下，48,620 种标签分配中有 430 种绝对差至少这么大。异方差使可交换性存疑，这个未校正比例只用于敏感性检查。若有批次依赖、变动的织造长度或明确计数机制，应先改用对应的模型。

## 运行与验证

Python 3.10+，NumPy 1.22+，SciPy 1.10+，测试另用 pytest。以下命令在项目目录执行。默认演示离线运行并在临时目录建一个数据库副本，核对只读 SQL 和 CSV 两条路径。保留结果可用第二条命令，目标目录须为新目录。

```sh
python examples/demo.py
python examples/demo.py --out runs/weaving
python -m pytest -v
python tools/pack_check.py
```

输出 measurements.json 和 database.json 各含逐行决策、统计摘要、诊断、对比系数、自由度、区间、概率和运行环境。测试用有理数重新构造样本矩，再独立积分 t 密度并求根复核九项区间，另以 SciPy 标准双样本接口复算六项层内对比。还覆盖构造的异常值、重复、单位冲突、缺列、未观察组、零方差和只读失败路径。示例只验证这一分析任务，没有推断正式评测表现。

[自己的 CSV 与 SQLite 数据](skill/METHOD.md) · [最小输入](skill/example.csv) · [最小配置](skill/plan.json)

