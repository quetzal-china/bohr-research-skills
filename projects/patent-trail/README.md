# 同一支热可擦笔，应该引用哪份公报？

[执行说明](skill/SKILL.md) · [输入字段](skill/METHOD.md) · [逐条来源与查询日期](examples/pens.json)

针对有限且可追溯的书目表分开检索号码、主题和文献关系。示例选择 6 份专利出版记录与 2 条技术论文记录。核心问题是，查到相似的题名以后，能不能把项目组拿到的公开件和授权件对应起来，末页更正又该回到哪一处核对？

## 一分钟复跑

Python 3.10+，标准库即可离线运行。测试另需 pytest。

```sh
python examples/demo.py
python skill/trail.py examples/pens.json audit.json
python tools/pack_check.py
python -m pytest -v
```

原始数据行从 0 起。完整英文短语 thermochromic writing instrument 对 6 条英文题名做大小写无关检索，命中 0、1、4、5。它漏掉了题名使用 implement 的 2、3，同时带入另一个国际申请的 4、5。在同一批记录内查授权号 US 12,275,269 B2，仅直接命中 1。根据原件申请号和国际申请号可再定位 0、2。3 的书目线索有用，但此处只收到了聚合站的记录。另一个分支仍是主题候选。两条论文分别保留。

| 行 | 来源 | 可复核位置与区别 |
|---|---|---|
| 0 | [美国公开件](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/20230150294) | 首页 (21)、(86)，第 23–24 页列到第 11 项 |
| 1 | [美国授权件](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/12275269) | 首页 (65) 指向 0，(86) 为 PCT/JP2021/012246。第 23–24 页列到第 10 项。第 25 页证书于 2025-07-15 签发，更正首页摘要第 13、15 行的比较符号 |
| 2 | [欧洲公开件](https://data.epo.org/publication-server/rest/v1.2/publication-dates/20230208/patents/EP4129710NWA1/document.xml) | B861 记录 JP2021012246，B871 记录 WO2021200474。英文 XML 列 11 项 |
| 3 | [国际公开题录甲](https://patents.google.com/patent/WO2021200474A1/en) | 聚合站 applicationNumber 为 PCT/JP2021/012246 |
| 4 | [另一份美国授权件](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/12179510) | 首页 (86) 为 PCT/JP2022/008753。第 36–37 页第 1 至 7 项。第 38 页证书于 2025-03-04 签发，更正第 1、7 项，引用链还需复看第 2 至 6 项 |
| 5 | [国际公开题录乙](https://patents.google.com/patent/WO2022190974A1/en) | 聚合站 applicationNumber 为 PCT/JP2022/008753 |
| 6–7 | [热力学教学](https://doi.org/10.1021/ed100831p) 与 [笔迹研究](https://doi.org/10.1093/fsr/owae055) | 仅核 Crossref 题名、DOI 和出版信息，未以题名推断全文结果 |

页号为下载的 PDF 物理页。0 和 1 均可回查第 1 项中的金属光泽颜料。0 的第 11 项提到其他颜料选择，1 并没有编号为 11 的项。不能仅根据项数推断其他内容已被删除、保护范围缩小，或从某国公报推断另一地的当前状态。示例没有实时官方登记查询，6 条状态都保留未知。

## 复核源文件

2026 年 12 月 16 日获取 USPTO、EPO、Google Patents 和 Crossref 的公开材料。按原页核对美国公报，按字段解析 XML、网页和书目记录。按每条记录的 url 取得文件，放在同一目录。普通文件按网址最后一段加 .raw 命名，例如 12275269.raw、document.xml.raw、ed100831p.raw。两份 WO 页面使用含种类代码的公开号加 .raw。示例只保留元数据、定位和摘要值，不打包公报、论文或受限库内容。

可选安装 PyMuPDF 2.2，运行 `python examples/demo.py --raw LOCAL_FOLDER`。程序对 3 份美国影像核页数和 11 个已人工检查页面的灰度渲染摘要，对欧洲 XML 核号码、日期、关联键和项数，对两条 WO 核题名栏编号与国际申请号，对论文核题名与 DOI。PDF 生成时间或渲染环境会影响哈希，源文件有更新时先回原件逐页比对。本步骤验证证据是否一致，不执行 OCR 或自动法律解释。

真实样本为定向选取。缺失证书、错挂更正和受限记录等测试是构造的输入控制。没有全库召回率、节省工时或官方分数推断。
