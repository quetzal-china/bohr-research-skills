# 同一事件的两个估计，该不该合并？

[下载后离线打开交互演示](examples/inspect.html) · [清洗入口](skill/SKILL.md) · [配置与字段](skill/METHOD.md)

[GW170817 发现论文的首版摘要](https://arxiv.org/abs/1710.05832v1)给出 40 Mpc，偏差 −14、+8。[GWTC-1 目录](https://gwosc.org/eventapi/json/GWTC-1-confident/)中同一事件的 v3 记录也给出 40 Mpc，偏差却为 −15、+7。切换为 Gpc 后两处中心都为 0.040，第一组端点是 [0.026, 0.048]，第二组为 [0.025, 0.047]。仅按事件与中心值去重会丢失一组结果。

## 固定同一批输入，改变去重键

使用六篇发现论文的 arXiv v1 摘要和同一 GWTC-1 目录的两种导出，合计 28 行。参照关系取自数据产品的发布身份。在 [CSV](https://gwosc.org/eventapi/csv/GWTC-1-confident/) 和 [JSON](https://gwosc.org/eventapi/json/GWTC-1-confident/) 中同一目录、同一事件、同一版本的 11 对是重复导出。六篇论文的估计分别保留。比较对象是抽取记录，不能据此推断统计独立性或裁决哪个估计更准确。

| 去重口径 | 保留的代表行 | 找回重复对 | 误连对 |
|---|---:|---:|---:|
| 事件 | 11 | 11/11 | 12 |
| 事件与中心值 | 16 | 11/11 | 2 |
| 事件、中心值与完整偏差 | 17 | 11/11 | 0 |
| 来源、版本、上下文、指标及完整数值 | 17 | 11/11 | 0 |

每个组按所有不重复的行对计数。一个三行组内有三对，论文与两种目录格式误连会产生两对错误。第三种方法在这批数据上同样可行。自编速度示例另行检验相同数值、不同条件时的区别，不把它算入上表。

## 复跑与溯源

Python 3.10+ 标准库。测试另需 pytest。以下第一条命令完全离线运行，若要保留导出可加 `--out runs/one` 并确保输出目录尚不存在。

```sh
python examples/demo.py
python tools/pack_check.py
python -m pytest -q
```

可选联网复核会取六篇摘要和两种目录格式。CSV 的单位由同版本 JSON 的对应字段提供。脚本检查目录键、GPS 和来源，再按原文给出的有符号偏差计算两端，不推定区间置信水平。网页或元数据更新时会报告字节差异，字段变化需人工复核。若已有本地副本，用 `--directory` 指向目录，文件名为 arXiv 编号含版本并加 .html，CSV 和 JSON 分别命名为 gwcsv 和 gwosc。

```sh
python examples/extract.py
```

- 原始目录 [GWTC-1 数据产品](https://doi.org/10.7935/82H3-HH23)。[原始抓取哈希](examples/hashes.json)与[抽取记录](examples/rows.json)分开保留。输入中未分发完整论文。
- 六篇发现论文 [GW150914](https://arxiv.org/abs/1602.03837v1)、[GW151226](https://arxiv.org/abs/1606.04855v1)、[GW170104](https://arxiv.org/abs/1706.01812v1)、[GW170608](https://arxiv.org/abs/1711.05578v1)、[GW170814](https://arxiv.org/abs/1709.09660v1)、[GW170817](https://arxiv.org/abs/1710.05832v1)。第一篇按发现日期和时刻定位，其余按标题事件名定位。摘要提取规则专门针对这六个固定版本，通用清洗脚本从长表开始。
- 该小样评估归并和换算，不验证所有学科、工具和论文的提取质量。原始估计由 LIGO Scientific Collaboration 和 Virgo Collaboration 等论文作者及 GWOSC 发布。此项目保留来源上下文，不拟合波形，不给出联合估计。

## 用自己的论文表

先按 [规则说明](skill/METHOD.md) 写明列别名、指标、区域数字格式和单位变换，保留文献标识、条件和版本。缺失键与冲突留在复核文件中。只在明确同一测量、同一统计含义且精确数值一致时折叠。导出包括可读的 data.csv、原行到规则的 ledger.json、待确认的 review.json、跨情境估计组 sets.json、规则和计数摘要。

```sh
python skill/reconcile.py skill/sample.csv skill/rules.json runs/example
```

