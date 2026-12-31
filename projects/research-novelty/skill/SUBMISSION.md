# 好任务

科研选题与创新性评估常见四类失效：把"封闭语料里没查到"误写成"全球首创/尚无人研究"、把应用场景迁移或弱基线对比吹成方法理论创新、把两篇论文拼凑成一个"已有先例"或把同篇预印本与期刊版当成独立双证、以及可行性只写一句空洞的"技术路线可行"。本作品把模糊设想拆成可证伪主张，在明确语料边界内完成去重先例矩阵、最强先例钢人压力测试、冲突核查与带量化触发条件的可行性决策，并以 4 轮一键语料摘要链路规避多文件逐篇读取超时。

# 好作品

本 Skill 采用「4 轮防超时契约优先流程 + 一键去重/定位摘要体检 + 严格 warn-first 审计 + 可选严格打包/映射器」架构，零强制中间 schema：

1. **`SKILL.md`**：定义 4 轮防超时执行协议（第 1 轮一键扫描全部文献与去重聚类并生成定位摘要、第 2 轮先落盘合法 `result.json` checkpoint、第 3 轮定向核查最近先例原句与钢人压力测试、第 4 轮 warn-first 审计定稿），覆盖可证伪主张与量化证伪阈值、前瞻检索协议与实际执行日志分离、记录数与唯一作品对账、同篇全维覆盖规则、5 维增量评分与翻转条件、独立双源冲突规则及最小判别小试门槛。
2. **`scripts/inspect_inputs.py`**（直读输入体检 + 去重聚类 + `--dump-digest` 定位摘要生成器，标准库优先、可选 PyMuPDF）：单命令扫描 `/input`（含文本、JSON 与 PDF），按 DOI/规范 ID/字节哈希与**规范化标题匹配**输出 `dedup_clusters`（捕获无 DOI 预印本与期刊版配对），提取带 `[p.N]`/`[L#]` 原文定位的局限、缺口与**负向/冲突线索**，一键输出紧凑 `corpus_digest.md`。
3. **`scripts/audit_output.py`**（严格 warn-first 直出契约与越界声明审计，标准库优先、可选 PyMuPDF）：**仅对可证实的契约错误返回 exit code `1`**（非法严格 JSON/`NaN`、`case_id` 错配、`output_contract` 缺键/错型/错枚举、残留占位符）；对全球新颖性与"已完成实验"越界断言、疑似未在语料（含 PDF）中出现的 DOI、重复 DOI 未做去重交代，以及可证伪假设、公平基线、最强先例钢人对比、先例矩阵、前瞻协议与检索日志分离、原文定位回链、可行性与翻转边界信号输出非阻塞 `warnings`（exit `0`）。
4. **`scripts/assemble.py` & `scripts/publish.py`（严格可选辅助，详见 `references/packet.md`）**：按需支持逐字引文归属校验、跨版本归并、独立作品冲突校验与按 `output_contract` 精确字段映射。
5. **`references/RUBRIC_AND_CHECKLIST.md` & `references/EDGE_CASE_PLAYBOOK.md`**：沉淀评分映射、创新性/可行性核查表与对抗边界处置。

适用条件：纯 UTF-8 文本 Skill，零强制第三方依赖（有 PyMuPDF 时自动深度提取 PDF 分页文本与 DOI）。不适用：脱离指定文献范围宣称全球完备性、绝对首创或已完成实验验证。

# 好效果

- **公开示例重放**（`examples/materials_case.py` / `examples/demo.py`）：两条命题分别判定为 `prior_in_scope`（由同源双版本 `10.1038/s41467-023-42992-y` / `10.1038/s41524-023-01012-9` 支撑）与 `partially_overlaps`，`DISC` 记录归并至 `10.1038/s42256-025-01055-1`，全部引文通过本地原文核对。
- **本地单元测试与对抗验证**：`python -B -m pytest -p no:cacheprovider tests` 与 `tools/pack_check.py` 全部通过（0 warnings），覆盖拼凑先例降级、伪造引文拒收、跨源错引拦截、仅元数据越界拦截、无证可行性拦截、同源伪冲突拦截、`publish.py` 错型保旧档、`inspect_inputs.py`（`dedup_clusters` 标题+DOI 去重、`--dump-digest` 分页定位与负向/冲突线索）及 `audit_output.py`（契约错误精准返回 exit `1`；越界断言、未证实 DOI、缺去重说明/协议日志/定位回链均 warn 且保持 exit `0`）。
- **诚实边界**：以上为本地确定性测试与公开示例重放，不含平台隐藏测试集成绩；真实 Base Agent vs Skill Agent 增益以 Harbor 评测为准。
