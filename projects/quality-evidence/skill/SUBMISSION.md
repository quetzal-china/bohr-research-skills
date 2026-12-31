# 文献研究质量评价 — 提交说明

## 好任务

科研人员筛选出候选论文后，核心问题不是再看一遍摘要，而是核清“原文证据能否真正支持即将引用的那句话”：研究设计是否匹配因果或描述主张，样本与统计口径是否站得住，多试验峰值、均值与不同调参预算是否被混用，偏倚落在哪一环节，以及未报告项究竟是材料限制还是方法缺陷。基础 Agent 往往复述摘要给出空泛好评，既不锚定到句子与表行，也不敢对缺证据条目弃权。

- **适用场景**：面向多来源科研文献（算法基准、随机试验、观察性研究、重复测量、系统综述与理论工作）开展“结论导向”的六维质量与偏倚风险结构化评价、证据定位与复评分歧审计。
- **典型输入**：候选文献原文（PDF/文本）或保留检索快照、待评估目标结论、`/input/case.json` 与 `/input/task.md`。
- **期望产出**：严格符合原始 `output_contract` 与 `case_id` 的 `/app/output/result.json`（含可执行结论摘要、逐项“维度—判断—原文定位—等级—缺口”评价表、筛选依据及不确定性边界）。
- **明确边界**：本 Skill 聚焦研究设计与报告质量评价辅助，不以期刊/被引数替代逐项核查，不替代正式同行评审、事实查重、临床或政策裁决，也不将方法局限夸大为学术不端指控。

## 好作品

本 Skill 采用**“结论先定 + 一步直查可得性 + 关键项门控定位回查 + 一步契约审计”**的离线轻量架构（纯 Python 3.10+ 标准库，可选 `pymupdf`/`pdftotext` 探测 PDF 文本层）：

1. **`SKILL.md`（入口编排与六维评价决策树）**：确立契约优先与早落盘检查点规范，固化六维检查点（设计、样本、测量、统计、偏倚、报告完整性）、按研究类型特化细则（避免将不适用项判为缺陷）、5 类不可见区分、四级+不适用分级标尺（`supported`/`possible`/`observed`/`unknown`/`na`）及关键项门控汇总规则。
2. **`inspect_evidence_inputs.py`（Direct-Input 一步材料盘点器）**：单命令扫描待评材料，自动区分全文可读 PDF、无文本层扫描件、仅摘要节选与重复 DOI，提示研究类型线索（RCT/观察性/算法基准/综述/理论）与统计表线索，防止将“仅见摘要”误报为“原文未报告”。
3. **`review.py`（可选引文定位、关键项门控与复评分歧核对器）**：对批量评价记录核验引文短语与原文位置，追踪修订与双人复评分歧，强制验证关键项门控逻辑，保留所有 `unknown` 缺口并杜绝单评伪造双人一致。
4. **`audit_output.py`（Direct-Output 契约与定位审计器）**：直接核验 `/app/output/result.json` 与 `/input/case.json` 及原始材料——硬拦截契约缺失、类型/枚举错误、非法 `NaN` 及未替换占位符；对缺乏定位字段的判断与未匹配 DOI 给出温和告警而不误阻断合规定制契约。
5. **`references/RUBRIC_AND_CHECKLIST.md` & `METHOD.md`**：沉淀 6 类失效模式核对表、关键项门控汇总矩阵与明确标注的最小合成调用示例。

## 好效果

我们在本地通过公开随机种子实证论文样本、复评分歧用例、故障注入与自动化单元测试完成了全面验证（全部为本地实测，不虚构官方评测分数）：

- **公开三篇随机种子论文证据依赖与分歧验证（`tests/test_review.py` & `tests/test_disputes.py`，23 项全通）**：
  - 在 Mosbach 等 `v1` 第 8 页表 1 中，同行最大值与均值相差 18.8 个百分点，复评显式回溯第 3 页定位指标定义；两次 AI 阅读对调参预算的分歧被完整保留供人工核查；
  - 相同预设检查点在“仅摘要摘录”与“扩展全文摘录”对照下，分别保留 1/18 与 15/18 个有定位支持/限定的判断，其余诚实归入 `unknown`，验证了缺证据弃权与定位溯源机制。
- **直查与直审故障注入验证（`tests/test_v3_tools.py`）**：
  - `inspect_evidence_inputs.py` 准确区分全文算法论文、仅摘要节选、加密/损坏 PDF 与重复 DOI；
  - `audit_output.py` 在合规评价报告上返回 `PASS`（退出码 0），在负面故障注入测试中确定性拦截（退出码 1）：缺失 `output_contract` 字段、`case_id` 不符、非法 `NaN` 与 `TBD`/`TODO` 占位符，同时对无定位判断输出结构化 `warnings`。
- **打包合规与限制**：`tools/pack_check.py` 通过（纯 UTF-8 文本、零二进制/缓存/敏感路径）。已知限制：离线脚本核对定位存在性与门控路径，无法替代领域专家对深层方法学语义的最终判断。

- **Round-4 / Championship 校准加固验证（`tests/test_r4_5_adversarial.py` & `tests/test_v3_tools.py`）**：`inspect_evidence_inputs.py` 支持 `--brief` 一步契约/摘要/文本缓存预读、资助/利益冲突（`coi_or_funding_cues`）、预注册号（`preregistration_cues`）、诊断试验（QUADAS-2）线索、参考文献共引 DOI 隔离与单文件权限异常隔离；`audit_output.py` 兼容 JSON Schema 联合类型与 `required_fields+fields` 合并校验，不误拦引文内占位符，并新增致命缺陷未降级（`critical_flaw_without_downgrade`）、关键未知高评级（`critical_unknown_blocks_high_rating`）与仅摘要硬判缺陷（`abstract_only_hard_defect`）三项软告警（exit `0`）；可选脚本 `scripts/calibrate_quality.py` 校验致命缺陷天花板降级、COI 偏倚与不确定度带宽（`narrow`/`moderate`/`wide`），`review.py` 兼容位置参数与 `--out`。
