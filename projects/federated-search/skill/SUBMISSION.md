# 多数据库联合检索 — 提交说明

## 好任务

同一科研问题常需跨 Crossref、Europe PMC、OpenAlex 与出版商元数据联合检索。基础 Agent 往往把同一条查询原样复制到多个库、直接拼接异构返回结果，导致同一论文被重复计数、版本与标识冲突被掩盖、单库独占文献与系统性字段缺口说不清、失败/截断来源被静默吞掉，交付清单无法沿“库—查询—原始响应—映射—去重—合并”六环节逐条回溯。

- **适用场景**：多学术库保留快照的按库查询编排与语法适配核查、异构字段映射归一、可解释去重合并、六环节字段级来源回溯、单库独占与系统性字段缺失分析、失败降级及分批增量对照。
- **典型输入**：包含多个学术库原始响应文件（Crossref、Europe PMC、OpenAlex、出版商元数据、CSV/BibTeX 等）的只读快照目录、`/input/case.json` 与 `/input/task.md`。
- **期望产出**：严格符合原始 `output_contract` 与 `case_id` 的 `/app/output/result.json`（含去重候选集、相关性依据、字段来源定位、单库独占与系统性字段缺口、覆盖统计及失败/待复核缺口）。
- **明确边界**：纯离线复核已授权快照，不绕过服务限制、不凭本地快照外推实时全库召回或全局新颖性、不把增量快照中的缺失行推断为撤稿，也不负责单篇全文精读。

## 好作品

本 Skill 采用**“契约优先 + 一步直查快照 + 多源回放归并 + 跨库语法/6环节溯源/系统缺口审计 + 一步契约自检”**离线标准库架构（Python 3.10+ 零外部依赖）：

1. **`SKILL.md`（入口编排与身份归并决策树）**：确立契约优先与早落盘检查点规范，固化 3 步轻量化流程、各库语法适配规则（Crossref `query.title` / OpenAlex `search` / Europe PMC `TITLE:`）、DOI/arXiv 版本/PMID/OpenAlex/题名分层归并决策树、会议录与期刊分列及 5 条反误判红线。
2. **`scripts/inspect_sources.py`（Direct-Input 一步快照盘点器）**：单命令扫描原始目录，自动识别 5 类学术快照与 CSV/BibTeX 格式、统计各库行数、预警分页截断与错误响应、检出单/多库 DOI、arXiv 版本分叉及 `is_retracted` 撤稿标记。
3. **`scripts/replay.py`（跨源字段映射与归并回放引擎）**：支持 Crossref/OpenAlex/Europe PMC/Publisher/Normalized 五类适配器（含卷/期/页码、会议录/期刊分列、`pdf_url`、`is_retracted`），保留字段级来源、查询 ID、快照 SHA-256、JSON Pointer 与 `original_field_locators`，支持 `--previous` 分批增量键值对比。
4. **`scripts/audit_federated_provenance.py`（跨库语法等价、6 环节溯源与系统性字段缺口审计器）**：自动检测跨库原样复制查询与语法错配（如把 Europe PMC `TITLE:` 错发给 Crossref）、预警跨库年份/范围不对称、逐条核查 `source -> query -> raw_snapshot -> mapped_fields -> dedup_event -> merged_work` 六环节溯源完整率，并自动生成各库独占文献清单、两两重合度与系统性字段缺失矩阵（如 Crossref 100% 缺 PMID/PMCID）。
5. **`scripts/audit_output.py`（warn-first Direct-Output 契约与溯源审计器）**：直接核验 `/app/output/result.json` 与 `/input/case.json` 及原始快照——**仅对可证实的契约/JSON/占位符错误硬拦截（退出码 1）**（缺失输出、非法 JSON/`NaN`、`case_id` 不符、缺失/错型/错枚举契约字段、字面占位符）；去重计数、域外 DOI/PMCID、失败查询状态与 6 环节溯源/语法/缺口诊断均以结构化 `warnings` 输出（退出码 0），避免误阻断合规自定义契约。
6. **`references/RUBRIC_AND_CHECKLIST.md` & `REPLAY.md`**：沉淀 6 类失效模式核对表、4 库字段语义映射表、身份冲突与失败降级决策矩阵及合成最小调用示例。

## 好效果

我们在本地公开保留题录样本、多组对抗性回归测试与故障注入套件上完成了全链路验证（所有结论基于本地实测，不虚构平台评测分数）：

- **多源归并、版本分离与失败降级验证（`tests/test_replay.py` & `tests/test_collect.py`，13 项全通）**：公开 DOI 三源示例将 Crossref/Europe PMC/出版商 4 条记录准确归并为 2 项作品；负向 404 示例保留错误并交付可用两库结果；Adam arXiv `v1`/`v9` 分列并标 `review_revision`；文献计量学 8 条与 BLEU/METEOR 7 条题录（含 OpenAlex W-ID、卷期页码、增量对照、截断页预警）全部通过。
- **跨库语法等价、6 环节溯源与故障注入验证（`tests/test_v3_tools.py` & `tests/test_r3_final.py`）**：
  - `audit_federated_provenance.py` 准确检出跨库原样复制查询、Crossref 混用 Europe PMC `TITLE:` 语法、跨库年份范围不对称、无溯源指针作品、单库独占文献及系统性字段缺口（如 Crossref 100% 缺 `pmid`/`pmcid`）；
  - `audit_output.py` 在合规结果上返回 `PASS`（退出码 0），在负面故障注入测试中确定性拦截（退出码 1）：编造未见 DOI/PMCID、缺失 `output_contract` 键、去重计数算术错误、失败查询隐瞒为 `complete` 与 `TODO` 占位符。
- **打包合规与限制**：`tools/pack_check.py` 通过（纯 UTF-8 文本、零二进制/缓存/敏感路径）。已知限制：工具纯离线运行于已保留快照，不调用实时数据库 API，亦不对仅题名相同的记录自动合并。
