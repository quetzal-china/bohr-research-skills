# 字段与恢复

Python 3.10+，仅标准库。脚本只对本地已允许读取的 JSON 进行筛选排序和关联审核。不联网，不采集商用库，不从 PDF 自动生成著录项。

```sh
python trail.py sample.json audit.json
```

示意输入含虚构编号 XX012345A1 和一个未授权占位行。期望 number_hit_rows 和 selected_rows 均为 [0]，skipped 中保留行号 1 和原因，状态 partial。不要将未授权数据写入索引。若目标文件已存在，请另选新路径。格式不符先核 UTF-8、键名和数组层级。

### 输入约定

- `query.number` 为一个带地区前缀或 PCT 的标识；`field` 可选 publication、application、pct、priority 或 any。字符标准化只用于匹配。空号可用主题查询。实用新型、无种类代码或本工具不识别的号码另查原库。
- `patent_groups` 与 `paper_groups` 各是同义词数组的数组，组内满足任一项算一次命中。英数按完整词，中文按连续子串。此处做宽召回，若要求各组均中，按 hits 的 group 序号二次筛选。
- `records` 每行保留 type（patent / paper）、source、version、checked（查询日期）、locator、title 及可选 terms。仅将确认可分享的书目字段标为 `access=shareable_metadata`，含保密内容的查询也要先脱敏。限制项只给占位，不把受限原文交给脚本。索引哈希覆盖整个已获准输入。论文可带 doi。
- 专利行含 publication（国别加数字加种类），可带 application、pct、priorities 字符串数组、filing_date、publication_date、priority_dates、prior_publication、wo_reference。authority 只在已核原件时填 facsimile 或 official_xml。交给脚本前自行验证原件，不信任来历不明的来源标签。号码列必须是字符串，日期保留原始精度。本工具仅做常见格式预筛，不检查号码是否真实存在。
- 若发现更正，按公报分别记 certificate_page（整数物理页）和 corrections。各条含 section（abstract / claims）、issued、locator、page、publication、claims（被直接更正的正整数项号数组，摘要填空数组）。claim_count 为原件正整数项数。claim_parents 可用 {"2":[1],"3":[2]} 表示原件引用关系。仅对给定、父号较小的引用记录追踪。漏录整份证书或引用图缺边无法靠程序恢复。多证书、其他栏目另行逐条审阅。claim_boundary=merged 表示需要回图。

### 输出解释

行号从零起。精确号码优先，其次对精确记录的一跳直接关联，再按主题命中组数排序。候选只表示可检查。patents 和 technical_literature 保留无命中记录，edges 逐对列相同申请、相同 PCT、直接指明的较早公报、WO 主号和观察到的共有优先权。仅两边都已核原件且有直接键时才可进入 direct_document_link。WO 主号本身缺种类代码，仅供复核。文本相似和共同优先权均不单独确立强边。冲突、重复、未核边界、缺证或数字差异见 review。只输出观察到的记录，不自动补齐族或现行状态。

corrected_claims 按输入证书定位，check_references 列待看引用。空数组不证明没有更正。completed 指本地计算完成。缺记录、待核或查询 current_status=true 返回 partial。若检索未命中，检查候选号与字段、别名、权限和地区覆盖后重新执行。输出不含官方法律判断，须另按实际工单汇总证据和缺口。
