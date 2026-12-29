# 原文里的 4 在哪里？

[下载逐句校对页](examples/proof.html)后直接用浏览器打开。切换 12 种刻意改动，对照同一英文原句、中文译文和译注。最后两处需要人读懂比较对象与概念。网页离线可用，打开原文和许可链接才需联网。

## 先翻译，后核验

科研译稿中的数量级、作者立场和否定范围，都可能在排版提取或润色时改变。按 [Skill](skill/SKILL.md) 先翻译实际指定的全文或段落，带着版本、段句号、原文定位与术语依据逐条交付。[align.py](skill/align.py) 生成双语 HTML、校对队列及可编辑续稿。它检查已给定的英中对照，翻译和语义判断由 Agent 或译者完成。

Python 3.10+，基础功能仅用标准库。测试另需 pytest。运行目录取本项目根目录。

```sh
python examples/demo.py --out trial
python tools/pack_check.py
python -m pytest -v
```

先打开 trial/part/parallel.html 查看 3 处待译，再看 trial/proof/parallel.html 的完整 6 句。任一页均可筛查提示。trial/controls.json 给出 12 个改动的逐项结果。重跑请用新目录。接口与最小样本见 [METHOD.md](skill/METHOD.md)。

## 同一句里的指数和下标

选用 Šubelj 等发表于 PLOS ONE 的计量学论文。抽取 6 处英文短引，覆盖结果、图注、讨论和方法。用 XML 的 sup、sub 与独立物理页上的字体和基线核对。固定样本中，单用 PDF 纯文本逐页唯一定位 4/6 处，加入上下标转写后 6/6 处。两法使用同一页、空白归一规则和句子清单。

| 位置 | 纯文本的读法 | 复核依据 |
|---|---|---|
| 第 3 页，节点数和边数 | 104 | 4 的基线相对 10 上移 4.42 pt，XML 是上标，原值为 10 的四次方。 |
| 第 12 页，有效直径 | δ90 | 两处 90 各下移约 1.64 pt，XML 是下标。 |

同一论文两种表示可以交叉检查排版，不能视为两项独立研究。横排小字号数字也可能是脚注，仍要回看原页。可另从出版社取 [JATS](https://journals.plos.org/plosone/article/file?id=10.1371/journal.pone.0127390&type=manuscript) 和 [PDF](https://journals.plos.org/plosone/article/file?id=10.1371/journal.pone.0127390&type=printable)，分别保存为 article.xml 和 article.pdf。PDF 核对另需 PyMuPDF，实测 2.2。程序仅读取本地路径。

```sh
python examples/prepare.py article.xml
python examples/check_pdf.py article.pdf
```

## 译文改动与误报

[原文与词表](examples/source.json) · [示例译稿](examples/zh.json) · [另一组意译](examples/paraphrases.json) · [对照代码](examples/demo.py)

原译稿 6 句均无自动提示。每次只改一个位置，数字多重集能发现 2/12 处，逐句检查提示 10/12 处。把“真值”改为“样本值”、把数据库之间改成同一库内，两法均漏报。测试作者判断可接受的 6 处意译中，2 处引起提示，包括把“并非都独立”译成“存在依赖关系”和以肯定句改述“并非唯一”。两处均保留译文供复核。这些是开发样本，未测隐藏案例、真实读者偏好或人工节时。命令行之外还可用 examples/view.py 重建校对页。

## 许可与出处

Šubelj L, Bajec M, Mileva Boshkoska B, Kastrin A, Levnajić Z (2015). [Quantifying the Consistency of Scientific Databases](https://doi.org/10.1371/journal.pone.0127390). PLOS ONE 10(5), e0127390. 原文按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 使用。仅节选，格式转写保留上下标，中文翻译、译注与刻意改动由本示例制作，未获原作者审定。
