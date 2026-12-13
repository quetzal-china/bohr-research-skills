# 科研图表与数据证据

在浏览器中对照[正常的日序列图](https://quetzal-china.github.io/bohr-research-skills/projects/evidence-plots/examples/daily.svg)和[跨越缺测日期的反例](https://quetzal-china.github.io/bohr-research-skills/projects/evidence-plots/examples/misleading.svg)。两张图来自同一张观测表。

把实际数据画成可编辑 SVG，并把每个点、连线或误差标记连接到原始记录。示例取自 1973 年 5–9 月纽约罗斯福岛日臭氧观测。

## 一分钟验图

![纽约罗斯福岛日臭氧观测，缺测处断线](examples/daily.svg)

1. 打开[可编辑日序列图](examples/daily.svg)和[跨缺测反例](examples/misleading.svg)。反例用虚线找出 17 条跨缺测连线，其中最长一条从 6 月 20 日连到 7 月 1 日，中间有 10 天无臭氧值。正常图将缺测定位到独立标记轨道。
2. 打开[月度均值和样本 SD 图](examples/monthly.svg)及[月度标记证据](examples/monthly-evidence.json)，搜索 `"x": "Jun"`。6 月有 9/30 条有效日记录。按其 `keys` 查回 [原始 CSV](examples/airquality.csv) 的 `rownames` 并重算，均值为 29.444 ppb，样本标准差为 18.208 ppb。误差线表达日测值离散度。
3. 运行 `python -B examples/demo.py --out demo-output` 复画三张图。脚本独立统计 116 个实测、37 个缺测和 17 条反例的跨越连线，并读取最终 SVG 坐标逆算 6 月均值。SVG 可用浏览器直接打开，也可在矢量编辑器中编辑。

## 相邻刻度能读出不同的数吗？

[Mauna Loa 的 2024 年月均 CO₂ 观测](examples/mauna-loa-2024.csv)使用小数年份。第二季度三个观测分别为 426.51、426.90、426.91 ppm。把坐标统一舍入到三位有效数字，横轴六个读数都会变成同一个值，纵轴也会出现重复。程序按相邻刻度的间距选择显示精度。对于较大基数上的微小变化，若轴上另列了偏移量，须按轴上公式加回该数。

```sh
python -B skill/plot.py examples/mauna-loa-2024.csv co2-figure --mode time --time-type numeric --x 'decimal date' --y average --key month --max-gap 0.09 --xlabel 'Decimal year' --ylabel 'CO2 (ppm)' --title 'Mauna Loa monthly CO2'
```

回归测试分别绘制全年和第二季度，从最终 SVG 的可见刻度和圆点位置逆算时间及浓度。示例保留 NOAA Global Monitoring Laboratory [Mauna Loa 月均数据](https://gml.noaa.gov/webdata/ccgg/trends/co2/co2_mm_mlo.csv)原表表头及 2024 年 12 行，使用 `average` 列。数据提供方为 NOAA GML（Xin Lan 等），[观测与处理说明](https://gml.noaa.gov/ccgg/trends/)。源文件会修订，所用整表 SHA-256 为 `163cadae3baa6dec7d3ae066108b50d1018a78447b1b6fc2b6e3936465549d16`。

## 自己的数据

```sh
python -B skill/plot.py my-table.csv my-figure --mode group --x condition --y response --key observation_id --xlabel Condition --ylabel 'Response (mV)' --title 'Observed response by condition'
python -B -m pytest -q -p no:cacheprovider
python -B tools/pack_check.py
```

运行需要 Python 3.9+ 标准库，测试另外需要 pytest。时间、散点与分组模式的约束见 [SKILL.md](skill/SKILL.md)。`evidence.json` 保存输入哈希、被排除的行、轴尺度，以及从每个 SVG ID 到作图 CSV 行和源观测键的映射。时间模式连接相邻有效观测时，须满足 `--max-gap` 指定的间隔。分组样本不足时在图上交代覆盖率。编辑 SVG 后需要重新核对几何。

若时间是累计分钟，使用 `--mode time --time-type numeric --series instrument --x minute --xlabel 'Elapsed time (min)' --max-gap 5`。各仪器独立按时间排序，显式缺测和超过 5 分钟的间隔断线；相同时间可同时出现在不同仪器。分组模式的区间为样本 SD，至少需要两个有效观测。

若同仪器同一时点的多次原始测量确实可比，使用 `--aggregate mean`。它计算有效值算术均值，并保留全部来源键、有效与缺测计数及对应行号。全缺时点仍断线。此模式不计算置信区间。保留默认参数时，同系列、同一时点多行会报错。

公开示例 CSV 是 R datasets 中的原始数值表，由 Rdatasets 提供纯文本副本。数据来源为纽约州环境部门与美国国家气象局，臭氧变量是每日 13:00–15:00 平均浓度（ppb）。示例以原表行号作为来源键。CSV SHA-256 为 `65d2c4afd976c169af9bb0bd97e9e78e1e8a185f1b52e2e3153e30f90c7fb5f8`。[R 原始说明](https://stat.ethz.ch/R-manual/R-devel/library/datasets/html/airquality.html)，[Rdatasets 原表](https://raw.githubusercontent.com/vincentarelbundock/Rdatasets/master/csv/datasets/airquality.csv)
