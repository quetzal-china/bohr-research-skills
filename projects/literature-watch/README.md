# 这条提醒值得打开吗？

检索列表刚出现的题录，有可能是几年前的论文、预印本更新或同一研究的会议版。这个工作流把每条提醒拆回订阅、原始位置、身份判断和观察窗口，研究者可以检查为什么出现、为什么保留待核，以及哪些来源尚未覆盖。

Python 3.10+，仅标准库，测试另需 pytest。前三条命令均可离线运行。所有输出停在本地。

```sh
python examples/demo.py
python examples/stream.py
python skill/watch.py examples/pairs.json review.json
python -m pytest -q
python tools/pack_check.py
```

## 四组论文，两个识别策略

在同一组公开题录上，按规范 DOI 首次出现生成 8 条新文记录，另外 3 次同号修订被当成重复。重放版本记录后得到 4 次首次观察、3 次版本修订和 4 个需要核对的出版关联。出版关联仍需查看原文，不能把减少的提醒数当作去重准确率。示例按预印本版本提交和 Crossref 创建时间回放，并未在这些历史日期实际运行。

| 作品 | arXiv 版本 | 出版题录 |
|---|---|---|
| BERT | [v1](https://arxiv.org/abs/1810.04805v1) · [v2](https://arxiv.org/abs/1810.04805v2) | [NAACL](https://doi.org/10.18653/v1/N19-1423) |
| SQuAD | [v1](https://arxiv.org/abs/1606.05250v1) · [v2](https://arxiv.org/abs/1606.05250v2) | [EMNLP](https://doi.org/10.18653/v1/D16-1264) |
| BART | [v1](https://arxiv.org/abs/1910.13461v1) | [ACL](https://doi.org/10.18653/v1/2020.acl-main.703) |
| GLUE | [v1](https://arxiv.org/abs/1804.07461v1) · [v2](https://arxiv.org/abs/1804.07461v2) | [Workshop](https://doi.org/10.18653/v1/W18-5446) |

[题录摘录](examples/pairs.json)中保留原始网页或响应的 SHA-256、来源链接和采用的时间类型。arXiv 读取 citation_title、首个 citation_author、版本历史和 DOI 锚点，Crossref 使用 message 下的 DOI、title、author、created 与 published。允许联网时用 `python examples/demo.py --live` 逐项核对。网页内容与索引可能更新，字段发生变化需重新核验。

## 五次实际观察

北京时间 2026 年 12 月 16 日 19:12 至 23:00，在五个观察点读取 [arXiv cs.CL](https://arxiv.org/list/cs.CL/new) 当日列表及 [Crossref](https://api.crossref.org/works?filter=prefix%3A10.18653&sort=indexed&order=desc&rows=40) 使用前缀过滤参数 10.18653 并按索引时间倒序请求的前 40 条题录。五次返回共 200 行，193 行 DOI 以 10.18653 开头，另有 7 行以 10.3115 开头，这 7 行均未命中标题词。标题过滤词为 language model、language models、LLM、LLMs。每轮都只看可取得的有限列表。第二轮 arXiv 读取超时，保留为失败。部署前调试提取器的请求不计入这组观察。

| 观察点 | 取得行数 | 本地首次命中 | 重复命中 |
|---|---:|---:|---:|
| 19:12 | 237 | 77 | 0 |
| 20:00 | 40 | 10 | 4 |
| 21:00 | 237 | 2 | 77 |
| 22:00 | 237 | 2 | 73 |
| 23:00 | 237 | 3 | 73 |

初轮 arXiv 列表的 65 条命中里，31 条带替换标识。初始基线之后的 17 条新增观察均来自 Crossref，DOI 创建时间全部早于所处观察窗，例如 [2024.acl-long.70](https://api.crossref.org/works/10.18653/v1/2024.acl-long.70)。**这 17 条不能作为本期新发表的证据。** 这里测量了重复识别和时间口径，无从估计完整召回率或实际阅读节时。

[压缩快照](examples/stream.json)按元数据行去重，indices 还原每次来源内的顺序。arXiv 提取列表标题、首个作者查询项、编号和可见 HTML 版本，Crossref 保留标题、DOI、索引、登记、出版日期以及原始数组位置。响应摘要用于回查自留的原始快照，不能从标题还原页面。stream.py 可还原 988 条观测，比较五种乱序及历史前缀。任何窗口的重放都不会自动对外发消息。

## 自己使用

[接口与恢复](skill/METHOD.md) · [工作流程](skill/SKILL.md)。保留完整的原始快照和对应时间戳。把每次观察按窗口追加，使用上一份输出抑制重复草稿。只改标点的题名会被规范化，作者调序、缺失编号、改题重投和冲突的数据库字段仍需人工判断。撤稿公告及其复核路径只有自编控制测试，未以真实撤稿样本评估。
