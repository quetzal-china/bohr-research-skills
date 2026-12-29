# 科研图表读数与原表核验

[下载离线读图页](examples/explore.html)并用浏览器打开。选取月份和系列可查点中心、估读范围、表号行号和表内不确定性。切换到 CH₄、N₂O 可以逐一检查缺口。页面保留提取后的点，可选取本地原 PNG 校验版本并叠加。页面不自动请求网络。

**用图像可以读到多少位？** 以 NOAA GML 在 2026 年 11 月 19 日发布的近期 CO₂ 图为例。2026 年 5 月红点的中心位于原图 (687, 93)，从像素估读为约 432.3 ppm，本次定位扰动下为 432.1–432.5 ppm。对应 [CSV](https://gml.noaa.gov/webdata/ccgg/trends/co2/co2_mm_mlo.csv) 快照第 860 行的 average 为 432.34 ppm，unc 为 0.28 ppm。后两项来自原表。

[图注](https://gml.noaa.gov/ccgg/trends/)说明，红色代表月均值，黑色为季节校正值，黑线上竖线表示月均值的不确定性。标记遮挡端点时没有足够证据反算其统计定义。原表另有 sdev，二者分别保留原含义。2022 年 12 月至 2023 年 7 月初部分观测改在 Maunakea 进行。最近一年数值可能修订。

## 离线复算

Python 3.10+。重放已保存的中心只用标准库。从原 PNG 提取另需 Pillow 9.2+。测试需 pytest。按[接口与最小样例](skill/METHOD.md)处理自己的图片和表格，Agent 使用[读图说明](skill/SKILL.md)。

```sh
python examples/demo.py --out reports
python -m pytest -v
python tools/pack_check.py
python skill/read_plot.py skill/sample.json check.json --table skill/table.csv
```

[centres.json](examples/centres.json) 保存坐标、核心框、比较方法的像素位置和未通过的候选。[reference.json](examples/reference.json) 单独保存同时间范围的原表字段、原始行号、系列和文件哈希。两份材料各自含原来源的 SHA-256。程序先从每张图的颜色掩码检测实心标记，再按单位、系列和横轴与每条表值核对。纵轴表值未参与配对或补点。输出目录须为新路径。

## 三张图上的结果

主图指定两种颜色范围和 3×3 像素足迹。另两图固定同一颜色、核心面积、形态和读点容差，仅根据各图轴标重设刻度、单位、名称。末端无标号的小刻度按相邻大刻度的等分位置赋值，详见 [CO₂](examples/noaa.json)、[CH₄](examples/ch4.json) 和 [N₂O](examples/n2o.json)。两个留出图来自同一网站的相近绘图模板。

| 图和系列 | 单位 | 唯一匹配 / 原表 | 核心 MAE | 同列均值 MAE | 未腐蚀局部 MAE | 去细竖线 MAE | 估读范围全宽 |
|---|---|---:|---:|---:|---:|---:|---:|
| CO₂ 月均值 | ppm | 70/70 | 0.01357 | 0.03631 | 0.01351 | 0.01499 | 0.3–0.4 |
| CO₂ 季节校正 | ppm | 70/70 | 0.01303 | 0.00881 | 0.01361 | 0.01431 | 0.3–0.4 |
| CH₄ 月均值 | ppb | 50/56 | 0.04288 | 0.09009 | 0.04377 | 0.04381 | 0.7–0.8 |
| CH₄ 趋势 | ppb | 56/56 | 0.04014 | 0.04032 | 0.04819 | 0.04032 | 0.7–0.8 |
| N₂O 月均值 | ppb | 50/56 | 0.00594 | 0.00630 | 0.00584 | 0.00630 | 0.08–0.09 |
| N₂O 趋势 | ppb | 56/56 | 0.00518 | 0.00516 | 0.00415 | 0.00516 | 0.08–0.09 |

- 三图共 364 个原表位置，352 个同系列横轴唯一对应。352 个纵轴参照值均在估读敏感范围内。其余 12 个红点未可靠定位，原表值仍在，图像值留空。两张留出图为 partial。
- MAE 是每组匹配成功后，纵向定位中心换算值与原表值之差的绝对值均值。误差诊断使用舍入前的中心，保留多位方便复算。最终显示值按读点容差舍入，报告里的 displayed 另计这一误差。主图红点显示值 MAE 为 0.02629 ppm。
- 对照共用掩码与已定位的横坐标。同列均值和中位数使用该列全部同色像素。本次二者 MAE 相同。未腐蚀局部方法额外使用已找到的中心，在其 7×7 邻域取同色质心。去细竖线要求中心列两侧也有同色像素。各方法只比较纵向定位，不能据此推算端到端召回率。reports 下的 metrics 同时给出 RMSE、最大绝对误差、偏差和配对优劣数。
- CO₂ 红点与同列均值相比，39 个误差变小、25 个持平、6 个增大。黑点仅 11 个变小、30 个持平、29 个增大。主图黑点退步，细竖线过滤也未改善。需要高精度值直接查表。不同模板、低分辨率和同色重叠仍需复查。

## 从原始附件重新读图

按下表下载至 originals 目录并命名。原图 800×600。CO₂ 范围为 2021 年 1 月至 2026 年 10 月，其他两图为 2022 年 1 月至 2026 年 8 月。主图使用 decimal date、average、deseasonalized、unc。全球图使用 decimal、average、trend 和相应的 uncertainty 字段，负哨兵值保留为空。全球图黑方为去季节周期后的长期趋势。全部数据和图注来源为 NOAA Global Monitoring Laboratory，感谢数据提供者。

| 说明 | 原图 | 原表 |
|---|---|---|
| [CO₂](https://gml.noaa.gov/ccgg/trends/) | [mlo.png](https://gml.noaa.gov/webdata/ccgg/trends/co2_trend_mlo.png) | [mlo.csv](https://gml.noaa.gov/webdata/ccgg/trends/co2/co2_mm_mlo.csv) |
| [CH₄](https://gml.noaa.gov/ccgg/trends_ch4/) | [ch4_trend_gl.png](https://gml.noaa.gov/webdata/ccgg/trends/ch4_trend_gl.png) | [ch4_mm_gl.csv](https://gml.noaa.gov/webdata/ccgg/trends/ch4/ch4_mm_gl.csv) |
| [N₂O](https://gml.noaa.gov/ccgg/trends_n2o/) | [n2o_trend_gl.png](https://gml.noaa.gov/webdata/ccgg/trends/n2o_trend_gl.png) | [n2o_mm_gl.csv](https://gml.noaa.gov/webdata/ccgg/trends/n2o/n2o_mm_gl.csv) |

```sh
python examples/demo.py --raw originals --out fresh-check
python skill/read_plot.py examples/noaa.json readings.json --image originals/mlo.png
```

官网链接会更新。复验命令核对六个文件的哈希和重新提取结果。版本变化时使用新配置单独测量，切勿套用旧轴标。只有保存的像素和表格快照可在没有原始附件时重放。

