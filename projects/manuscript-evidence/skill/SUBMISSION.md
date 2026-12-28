# 好任务

基于分散实验记录、表格、旧稿和文献撰写学术论文时，最易出现四类高代价错误：正文与表注/摘要数字口径不一致、将"关联/趋势"偷换为因果或显著性、捏造未提供的 DOI 或声明字段（如擅自写"无利益冲突"）、以及丢掉可编辑层级与改动痕迹。用户真正需要的是可继续编辑、每条核心主张可回查原定位、冲突与缺口诚实标注的学术成稿。

# 好作品

本 Skill 采用「契约优先 + 双件套直读工具 + 可选事实联动绑定」架构，不强迫套用私有模板：

1. **`SKILL.md`**：明确契约优先规则、证据账本字段、IMRaD 分节职责、引用与零编造红线（计划 vs 已完成、重复测量 vs 独立样本、二手转引 vs 全文直读、冲突并列与锁定段保护）。
2. **`scripts/inspect_inputs.py`**（直读输入体检，纯标准库）：一条命令扫描 `/input`，自动提取 DOCX 原生表/批注/修订标记（`<w:ins>`/`<w:del>`）、CSV/TSV 表头与行数、Markdown/TXT 标题层级、DOI 清单、统计标记与残留占位符。
3. **`scripts/audit_output.py`**（直出契约与幻觉审计，纯标准库）：同时检查 `/input/case.json`、`/app/output/result.json` 与可选成稿 `--draft`，拦截非法 JSON（`NaN`/`Infinity`）、`case_id` 漂移、契约缺键/错型、残留占位符（`TODO`/`TBD`/`{{key}}`）、**未出现在原始材料中的疑似编造 DOI**，并对未逐字出现在原文的带单位数值发出复算预警；失败返回 exit code `1` 及修复列表。
4. **`bind.py`（保留原有事实绑定引擎，详见 `METHOD.md`）**：对正文多处重复出现的事实值，提供字符级偏移追踪、作用域丢失告警、跨版本 `changes.diff` 与防篡改哈希校验。
5. **`references/RUBRIC_AND_CHECKLIST.md`**：沉淀评分映射、IMRaD 保真检查表、边界决策表与最小调用示例。

适用条件：纯 UTF-8 文本 Skill，零第三方强制依赖。不适用：无源材料凭空生成实验结果或替作者编造审批编号/参考文献。

# 好效果

- **公开示例重放**（`examples/` 两组场景）：`experiment-v2` 锁定四处 `299852.4 km/s`、两处 `[299809.7, 299895.1] km/s` 与一处 `299836.7`，保留 `10.1214/aos/1176343997` 并显式区分 `df=4` 与 `run_df=99`；`weather-v1 -> weather-v2` 正确追踪 `111 -> 116` 及 `missing/n/population` 数值变更与 `mean` 口径变更，全部 `{{...}}` 零残留且字符偏移与哈希完全一致。
- **本地单元测试与故障注入验证**：`pytest -v -p no:cacheprovider tests` 覆盖作用域丢失告警、未知键拦截、畸形事实拒收、篡改旧稿拒覆盖、Student-t 分位数核对，以及新增 `inspect_inputs.py`（DOCX 批注/修订与 DOI 探测）和 `audit_output.py`（伪造 DOI、残留 `TBD` 占位符、`case_id` 错误均返回 exit code `1`）。
- **诚实边界**：以上结果均为本地确定性测试与公开示例验证，不含平台隐藏测试集成绩；真实 Base Agent vs Skill Agent 增益以 Harbor 评测为准。

- **Round-4 对抗性加固验证（`tests/test_r4_hardening.py`）**：`crosscheck_claims.py` 新增摘要与正文/表格数值漂移比对、观察性稿件因果夸大预警、无据全球新颖性宣称预警及缺效应量/样本量的裸 `p` 值提示，`references/RUBRIC_AND_CHECKLIST.md` 补充边缘案例核对表。
