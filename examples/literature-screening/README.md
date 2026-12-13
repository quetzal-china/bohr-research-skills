# 从三源题录到系统综述待筛选台账

这个示例复用公开项目中的两套命令。先对 Crossref、Europe PMC 和 PLOS 的既有响应离线回放，再把每条返回记录连同原始来源位置登记到系统综述台账。两篇论文都研究书目数据库，示例问题限定为开放获取覆盖的数据库比较。无需联网、账号或模型调用。

从本目录运行以下命令，`--projects` 指向公开仓库的 `projects/`，`--out-dir` 使用新目录。验收使用公开仓库版本 `20e2d6318633a21c70eddbe04912ab944f6445f5`。[公开项目仓库](https://github.com/quetzal-china/bohr-research-skills)

```sh
python -B demo.py --projects ../../projects --out-dir build/screening
```

生成 `replay.json`、可编辑的 `ledger.json`，以及原系统综述工具导出的 `review/review.json` 和 `review/review.md`。台账包含 4 条来源记录和 2 份报告。一篇论文在三个来源中出现，后两条题录同指一份已发表报告，原始题录和检索编号均保留。两份报告的研究身份字段只是未核实占位符，已验证纳入的研究数为 0。

- 开放获取测量论文的标题与筛选问题直接相关，登记为需查阅全文。现有材料只有题录，全文判定待定。[出版商论文](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0265545)
- 科学数据库一致性论文的题录无法确认是否直接衡量开放获取覆盖，停在标题筛选待复核。[出版商论文](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0127390)

`screening.json` 是为演示编写的筛选标注，台账注明标注来自 Codex，待人工核实。来源文件定位以 `projects/federated-search/examples/` 为起点。每条决定保留规则、理由和出处。后续人工复核应保存到单独的台账，记录实际审查人和原文位置。DOI 只用于此示例的同版题录对齐，作品归并结果不构成研究身份或纳入判断。

本例仅支持这两篇已核验题录和冻结的演示协议。它验证来源与筛选状态的交接，研究问题的检索覆盖率仍未知。运行需要 Python 3.10+。
