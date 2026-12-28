# 多数据库联合检索 — 提交说明

## 好任务

同一科研问题常需跨 Crossref、Europe PMC、OpenAlex 与出版商元数据联合检索。基础 Agent 往往把同一查询原样复制到多个库、直接拼接异构返回结果，导致同一论文被重复计数、版本与标识冲突被掩盖、单库独占文献与失败/截断来源被静默吞掉，交付清单无法沿“库—查询—原始响应—映射—去重—合并”链路核验。

- **适用场景**：多学术库保留快照的跨源查询编排、异构字段映射归一、可解释去重合并、字段级来源回溯、单库覆盖分析、失败降级与分批增量对照。
- **典型输入**：包含多个学术库原始响应文件（Crossref、Europe PMC、OpenAlex、出版商元数据、CSV/BibTeX 等）的只读快照目录、`/input/case.json` 与 `/input/task.md`。
- **期望产出**：严格符合原始 `output_contract` 与 `case_id` 的 `/app/output/result.json`（含去重候选集、相关性依据、字段来源定位、覆盖统计、单库独占记录与失败/待复核缺口）。
- **明确边界**：纯离线复核已授权快照，不绕过服务限制、不凭本地快照外推实时全库召回或全局新颖性、不把增量快照中的缺失行推断为撤稿，也不负责单篇全文精读。

## 好作品

本 Skill 采用**“契约优先 + 一步直查快照 + 可选多源回放归并 + 一步直审输出”**架构（纯 Python 3.10+ 标准库，零外部依赖，完全离线）：

1. **`SKILL.md`（入口编排与身份归并决策树）**：确立契约优先与早落盘检查点规范，固化 3 步轻量化工作流、DOI/arXiv 版本/PMID/OpenAlex/题名分层归并决策树、字段优先级、会议录与期刊分离及 5 条反误判红线。
2. **`scripts/inspect_sources.py`（Direct-Input 一步快照盘点器）**：单命令直接扫描原始输入目录，无需先手写 manifest 即可自动识别 Crossref/Europe PMC/OpenAlex/出版商/CSV/BibTeX 格式、统计各库行数、预警分页截断（`total-results`/`hitCount`/`meta.count`）与错误响应、检出跨库重合与单库独占 DOI、arXiv 版本分叉及 `is_retracted` 撤稿标记。
3. **`scripts/replay.py`（跨源字段映射与归并回放引擎）**：支持 5 类适配器映射（含卷/期/页码、会议录/期刊分列、`pdf_url`、`is_retracted`），记录每字段原始来源、查询 ID、快照 SHA-256、JSON Pointer 与 `original_field_locators`；按强标识优先级去重、隔离 arXiv 版本分叉与强标识冲突、输出单库覆盖表，并支持 `--previous` 分批增量键值对比。
4. **`scripts/audit_output.py`（Direct-Output 契约与溯源审计器）**：直接核验 `/app/output/result.json` 与 `/input/case.json` 及原始快照——检查严格 JSON（`allow_nan=False`）、`case_id`、全部 `output_contract` 键/类型/枚举、去重守恒等式（`unique_works <= input_rows`、`merged_rows == input_rows - unique_works`）、失败查询不得隐瞒为 `complete`，并交叉核查输出中所有 DOI/PMCID 均真实存在于原始材料（拦截编造标识符）；发现硬错误返回退出码 1 与可执行 `fix_items`。
5. **`references/RUBRIC_AND_CHECKLIST.md` & `REPLAY.md`**：沉淀 6 类失效模式核对表、4 库字段语义映射表、身份冲突与失败降级决策矩阵及最小合成示例。

## 好效果

我们在本地公开保留题录样本与自动化回归/故障注入测试套件上完成了全链路验证（所有结论基于本地实测，不虚构平台评测分数）：

- **多源归并、版本分离与失败降级验证（`tests/test_replay.py` & `tests/test_collect.py`）**：
  - 公开 DOI 三源示例将 Crossref、Europe PMC 与出版商 4 条保留记录准确归并为 2 项作品（Europe PMC 自动补齐 PMID/PMCID，单源出版商记录独立保留），对比直接拼接避免 2 条重复计数；
  - 负向 404 示例保留 Europe PMC 失败记录并正常交付其余两库结果且标记 `partial`；Adam arXiv `v1`/`v9` 同 DOI 不同版本链接准确分列并标 `review_revision`；
  - 文献计量学 8 条题录与 BLEU/METEOR 7 条多源题录（含 OpenAlex W-ID 合并、卷期页码映射、分批增量对照、截断页预警与同题名无强标识隔离）全部通过。
- **直查与直审故障注入验证（`tests/test_v3_tools.py`）**：
  - `inspect_sources.py` 在混合 Crossref/Europe PMC/OpenAlex/错误快照上准确识别适配器、分页截断、撤稿标记、arXiv 版本分叉与单/多库 DOI；
  - `audit_output.py` 在合规结果上返回 `PASS`（退出码 0），在负面故障注入测试中确定性拦截（退出码 1）：编造未在快照中出现的 DOI/PMCID、缺失 `output_contract` 字段、`unique_works > input_rows` 去重算术错误、有失败查询却伪报 `status: complete`、以及非法 `NaN` JSON。
- **打包合规与限制**：`tools/pack_check.py` 通过（纯 UTF-8 文本、零二进制/缓存/敏感路径）。已知限制：脚本仅核对本地已保留快照内的观测值，无法替代实时在线数据库检索，亦不对仅题名相似的记录作自动合并。
