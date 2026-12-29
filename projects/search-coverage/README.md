# 检索补充后，哪篇论文真的找回来了？

<p align="left">
  <img src="https://img.shields.io/badge/Python-3.10%2B%20Stdlib-55524C?style=flat-square&labelColor=141413" alt="Python 3.10+ Stdlib">
  <img src="https://img.shields.io/badge/Offline%20Tests-34%20passed-2B5E4E?style=flat-square&labelColor=141413" alt="34 passed">
  <img src="https://img.shields.io/badge/Pack%20Check-PASS%20(10%20files)-2B5E4E?style=flat-square&labelColor=141413" alt="Pack Check PASS">
  <img src="https://img.shields.io/badge/Audit-Warn--First%20Identity-9B6A26?style=flat-square&labelColor=141413" alt="Warn-First Identity">
</p>

> [!TIP]
> **核心亮点（Highlights）**
> - **独立参考集对照**：用冻结的已知文献清单逐轮核对补检增益，记录检索条件过滤掉的记录，拒绝凭印象估计召回率。
> - **不猜身份冲突**：当首作者或同一 DOI 的题名出现分歧（含 PRL 整期 MathML 与纯文本差异）时，单列 `pending_references` 交由人工回查原文裁决。
> - **三重真实书目快照**：覆盖 PLOS 合作网络漏检复盘、同 DOI 多源别名合并（顺序无关性）以及 *Physical Review Letters* Vol. 124 Issue 10 整期 63 DOI 对照。

[工作流](skill/SKILL.md) · [输入模板与判断口径](skill/METHOD.md) · [示例原始字段与来源](examples/collaboration.json)

---

## 快速开始（Quickstart）

用独立的已知文献清单核对检索结果。每篇论文都留下一条查询历史，能看出检索条件挡掉了哪些记录，以及哪些身份冲突需要人来判断。离线运行，Python 3.10+。测试另需 `pytest`。

```sh
python examples/demo.py
python skill/scripts/audit.py examples/collaboration.json --out reports/coverage.json
python tools/pack_check.py
python -B -m pytest -p no:cacheprovider -q
```

---

## 用真实书目复盘一次漏检

