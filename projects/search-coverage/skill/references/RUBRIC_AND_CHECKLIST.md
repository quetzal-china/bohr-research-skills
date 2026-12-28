# 检索覆盖率与遗漏分析：失效模式核对表与漏检归因矩阵

本参考文档沉淀已知集覆盖审计、漏检归因、定向补检与增量复核中的典型失效模式、数学口径与最小合成示例，便于 Agent 执行自检与社区复用。

## 1. 高频失效模式与本 Skill 防护

| 编号 | 基础 Agent 常见失效 | 本 Skill 强制护栏 | 核验方式 |
| --- | --- | --- | --- |
| F1 | **以检索结果定义分母，覆盖率虚高** | 强制独立冻结参考集（`reference_sha256`），无外部参考集时标 `no_denominator` | 核对参考集出处与版本哈希 |
| F2 | **把没找到的文献从清单划掉或混入排除** | 强制 `M + U + K = N` 守恒；未命中留 `other_unconfirmed`，身份待核留 `pending` | `audit_output.py` 校验 `conservation_violation` |
| F3 | **漏检归因泛泛（“关键词不好/库不全”）** | 逐条指认首个失败谓词（实际字段值 vs 查询词/时间窗/来源状态），单因素才断字段效应 | 审查 `matrix[].history[]` 观测依据 |
| F4 | **补检空转或把初查已中项重复计入增益** | `recovered` 严格与 `baseline_hits` 互斥；未运行建议不得声称增益；初查失败增益为 `null` | `audit_output.py` 拦截 `recovered_in_baseline` / `observed_gain_mismatch` |
| F5 | **用条件口径 `M/(N-U)` 冒充主覆盖率** | 主覆盖率固定 `M/N`，条件口径仅与 `U/N` 和区间 `[M/N, (M+U)/N]` 并列展示 | `audit_output.py` 校验 `coverage_ratio_mismatch` |
| F6 | **按输入顺序吞掉同 DOI 冲突或编造 DOI** | 冲突 DOI 整体置 `pending`（顺序无关）；交叉校验所有输出 DOI 源于实际材料 | `audit_output.py` 拦截 `unverified_doi` |

## 2. 五类可操作漏检归因决策表

| 漏检类型 | 判定所需证据 | 对应定向补检策略 | 反误判约束 |
| --- | --- | --- | --- |
| **查询词/同义表达缺口** (`term_absent_in_fields`) | 记录已检入快照且字段非空，但原查询词项均未命中 | 补充规范词/同义变体（如 `co-authorship`、`tidal`） | 换词未产生新 `recovered` ID 即为空转，须如实报 0 增益 |
| **检索字段过窄** (`field_restriction`) | 保持其余条件不变，仅把 `title` 扩至 `title+abstract` 后命中 | 放宽检索字段并记录单因素对照 | 未做单因素对照不可断言字段效应 |
| **时间窗截断/缺年份** (`year_window` / `missing_year`) | 文献真实出版年超出 `[lo, hi]` 或源记录年份缺失 | 核对边界年份、线上/印刷年差异或放宽时间窗 | 保留不同日期口径出处，不擅自改年份 |
| **来源覆盖/服务异常** (`incomplete_source` / `not_linked_in_snapshot`) | 来源返回超时/404/截断，或该 DOI 在本地快照中完全未出现 | 补充授权来源或记录不可用缺口 | 本地快照缺失**不能证明**线上库未收录 |
| **标识/身份冲突** (`identity_review` / `pending_reference`) | 同 DOI 题名/作者/年份分歧（如公式排版差异）或仅题名命中 | 人工回查原页与期卷后冻结新版本参考集再复跑 | 不可按输入顺序自动采信某条登记 |

## 3. 核心守恒与指标定义

- 独立参考集冻结槽位数：$N = \text{reference\_count}$
- 唯一确认命中数：$M = |\text{covered}|$；待核参考槽位数：$U = |\text{pending\_references}|$；其余未确认数：$K = N - M - U$
- 主覆盖率与遗漏率：$\text{coverage} = M / N$，$\text{omission} = (N - M) / N$，$\text{coverage} + \text{omission} = 1$
- 绝对补检增益：$\text{observed\_gain} = |\text{covered}_{\text{after}} \setminus \text{covered}_{\text{base}}| / N$（仅当初查与补检均具可测来源时非空）
- 身份敏感区间：$[M/N,\; (M+U)/N]$（仅度量 $U$ 项待核槽位的归属敏感性，不代表总体召回率）

## 4. 最小调用示例（合成演示，非正式案例结果）

```sh
# Step 1: 一步盘点参考集、冲突 DOI 与来源快照（示意命令）
python scripts/inspect_coverage_inputs.py --materials ./sample_materials --out /tmp/inspect.json

# Step 2 (可选): 运行离线已知集覆盖与补检回放（示意命令）
python scripts/audit.py ./sample_input.json --out /tmp/coverage.json

# Step 3: 对最终交付的 result.json 执行契约、M+U+K=N 守恒与 DOI 溯源审计（示意命令）
python scripts/audit_output.py --case ./sample_case.json --output /tmp/result.json --materials ./sample_materials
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
