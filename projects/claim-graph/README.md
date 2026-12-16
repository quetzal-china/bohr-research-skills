# 两篇论文使用同一个产品，结果可以相互引用吗？

从两个开放获取的计量学研究构造一张有来源的知识图谱。保留论文自己的研究样本和结论，用明确的双边依据对齐共享概念。可复现实验聚焦一个具体错误：若沿产品名把样本和结果连接，会把 **43.4%** 误挂到另一项研究上。

[离线查询页面](examples/inspect.html)可下载后用浏览器打开。六个问题均可回查关系和节点的短引、定义以及来自其他段落的样本限制。回到出版社时才需要网络。

## 从原文到两跳查询

| 来源 | 研究范围 | 可回查的材料 |
|---|---|---|
| [Šubelj 等，2015](https://doi.org/10.1371/journal.pone.0127390) | WoS 计算机科学类别，至 2014 年末 | [样本描述](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0127390#article1.body1.sec4.p3)列出 978,821 篇论文。另见[明确未包含 Scopus 的说明](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0127390#article1.body1.sec3.p1)。 |
| [Basson 等，2022](https://doi.org/10.1371/journal.pone.0265545) | 2015–2019 年期刊出版物，要求第一作者有国家或地区归属数据 | [方法中的限定](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0265545#article1.body1.sec2.p1)和[结果中的比例](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0265545#article1.body1.sec3.p1)分别给出范围和读数。WoS 为 43.4%，Dimensions 为 46.6%。 |

两个来源都明示 Web of Science 与 WoS 的对应关系。查询从数据库倒查各自的样本，再从本地样本前往比例，只有来源内的路径可走。只用产品标签作为连接键，在相同标注上得到三对样本与比例。改用样本 ID 后保留两对。去掉的一对将 2022 年研究的 WoS 比例挂到 2015 年样本，在这里给出的原文中找不到支持。

另一个例子是 Scopus。两篇节选都有提及，一处明示缺失，另一处转述前人比较。读者标注的十个来源内数据库节点中有八个是当篇研究用于构造样本的直接来源。仅靠出现次数不能判定是否实际使用。

## 离线运行

Python 3.10+ 标准库，测试另需 pytest。从项目目录运行。若保留文件，请换用尚不存在的目录。

```sh
python examples/demo.py
python examples/demo.py --out run
python skill/graph.py examples/excerpts.json run/plan.json checked.json
python tools/pack_check.py
python -m pytest -v
```

示例输出 22 个来源内节点、19 条局部关系、3 条跨篇判断和 6 条查询。run/result.json 与 checked.json 记录同一图谱。示例中的 annotate 函数保存阅读标注，查询代码从这些标注计算结果。读入其他问题时由研究者或 Agent 依据原文抽取，不按示例预置实体和答案。参见 [Skill](skill/SKILL.md) 与 [字段及最小示例](skill/METHOD.md)。

| 查询 ID | 复核问题 | 预期 |
|---|---|---|
| inputs | 哪些研究使用过同一产品？ | 两条来源内的直接记录 |
| shares | 哪项研究的 WoS 样本有开放获取率？ | 两条首跳，一条完整路径 |
| leak | 限定到早期论文后，同一数值还有依据吗？ | 一条首跳，没有完整路径 |
| without | Scopus 是否在早期研究内？ | 有明确排除依据 |
| cited | 后一篇的 Scopus 比较来自谁？ | 转述 Mongeon 与 Paul-Hus |
| limits | 样本差异是否证明文献类型导致比例差异？ | 一项推测、一项无法确定 |

## 核对来源

```sh
python examples/demo.py --live
python examples/publisher_check.py
python examples/view.py
```

前两项分别从 PLOS 下载 JATS 和公开 HTML，逐项重取 11 个节选。也能用 --raw DIR 指向两个相应文件，分别命名为 0127390.xml 和 0265545.xml，或改用 .html 后缀。第三项只在本地重新生成 examples/inspect.html 页面。若原始文档更新，先检查文本变更和定位，再重新标注。两种格式来自相同论文，不能当成独立研究。

原始 XML 的段落没有单独 id。示例中的 sec004/p[3]@302 表示 XML 章节 sec004 下第三个直属段落，折叠空白后从第 302 个零基 Unicode 码位开始截取。它属于此示例的定位约定。其他材料已有段落 ID 时保留原 ID。起点摘要写为 abstract。发布的 [excerpts.json](examples/excerpts.json) 保存来源、原段哈希和截取区间，HTML 路径另有独立映射。

## 适用边界和署名

适合在已获授权的材料上做有条件的来源回查。脚本核对精确引文、关系端点和来源边界。研究问题、实体类型、极性、样本口径、定义与引用层级要由阅读者判断。对照仅测这一组局部连接错误，不能外推模型抽取准确率。转述不算独立复验，未确认也不表示结论为假。

示例摘录来自两篇 PLOS ONE 论文，原文采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)，节选经 XML 展平与空白整理，角色标注、图谱和中文说明为本项目所加。

- Lovro Šubelj、Marko Bajec、Biljana Mileva Boshkoska、Andrej Kastrin、Zoran Levnajić. [Quantifying the Consistency of Scientific Databases](https://doi.org/10.1371/journal.pone.0127390). 2015.
- Isabel Basson、Marc-André Simard、Zoé Aubierge Ouangré、Cassidy R. Sugimoto、Vincent Larivière. [The effect of data sources on the measurement of open access: A comparison of Dimensions and the Web of Science](https://doi.org/10.1371/journal.pone.0265545). 2022.

