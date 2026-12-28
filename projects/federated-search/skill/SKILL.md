---
name: federated-literature-replay
description: Reconcile multi-database scholarly search snapshots (Crossref, OpenAlex, Europe PMC, publisher metadata) with direct input inspection, source-evidenced deduplication, field provenance, incremental diffing, and deterministic contract verification.
---

# 多数据库联合检索与跨源归并

适用于多学术数据库联合检索、保留快照去重合并、字段来源回溯、覆盖比较与分批增量核对任务。全部脚本仅依赖 Python 3.10+ 标准库，完全离线运行。

**契约优先原则**：先读 `/input/case.json` 与 `/input/task.md`，以题目原始 `output_contract` 与 `case_id` 为唯一交付结构；`replay.py` 输出仅作中间核验账本。尽早在 `/app/output/result.json` 写入含 `case_id`、原契约全部键与 `partial` 状态的检查点，再逐步更新。

## 3 步轻量化执行流

1. **一步直查多源输入快照（Direct-Input Inspector）**
   - 直接扫描输入目录，自动识别 Crossref / Europe PMC / OpenAlex / Publisher / Normalized / CSV / BibTeX 快照、每库条数、分页截断（`total-results`/`hitCount`/`meta.count` > 行数）、HTTP 错误或空响应、跨库重合与单库独占 DOI、arXiv 版本分叉及 `is_retracted` 标记：
     ```sh
     python /skills/weekly-skill/scripts/inspect_sources.py --materials /input/materials --out /app/work/inspect.json
     ```
2. **跨源编排、去重合并与筛选（可选 `replay.py`）**
   - 若需标准化多源归并、保留字段级 JSON Pointer 溯源或对比前后增量快照，按 [REPLAY.md](REPLAY.md) 组织 manifest 并运行：
     ```sh
     python /skills/weekly-skill/scripts/replay.py /app/work/manifest.json --out /app/work/replay.json [--previous /app/work/earlier-manifest.json]
     ```
   - 适配各库检索语法与字段语义（Crossref `query.title`、OpenAlex `search`、Europe PMC `TITLE:`），记录真实请求参数、分页边界与快照哈希；若在固定本地语料上执行新检索，必须真实过滤并记录命中定位。
   - 对每条候选文献结合研究问题记录筛选结论、理由、原始字段/段落定位与置信度；无法判断的相关性、缺失字段、失败/超时来源与单库独占文献均如实披露。
3. **一步契约与溯源自检（Direct-Output Auditor）**
   - 将结果写入 `/app/output/result.json`（保留指向原始文件与 JSON Pointer 的 `original_locator` / `original_field_locators`，不仅留中间 manifest ID），执行确定性审计；若返回退出码 1，按 `fix_items` 一轮定点修复：
     ```sh
     python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input/materials
     ```

## 身份归并决策树与反误判规则

- **标识符分层判定**：
  1. 规范化 **DOI 完全一致** 且无 arXiv 版本分叉 → 合并为同一作品；保留版本化 arXiv URL（如 `v1` vs `v9`），同 DOI 不同 arXiv 版本必须分列并标 `review_revision`。
  2. **PMID / PMCID / OpenAlex W-ID** 仅在所有可见强标识互不冲突时合并；若任一强标识冲突，保持分离并标 `review_identifier_conflict`。
  3. **仅题名相同** 绝不自动合并，一律入待核队列（`review_title_only`）。
- **字段优先级与冲突保留**：默认显示优先级 `publisher > crossref > europepmc > openalex > normalized`；DOI 优先 `crossref`，PMID/PMCID 优先 `europepmc`。保留全部来源原始观察值与差异（期刊缩写、线上/印刷年份、页码 vs 文章号），绝不把单个页码扩写成伪造页码区间。会议录（`proceedings`）与期刊（`journal`）严格分列。
- **反误判红线**：
  - 保留快照的覆盖统计仅代表已观测页面，**禁止外推实时在线数据库召回率或全局新颖性**；
  - 分页截断时不可用 `total-results - rows` 估算“唯一漏检论文数”；
  - `is_retracted: false` 或缺失不能证明未被撤稿；发现 `is_retracted: true` 必先核查再推荐；
  - 增量对比中某键未再出现不可推断为撤稿，须先核查查询范围、标识变更与缺失分页；
  - 明确区分 `empty`（成功空响应）、`partial`（来源失败/截断/待复核）与 `invalid_snapshot`。

详细失效模式核对表、字段映射矩阵与合成示例见 [references/RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md) 与 [REPLAY.md](REPLAY.md)。
