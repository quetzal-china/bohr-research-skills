# 1973 年 5 月至 9 月纽约罗斯福岛午后臭氧读数

## 方法

分析 R 数据集 airquality 中 1973 年 5 月至 9 月的记录。Ozone 为当地 13 时至 15 时的平均浓度，单位为 ppb。共登记 153 个日期，纳入臭氧有记录的日期，不插补缺失值。

## 结果

臭氧有记录的 116 天中，午后臭氧读数的算术均值为 42.1 ppb。其中六月仅有 9 个观测日进入统计。跨月汇总按观测日等权，缺测较多的月份对总体结果贡献较小。

**表 1　不同日期的可用性与观测均值**

| 日期总数 | 计入天数 | 排除天数 | 午后读数的均值 |
|---:|---:|---:|---:|
| 153 | 116 | 37 | 42.1 ppb |

表注　分母为臭氧有记录的日期数，缺失日期没有按零浓度处理。

## 解释范围

这一描述只涉及所选日期及测点，不能推断缺测日的浓度，也无法代表纽约全市全天的水平。

## 数据来源

R Core Team. [New York Air Quality Measurements](https://stat.ethz.ch/R-manual/R-devel/library/datasets/html/airquality.html). datasets 包，airquality，Format 与 Details。
