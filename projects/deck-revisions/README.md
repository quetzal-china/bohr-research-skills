# 演示稿局部修订与逐页复验

[下载交互页后离线打开](examples/inspect.html) · [使用说明](skill/SKILL.md) · [输入与回退](skill/METHOD.md)

**两个 0.70 ppm，哪一个应该带正号？** 在 Mauna Loa 的记录里，1 月日值的标准差为 0.70 ppm。7 月相对 6 月，去季节序列的差恰好也是 0.70 ppm。汇报人希望后者写成 +0.70 ppm，再补讲稿解释它与月均值的差异。全稿替换会碰到第 1 页的标准差，直接重设整段又可能丢掉单位和强调样式。

## 本地试用

Python 3.10+，原生文本编辑和双页演示仅用标准库。测试使用 pytest。无参数示例离线运行，在临时目录核对后退出。需要检查文件时使用新的输出目录。

```sh
python examples/demo.py
python examples/demo.py --out review
python skill/revise.py scan review/input.pptx
python skill/revise.py edit review/input.pptx review/round1.json recheck
python -m pytest -v
python tools/pack_check.py
```

打开 review/input.pptx、review/r1/revision.pptx、review/r2/revision.pptx。两页均为自编原生文本试件，数字、单位、标签分为三个不同的文本片段，演讲者备注位于单独部件。两个页面复用形状编号，文稿顺序与部件文件名顺序相反。清单定位由 presentation.xml 中的页面关系决定。每轮输出旁的 revision.json 可追溯父版本、解释、数据行和需核查的相同读数。

安装了 LibreOffice Impress 的环境可运行 `python skill/preview.py review/r2/revision.pptx pdf-r2` 生成独立 PDF。还可以从同一应用以相同分辨率导出各版本 PNG，交给交互页本地比较。按钮演示与真实文件比较相互独立。没有渲染器时，保留可编辑稿与部分状态，并在有后端的环境完成视觉检查。

## 数字来源与边界

[NOAA Global Monitoring Laboratory, Trends in Atmospheric Carbon Dioxide](https://gml.noaa.gov/ccgg/trends/data.html) · [原始月表](https://gml.noaa.gov/webdata/ccgg/trends/co2/co2_mm_mlo.csv) · [列含义与并行文本表](https://gml.noaa.gov/webdata/ccgg/trends/co2/co2_mm_mlo.txt) · [本例三行快照](examples/measurements.csv)

原月表版本为 2026 年 11 月 19 日。取 2024 年 1、6、7 月三行，使用原列名与小数位。当前在线数据可能修订。范围仅为站点相应月份。

| 口径 | 算式或原值 | 报告值 |
|---|---|---:|
| 1 月日值标准差 | sdev 列 | 0.70 ppm |
| 7 月减 6 月月均值 | 425.55 − 426.91 | −1.36 ppm |
| 7 月减 6 月去季节值 | 425.18 − 424.48 | +0.70 ppm |

### 本例实际结果

同一组文本片段中，字面替换命中两处，按地址只改一处。第一轮仅更改第 2 页的普通文本部件，第二轮仅更改对应备注部件。原始文件仍可回退。每轮另 18 个部件的解压字节均不变。相同读数的其它位置只进入复看清单。

本次用 Artifact Tool 将三版 PPTX 直接导入为 1280 × 720 PNG，比较每一对相邻版本。第一轮第 2 页有 2,603 个像素变化，局限于数值和单位一带，第 1 页变化为零。第二轮两个页面均为零。相同图片另用浏览器逐像素复算，得到同样计数。像素结果依赖字体和渲染器；字面替换对照不代表其它 Agent、Office 产品或编辑人员的实际表现。

此工具不重建图表，也不自动判定语义正确。脚注与图表若受变更牵连，需一并审查并经授权后更新。预览请用副本，敏感文件请仅在获授权的本地环境处理。

