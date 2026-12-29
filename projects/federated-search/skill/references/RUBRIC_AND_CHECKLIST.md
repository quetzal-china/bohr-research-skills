# 多数据库联合检索：失效模式核对表与跨源归并决策矩阵

本参考文档总结多源科研检索、字段映射、跨库去重合并与失败降级中的常见失效点、跨库字段对照与合成示例，供 Agent 执行核验与社区复用。

## 1. 高频失效模式与本 Skill 防护

| 编号 | 基础 Agent 常见失效 | 本 Skill 强制护栏 | 核验方式 |
| --- | --- | --- | --- |
| F1 | **原样复制查询并直接拼表，重复计数** | 按 DOI/PMID/PMCID/OpenAlex 分层去重，输出去重前后计数与合并明细 | `audit_output.py` 校验 `unique_works <= input_rows` |
| F2 | **合并后丢失来源库与字段出处** | 每条字段保留 `source`、`query_id`、快照路径、JSON Pointer 与 `original_field_locators` | 核对 `fields.*.observations` 与原快照 |
| F3 | **静默吞掉失败/超时/404 或截断分页** | `inspect_sources.py` 自动预警截断页与错误快照；状态强制降级 `partial` | `audit_output.py` 拦截 `status_hides_source_gap` |
| F4 | **同 DOI 不同 arXiv 版本或同题名误合并** | arXiv 版本化 URL 强制分列 `review_revision`；仅题名相同入 `review_title_only` | 审查 `deduplication[]` 待核事件 |
| F5 | **把会议录当期刊、把单页码扩写成伪区间、臆造 DOI** | `proceedings` 与 `journal` 分列；严禁臆造页码或未见标识符 | `audit_output.py` 交叉核验 `unverified_doi` / `unverified_pmcid` |
| F6 | **以本地快照外推实时全库覆盖或推断撤稿** | 明确 `scope: retained_responses_only`；缺失行不推断撤稿 | 复核 `uncertainty` 与对比边界声明 |

## 2. 跨库字段语义映射速查表

| 规范字段 | Crossref | OpenAlex | Europe PMC | Publisher HTML Meta |
| --- | --- | --- | --- | --- |
| `doi` | `DOI` | `doi` | `doi` | `citation_doi[0]` |
| `pmid` / `pmcid` | — | — | `pmid` / `pmcid` | `citation_pmid[0]` / — |
| `openalex_id` | — | `id` (`W...`) | — | — |
| `title` | `title[0]` | `title` | `title` | `citation_title[0]` |
| `year` | `published` → `issued` | `publication_year` | `pubYear` | `citation_publication_date[0]` → `citation_date[0]` |
| `journal` vs `proceedings` | `proceedings-article` 入 `proceedings`；期刊入 `journal` | `conference` 入 `proceedings`；`journal` 入 `journal` | `journalTitle` / `journalInfo.journal.title` | `citation_conference_title[0]` vs `citation_journal_title[0]` |
| `volume`/`issue`/`page` | `volume`, `issue`, `page` | `biblio.{volume,issue,first_page,last_page}` | `journalVolume`, `issue`, `pageInfo` | `citation_{volume,issue,firstpage,lastpage}[0]` |
| `is_retracted` | — | `is_retracted` (bool) | — | — |

## 3. 身份冲突与失败降级决策矩阵

| 场景 | 判定动作 | 状态影响 |
| --- | --- | --- |
| 相同 DOI + 相同/无 arXiv 版本 | 合并；按字段优先级选主值并保留所有来源观察值 | 正常（记录字段差异） |
| 相同 DOI + 不同 arXiv 版本（如 `v1` vs `v9`） | 分列保留，写入 `review_revision` | `status: partial` |
| 相同 PMID/OpenAlex ID 但 DOI 矛盾 | 拒绝合并，写入 `review_identifier_conflict` | `status: partial` |
| 无共同强标识但规范化题名相同 | 拒绝自动合并，写入 `review_title_only` | `status: partial` |
| 某库 HTTP 404/超时/限流或分页截断 | 交付其余可用来源结果，显式记录失败查询 ID 与观测边界 | `status: partial` |
| 全部可用来源成功返回 0 条 | 如实返回空结果集，记录查询原文与参数 | `status: empty` |

## 4. 最小调用示例（合成演示，非正式案例结果）

```sh
# Step 1: 一步扫描原始多源快照（示意命令）
python scripts/inspect_sources.py --materials ./sample_snapshots --out /tmp/inspect.json

# Step 2 (可选): 运行离线归并回放（示意命令）
python scripts/replay.py ./sample_manifest.json --out /tmp/replay.json

# Step 3: 对最终交付的 result.json 执行契约、去重计数与标识符溯源审计（示意命令）
python scripts/audit_output.py --case ./sample_case.json --output /tmp/result.json --materials ./sample_snapshots
```

**示意输出（合成示例，非正式测评结果）**：
```json
{
  "status": "PASS",
  "error_count": 0,
  "warning_count": 0,
  "fix_items": [],
  "warnings": []
}
```
