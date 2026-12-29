# 多数据库联合检索

[玻尔 2026 年 12 月产品赛 · challenge-5c918ff0](https://play.bohrium.com/challenge/challenge-5c918ff0/guide)

Federated Literature Replay 把保留的学术数据库响应和出版商元数据归并为有来源证据的候选集。每条记录都能沿来源、请求、文件、原始字段和合并判断回查，便于复核多库独有记录和缺失字段。执行阶段只读本地文件。

## 从自己的检索词开始

```sh
python tools/collect.py "open access bibliometrics Dimensions Web of Science" --limit 5 --out-dir build/my-search
python skill/scripts/replay.py build/my-search/manifest.json --out build/my-search/replay.json
```

采集工具需要联网，将检索词发送给 Crossref 和 Europe PMC。每个来源只请求一个小页，保存实际查询、请求时间、返回的书目元数据或失败状态。默认每源 5 条，上限 10 条，遇到限流会记录服务端的等待提示并结束该来源请求。采集使用一个新目录，回放可离线重复。源库命中数可能超过保留数，此时只报告已读范围，回放状态显示 `partial`。[Crossref REST API](https://www.crossref.org/documentation/retrieve-metadata/rest-api) · [Europe PMC REST API](https://dev.europepmc.org/RestfulWebService)

## 运行示例

```sh
python examples/demo.py
python skill/scripts/replay.py examples/manifest.json --out build/demo.json
python tools/pack_check.py
python -m pytest -q -p no:cacheprovider
```

运行需要 Python 3.10+，测试需要 pytest。一键演示写入 `build/demo/`。成功案例从 Crossref、Europe PMC、PLOS 读取 4 条保留记录，按 DOI 合并为 2 项实际作品。三源共有的论文从 Europe PMC 补齐 PMID 和 PMCID，另一项只出现在示例的出版商查询范围内。负向案例回放原始失败请求。其路径误用了大写 `/EuropePMC/`，HTTP 404 使回放状态为 `partial`。结果可用示例清单中的来源、时间戳和输出中的 JSON 指针复核。示例使用公开书目元数据。

- Crossref 的保留响应仅含用到的书目字段，字段名和原始值保持原样。[Crossref 记录](https://api.crossref.org/works/10.1371/journal.pone.0265545)
- Europe PMC 的保留响应来自官方小写 `/europepmc/` 路径，对同一 DOI 的精确查询返回一条记录。[官方接口说明](https://dev.europepmc.org/RestfulWebService) · [保留响应](examples/retained/europepmc-1.json)
- PLOS 快照保留源页面的引用元数据，移除了 HTML 布局和正文。[论文一](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0265545) · [论文二](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0127390)

## 同一 DOI 下的版本核对

```sh
python skill/scripts/replay.py examples/manifest-versions.json --out build/versions.json
```

[Adam v1](https://arxiv.org/abs/1412.6980v1) 和 [Adam v9](https://arxiv.org/abs/1412.6980v9) 的页面共用 DOI。示例从每页摘录题名、版本链接和 DOI，附原始网页元素定位。查看 `deduplication` 下的 `review_revision`，两版分别保留，状态为 `partial`，需要按研究问题决定是否合并计数。记录中的 `pointer` 指向保留的 JSON，`original_field_locator` 指向原网页。脚本识别 arXiv 版本链接，其他版本体系仍需人工判断。

## 从两篇文献到第三篇

```sh
python skill/scripts/replay.py examples/manifest-journals-full.json --previous examples/manifest-journals-first.json --out build/import.json
```

这里用三篇文献计量学论文的书目响应分两批导入。第一批只保留两篇的 Crossref 与 PLOS 记录。第二批加入第三篇以及 Europe PMC 的查询结果。清单由同批实际响应构造，演示本地增量导入。每个查询保留网址，成功响应记录采集时刻和原始哈希。公开样例仅保留书目字段，PLOS 网页取 citation 元数据。

- `comparison.only_current` 有[一篇新记录](https://doi.org/10.1371/journal.pone.0297005)。[另一篇](https://doi.org/10.1371/journal.pone.0202712)补齐 PMID、PMCID，已有的 DOI 保持不变。
- [第三个 DOI](https://doi.org/10.1371/journal.pone.0143108) 的 Europe PMC 查询超时。另两源仍能核对其第 10 卷第 11 期和文章编号 e0143108。该次查询无法判断 Europe PMC 收录情况。
- 汇总 8 行、3 项，状态 `partial`。观察到的文章编号来自页码字段，不能据此推算页数。三项均有出版商 PDF 网址，未测试全文获取。

## 检查会议录、重复检索和分页

```sh
python skill/scripts/replay.py examples/manifest-metrics.json --out build/metrics.json
```

此示例可离线复跑。六份公开响应共七条题录，分别取自 ACL Anthology、Crossref 和 OpenAlex。请求、采集时刻与原始响应 SHA-256 在 [清单](examples/manifest-metrics.json) 中。保留 JSON 仅摘录必要字段，作者数组保留原顺序，ACL 网页取 citation 元数据。回放报告的文件哈希对应摘录后的本地文件。

- [BLEU 会议录](https://aclanthology.org/P02-1040/)的年份为 2002。[Crossref](https://api.crossref.org/works/10.3115/1073083.1073135) 与 [OpenAlex](https://openalex.org/W2101105183) 均记录为 2001。查看 `field_differences.year`，按研究问题选择日期口径。会议录名与 PDF 链接分别见 `proceedings` 和 `pdf_url`。
- [OpenAlex 的 2005 年记录](https://openalex.org/W2123301721)在检索和编号查询中各出现一次，按相同 W 编号合并。[同题名 ACL 记录](https://aclanthology.org/W05-0909/)没有共同标识，留给人工核实。另一个 2007 年结果保留自己的 DOI。
- 输出为 4 组记录，包括待核项。OpenAlex 检索仅保留两行，`query_log` 标明分页范围，状态为 `partial`。该示例检验来源和身份判断，不能推断全库覆盖。

## Skill 使用

入口见 [skill/SKILL.md](skill/SKILL.md)，字段映射及离线输入格式见 [skill/REPLAY.md](skill/REPLAY.md)。`skill/` 是 Harbor 提交目录。平台按实际案例运行程序，目录中只包含 Skill 与其运行说明。

运行时为每个来源保留真实查询及其返回页，使用本地路径装配清单。手工适配其他格式时，保留原始数据位置和字段对应关系。只对可信的共同标识符自动归并。标题经规范化后相同但身份未确认，以及标识符冲突，都会进入复核。复核所需的论文或完整数据由实际任务提供。公开示例仅测量本地重放结果。
