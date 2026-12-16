# 一个数，两条物理断言

[下载后离线打开交互页](examples/inspect.html) · [Agent 工作方法](skill/SKILL.md) · [数据格式与最小复跑](skill/METHOD.md)

**行星 TRAPPIST-1 g 的 1.148 指什么？** Grimm 等人论文第 6 页的表 2 给出两个答案。

| 测量项 | 表中读数 | 剩余证据 |
|---|---|---|
| 质量 | 1.148 个地球质量 | 负向 0.095，正向 0.098，表头 m [M⊕] |
| 半径 | 1.148 个地球半径 | 负向 0.033，正向 0.032，表头 R [R⊕]，表注援引 Delrez 等人 |

两个读数都属于 g 行。仅用论文、行星和中心值定位会把它们合成一条。切换到 Agol 等人的表 6，天体排在列上，半径在质量上方，列中还有以另一种单位表示的同一物理量。依赖上一张表的列顺序也会出错。

## 运行

Python 3.10+。离线示例和导出器只用标准库。运行后打开 run/index.json，按文件名查看每个单元对应的独立 N-Quads 数据集。run 需要是新目录。

```sh
python examples/demo.py
python examples/demo.py --out run
python tools/pack_check.py
python -m pytest -v
```

测试另需 pytest。若已安装 RDFLib（实测 7.6.0），可运行 `python examples/check_rdf.py run` 独立解析导出文件。它逐个核对头图、断言、溯源和发布信息之间的关系，核查测量、单位、误差、原作者顺序、来源标识和文件哈希。四图分离使一条记录可以独立导出。按 [Nanopublication 工作草案](https://nanopub.net/guidelines/working_draft/)实现局部结构检查，未申请签名、注册、认证或公开出版。

## 实际检查了什么

两张表对应七颗行星，每颗各取地球单位的质量与半径，共 28 项。未将不同论文里的估计合成一个真值。

| 同一批输入上的比较 | 实测 |
|---|---|
| 按论文、行星、中心值分组 | 27 个键，g 的两个量误并 |
| 按论文、行星、物理量分组 | 28 个键，具有物理量的普通表键已能区分 |
| 逐单元导出 | 28 个独立数据集，保留物理量、误差方向、来源版本、坐标和作者链 |
| 原文与 NASA 目录对照 | 28 个中心值及 56 个误差幅度一致 |
| 给定已核台账后的受控错误 | 换误差、换坐标、换量名和单位、用目录哈希覆盖论文哈希，四组共八条均转待核 |

这些受控错误用于测试校验范围。若没有参考台账，单个内部自洽的错误量名或坐标仍可通过序列化。目录引用原论文，不能据此声称八十四项独立科学复现。示例没有测量人工节时。原文拆分和语义判断仍需要阅读材料。

## 从原文独立回查

[提取记录](examples/tables.json)包含来源和物理页码。[目录对照](examples/archive-check.json)含完整检索网址、目录快照哈希和行索引。作者列表取各版 arXiv 著录信息，年份取对应版本。用下表的文件名保存公开文件到独立目录 originals/，原始论文不随项目分发。

| 原件 | 保存名称 |
|---|---|
| [Grimm 等人 v1，第 6 页表 2](https://arxiv.org/pdf/1802.01377v1#page=6) · [著录](https://arxiv.org/abs/1802.01377v1) | grimm.pdf 与 1802.01377v1.html |
| [Agol 等人 v2，第 21 页表 6](https://arxiv.org/pdf/2010.01074v2#page=21) · [著录](https://arxiv.org/abs/2010.01074v2) | agol.pdf 与 2010.01074v2.html |
| [NASA Exoplanet Archive TAP 查询](https://exoplanetarchive.ipac.caltech.edu/TAP/sync?query=select+pl_name%2Cpl_rade%2Cpl_radeerr1%2Cpl_radeerr2%2Cpl_masse%2Cpl_masseerr1%2Cpl_masseerr2%2Cpl_refname+from+ps+where+hostname%3D%27TRAPPIST-1%27+order+by+pl_name%2Cpl_refname&format=json) | archive.json |

另装 PyMuPDF（本次环境 2.2）后运行 `python examples/source_check.py originals`。此入口只适配两张已知布局的表格。它从原表逐项复读，与目录中对应参考文献的 pl_masse 和 pl_rade、err1 和带负号的 err2 对照。台账已固定输入 PDF 的字节哈希。原件重排、解析器变化或目录修订时需先人工确认版本和差别，不能覆盖旧台账。复建离线页面可运行 `python examples/render.py`，页面仅在点击原始论文链接时需联网。

## 换一组材料

按 [输入说明](skill/METHOD.md) 准备每项测量的原片段和行列标题，保留资料权限。新台账运行 `python skill/emit.py packet.json new-output`。同一资料已有独立审核记录时，可另加 `--reference reviewed.json`，输出会列出坐标、版本或完整单元与参考不一致的位置。仅比较提交的单元，遗漏需要独立覆盖清单。