研究问题限定在 [Šubelj 等的论文](https://doi.org/10.1371/journal.pone.0127390)参考文献 20–27 中，哪些 2010–2014 年的工作涉及科研合作或合著网络？先按[出版商 XML](https://journals.plos.org/plosone/article/file?id=10.1371/journal.pone.0127390&type=manuscript)逐项核对题名，冻结 20、21、22、23、24、26 六条。25 关注引用动力学，27 关注数据库引文拓扑，均不纳入。这里按题录层面判断相关性。

另按 DOI 获取 Crossref 元数据，范围为 11、20–27、32、35。第 27 条请求返回 HTTP 429，其余十条的题名、首作者、年份、DOI、原始响应哈希与访问时间均在示例 JSON。可按每条 locator 的 URL 重新获取，字段路径见 `METHOD.md`。在线数据可能更新。仅在这十条快照上做本地标题筛选，年份限定 2010–2014。语料有意包含已知项，不能据此推断真实数据库检索覆盖率。

| 路径 | 标题短语，任选其一 | 新增确认 | 累计 |
|---|---|---|---|
| 初查 | `scientific collaboration` | 20、24 | 2/6 |
| 初查后选择 A | `scientific cooperation`、`collaboration network` | 26 | 3/6 |
| 初查后选择 B | `co-authorship`、`research collaboration` | 22、26 | 4/6 |

两条路径各用两轮、三个短语，复用同一个参考集、同一批元数据。B 针对遗漏题名回顾性设计。[第 22 条](https://doi.org/10.1140/epjb/e2011-10746-5)使用合著网络的说法，A 的短语都没出现。第 26 条用 `research collaboration`，两个补检方案都能找到。补检 B 新增 2/6，较 A 多 1/6。本例展示诊断方法，没有以盲测验证泛化。

**为什么有两条仍待核？** 初查返回四行，只有两行得到确认。[第 21 条](https://doi.org/10.1371/journal.pone.0094429)的引文首作者 Levnajić 与 Crossref 所列 Lužar 不同。[第 23 条](https://doi.org/10.1007/s11192-011-0439-1)的同一 DOI 对应两种题名。继续换词不能解除这两处歧义。先查原文署名页、出版记录与勘误，再记录裁决。审计报告中的 `residual` 是尚未确认项，包含这两条已返回的记录。

换用自己的数据时，从 `METHOD.md` 的最小示例开始。保留独立参考清单及原始定位，分开保存查询结果、筛选依据与人工裁决。命令行仅写新文件。

---

## 同一 DOI 的两条书目，先读哪一条会影响结论吗？

`python examples/aliases.py` 离线复跑 [PLOS 0233432 的参考表](https://doi.org/10.1371/journal.pone.0233432)与 [Crossref 登记](https://api.crossref.org/works/10.1371/journal.pone.0233432)的合并。该表 4 条参考文献带 PMID，扣除已在前一轮开发用的 [PLOS 0265545](https://doi.org/10.1371/journal.pone.0265545) 参考表中出现的 1 条，剩 3 条。其中 2 条另有同 DOI 的 Crossref 登记，登记缺少 PMID。按 DOI 合并时保留出版商给出的 PMID 及其原始定位。

[输入清单](examples/aliases.json)按时间保留三次 Europe PMC 主题检索。第一次请求读取超时，第二次收到 85 行，其中 2 条匹配。重试第一条原查询得到 2 行，其中 1 条匹配。累计确认 3/3，交换书目来源顺序也得到相同 DOI 集合。第一次没有可用结果，无法计算相对该次查询的增益。这是小样本标识对齐检查，检索词参考过已知书目，不能据此估计未知论文的召回率。

---

## 整期书目中的数学公式

`python examples/demo.py` 的后半段读入[整期登记与查询快照](examples/issue.json)。逐条复核可运行下列命令：

```sh
python skill/scripts/audit.py examples/issue.json --out reports/issue.json
```

取 [Physical Review Letters 第 124 卷第 10 期](https://pubmed.ncbi.nlm.nih.gov/?term=%22Phys+Rev+Lett%22%5Bjour%5D+AND+124%5Bvol%5D+AND+10%5Bissue%5D)，将 PubMed 的整期登记与 [Crossref 月度书目](https://api.crossref.org/journals/0031-9007/works?filter=from-pub-date:2020-03-01,until-pub-date:2020-03-31&rows=500&select=DOI,title,volume,issue,published,type)按期号及 DOI 对照。65 条中有两封评论不满足 PubMed Journal Article 条件，保留 63 个独立 DOI。11 组的标题涉及 MathML 和纯文本分歧。查看 `pending_references` 可定位两份原始标题。核对完原文再另存裁决，脚本不会猜测公式是否等价。

Europe PMC 的量子主题查询超时，重试收到 503。另两个题名查询分别返回 3 与 4 条，累计确认 6 篇、待核 1 篇。整期查询作为正对照，返回 65 行。相邻一期作为负对照，也返回 65 行，没有误计。累计确认 **52/63**，待核 **11/63**。仅看 52 个已解决的参考项为 52/52，固定分母下只改变待核项认定的范围为 52/63 到 63/63。整期对照用于检验标识关联。主题检索增益因初查失败而未知。

快照只保留复算字段。每条记录的定位前缀指向 JSON 内 `source_manifest` 的请求资料，包含采集时间、公开 URL 及收到响应时的原始 SHA-256。在线数据库会更新。未另附完整接口响应，离线重放使用保存的字段。

---

## 验证清单（Verification）

| 检查项 | 执行命令 | 实测结果 |
|---|---|---|
| 离线回归测试 | `python -B -m pytest -p no:cacheprovider -q` | `34 passed`（覆盖补检路径、别名顺序无关与整期公式歧义） |
| Skill 打包规范检查 | `python -B tools/pack_check.py` | `PASS`（10 UTF-8 files, 71,596 bytes） |
| 双场景离线演示 | `python examples/demo.py` / `python examples/aliases.py` | 零外部依赖复现三组真实书目审计快照 |
