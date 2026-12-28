# 好任务

持续追踪特定研究主题的最新文献时，直接按"本次新出现"推送极易出现四类噪音与漏报：把早已注册 DOI 只是延迟收录的旧文当成新文、把沿用同 DOI 的预印本修订吞掉或重复提醒、在来源超时/分页截断时误报"本期无新文"并推进游标导致永久漏抓、以及忽略更正/撤稿公告或超预算刷屏。研究者需要一份区分变化类型、带时间精度与故障补抓游标的精简提醒草稿与可核对账本。

# 好作品

本 Skill 采用「契约优先 + 双件套直读工具 + 可选多窗口离线重放」架构，零强制中间 schema，兼容任意 `output_contract`：

1. **`SKILL.md`**：定义契约优先流程、比较时钟与出版日期精度分离、左闭右开 `[start, end)` 时间窗、单源故障游标冻结规则、五类变化判别树（更正/撤稿风险、真正新增、延迟补录、版本修订、疑似关联待核）与预算抑制说明。
2. **`scripts/inspect_inputs.py`**（直读快照与数据源体检，纯标准库）：一条命令扫描 `/input` 中快照/批次/订阅文件，自动识别源超时/截断/报错信号、跨快照重复 DOI、更正/撤稿关键词、版本修订线索及日期精度分布（`year_only` / `date` / `datetime`）。
3. **`scripts/audit_output.py`**（直出契约与追踪审计，纯标准库）：直接核验 `/input/case.json` 与 `/app/output/result.json`（及可选 `/input`）的严格 JSON（禁 `NaN`/`Infinity`）、`case_id`、`output_contract` 字段/类型/枚举与占位符（仅对可证契约错误返回 exit code `1`）；对缺少条目标识、超提醒预算、输入含源故障但输出未披露及缺少窗口/游标说明给出非阻塞预警（`warnings`），支持 1 轮自修复。
4. **`watch.py`（保留原有离线重放核心，详见 `METHOD.md`）**：按到达顺序重放多窗口记录，输出强标识去重、版本变化、待查出版关系及单源失败补抓游标。
5. **`references/RUBRIC_AND_CHECKLIST.md`**：沉淀变化分型决策表、10 项防噪音与防漏抓检查表及最小调用清单。

适用条件：纯 UTF-8 文本 Skill，零二进制依赖，适用于主题文献增量追踪、快照对账与提醒草稿生成。不适用：未经授权外发通知或创建定时任务，或在无全库检索证据时宣称全库召回率。

# 好效果

- **公开示例重放**（四组公开论文 11 条记录 + 五次真实采样 988 条观测，`examples/`）：11 条记录按 DOI 首见给出 8 条新文与 3 条重复，版本对照精确区分为 4 次首次观察、3 次修订与 4 项待查出版关系；988 条观测回放中，基线后首次出现的 17 条题录均识别为早已登记 DOI 的延迟收录，且 1 次来源超时独立保留未误标为空结果。
- **本地单元测试与故障注入验证**：通过 `pytest -v -p no:cacheprovider tests` 验证原有 `watch.py` 全部用例，并新增 `inspect_inputs.py`（跨快照 DOI、更正/撤稿线索、源超时捕获、日期精度统计）与 `audit_output.py`（合法输出 exit 0、篡改 `case_id`/缺必填键/非法 `NaN`/残留 `TODO` 均准确 exit 1、源故障未披露与超预算准确 warn 不阻塞 exit 0）。
- **诚实边界**：以上为本地确定性测试与公开样本重放结果，不含平台隐藏测试集成绩；真实 Base Agent vs Skill Agent 增益以 Harbor 平台评测结果为准。

- **Round-4 对抗性加固验证（`tests/test_r4_5_adversarial.py`）**：`scripts/diff_watch.py` 新增跨 DOI 预印本→期刊血缘归并（`preprint_doi`/`arxiv_base`/规范化题名）、UTC 时区跨日与窗口边界截止预警（`boundary_cutoff_alerts`）及截断源（`reported_total > observed_rows`）显式归入 `source_gaps`，并新增 `references/EDGE_CASE_PLAYBOOK.md`。
