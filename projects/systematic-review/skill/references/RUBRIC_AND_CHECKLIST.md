# 系统性文献综述：失效模式核对表与 PRISMA-2020 决策矩阵

本参考文档沉淀系统性文献综述中的高频失效点、PRISMA-2020 守恒方程、记录/报告/研究分离准则、可比性门控标准与最小合成示例，供 Agent 自查与社区复用。

## 1. 高频失效模式与本 Skill 防护

| 编号 | 基础 Agent 常见失效 | 本 Skill 强制护栏 | 核验方式 |
| --- | --- | --- | --- |
| F1 | **检索式退化为关键词串，混写已执行与拟执行方案** | 强制记录数据库、日期、字段标签、布尔分段意图与 `observed` vs `prospective` 状态 | 核查检索溯源字段与运行边界 |
| F2 | **把预印本/期刊、勘误、转载旧表重复计作独立研究** | 严格分离 `record`、`report`、`study` 与 `origin_type: reused` | `audit_output.py` 校验 `included_studies <= included_reports` |
| F3 | **全文未获取时静默排除或凭摘要强行纳入** | 仅 `access == "read"` 可终判；未获/部分全文强制 `pending` 且整体 `status: partial` | `audit_output.py` 拦截 `unverified_fulltext_decision` / `pending_masked_as_completed` |
| F4 | **PRISMA 流转计数前后对不上、排除理由缺失** | 强制全链路 PRISMA-2020 守恒等式与逐条 `rule_id`/`reason`/`locator` | `audit_output.py` 校验 4 条守恒方程 |
| F5 | **质量评价只写“质量较高”，或把未报告当缺陷** | 逐维度判 `met`/`concern`/`unclear`，必附原文精确页段定位 | 核查 RoB 矩阵定位与未报告区分 |
| F6 | **异质指标硬做合并或伪造跨条件“冲突”** | 强制 5 项可比性门控；条件不同解释为异质性而非伪冲突 | `audit_output.py` 拦截 `invalid_pooling_k` 与异质冲突 |

## 2. PRISMA-2020 全链路守恒方程

1. **去重守恒**：$\text{identified} - \text{duplicates} - \text{alternate\_versions} = \text{screened}$
2. **题录筛选守恒**：$\text{screened} - \text{excluded\_tiab} - \text{pending\_tiab} = \text{sought}$
3. **全文获取守恒**：$\text{sought} - \text{not\_retrieved} - \text{partial\_access} = \text{assessed}$
4. **全文筛选守恒**：$\text{assessed} - \text{excluded\_fulltext} - \text{pending\_fulltext} = \text{included\_reports}$
5. **独立研究与互斥红线**：$\text{included\_studies} \le \text{included\_reports}$，且 $\text{pending} \cap \text{excluded} = \emptyset$

## 3. 记录 / 报告 / 研究分离与可比性门控决策表

| 关系场景 | 正确归属 | 计数规则 |
| --- | --- | --- |
| 同报告同版本跨库重复命中（同 DOI/同 arXiv 版本） | `duplicate_of` | 计入 `duplicates_removed` |
| 同报告不同版本（如 `arXiv v1` 与 `v3`） | `alternate_version_records`（同 `report_id`） | 不计精确重复，注明实际读核版 |
| 同研究多份报告（预印本+期刊、主文+勘误、同 NCT 随访） | 不同 `report_id`，共享 `study_id` | 仅计 1 项独立研究 |
| B 文直接转载 A 文结果表 | `origin_type: "reused"` + `original_locator` | 绝不计入独立研究数或合并效应权重 |

| 定量合并门控条件 | 通过要求 | 不满足时的强制处置 |
| --- | --- | --- |
| 独立原始研究数 $k$ | $k \ge 2$（剔除 `reused` 与同研究重复报告） | 禁止合并，输出结构化叙述综合并列明原因 |
| 结局/指标/设计/单位/干预对照/亚组 | 组内完全一致 | 按异质性分列报告，禁止混算合并效应 |
| 效应量与方差完整性 | 每项研究具备有效 SE/CI 或 SD+N | 标 `missing_variance_or_se`，仅作叙述综合 |
| 统计异质性 ($I^2$) | $I^2 \ge 75\%$ 时须附加高异质性警示 | 保留随机效应结果同时警示解释边界 |

## 4. 最小调用示例（合成演示，非正式案例结果）

```sh
# Step 1: 一步扫描原始综述语料（CSV/BibTeX/RIS/JSON/PDF），识别重复、版本与 PDF 可读性（示意命令）
python scripts/inspect_corpus.py --materials ./sample_corpus --out /tmp/inspect.json

# Step 2 (可选): 仅在大批量去重或需运行 DL 随机效应合并时调用（示意命令）
python scripts/review.py ingest-dedup ./sample_corpus/export.bib --out /tmp/dedup

# Step 3: 直接对最终交付的 /app/output/result.json 执行契约与 PRISMA-2020 守恒审计（示意命令）
python scripts/audit_output.py --case ./sample_case.json --output /tmp/result.json --materials ./sample_corpus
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
