# {{window}}纽约罗斯福岛午后臭氧读数

## 方法

分析 R 数据集 airquality 中 {{window}}的记录。Ozone 为当地 {{hours}}的平均浓度，单位为 {{units}}。共登记 {{days}} 个日期，纳入{{population}}的日期，不插补缺失值。{{@reference}}

## 结果

{{population}}的 {{n}} 天中，午后臭氧读数的算术均值为 {{mean}}。其中六月仅有 {{june}} 个观测日进入统计。跨月汇总按观测日等权，缺测较多的月份对总体结果贡献较小。

**表 {{tab}}　不同日期的可用性与观测均值**

| 日期总数 | 计入天数 | 排除天数 | 午后读数的均值 |
|---:|---:|---:|---:|
| {{days}} | {{n}} | {{missing}} | {{mean}} |

表注　分母为{{population}}的日期数，缺失日期没有按零浓度处理。{{@reference}}

## 解释范围

这一描述只涉及所选日期及测点，不能推断缺测日的浓度，也无法代表纽约全市全天的水平。

## 数据来源

R Core Team. [New York Air Quality Measurements]({{reference}}). datasets 包，airquality，Format 与 Details。
