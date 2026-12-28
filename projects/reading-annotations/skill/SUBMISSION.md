# 好任务

科研批注、别名副本和行政版本说明分散在多文件资料库中时，常见问题是：只按文件名归类导致重复文件与版本修订混淆、批注离开原文后丢失页码/类型/颜色含义、只靠关键词重合强行关联笔记，以及改动/恢复操作缺少哈希留痕与未覆盖文件清单。本作品确保资料盘点、版本关系、批注锚点、检索命中与恢复记录全部可复核。

# 好作品

本 Skill 采用「契约优先 + 双件套直读工具（warn-first 审计）+ 可选账本引擎」架构：

1. **`SKILL.md`**：定义契约优先规则、哈希实盘、重复文件/别名/版本修订区分、批注锚点保留、不编造缺失 PDF/Zotero 状态及恢复日志要求。
2. **`scripts/inspect_inputs.py`**（直读输入体检，纯标准库）：一条命令扫描 `/input` 全部文件，计算 SHA-256 前缀、检测**字节完全相同的重复文件组**、识别 PDF/JSON/文本清单与 `case.json` 契约键。
3. **`scripts/audit_output.py`**（warn-first 直出契约审计，纯标准库）：**仅对可证实的契约错误返回 exit code `1`**（缺失输出、非法 JSON/`NaN`、`case_id` 错配、`output_contract` 缺键或错型/错枚举、字面占位符）；定位/版本/哈希/恢复与未引用文件检查以 `warnings` 提示（exit `0`），避免误伤合法输出。
4. **`scripts/ledger.py`（保留原有账本工具，详见 `METHOD.md`）**：支持批注锚点、换版关联、分栏读取核查与检索记录。
5. **`references/RUBRIC_AND_CHECKLIST.md`**：沉淀评分映射、核查表与最小调用示例。

适用条件：纯 UTF-8 文本 Skill，零强制第三方依赖。不适用：虚构未提供的原始 PDF 或私有 Zotero 账号记录。

# 好效果

- **本地单元测试与故障注入验证**：`pytest -v -p no:cacheprovider tests` 全部通过，覆盖既有 `test_ledger.py` 全部用例，以及新增 `inspect_inputs.py`（重复哈希组探测）与 `audit_output.py`（错配 `case_id`/非法 `NaN`/占位符返回 `1`，域内预警保持 `0`）。
- **诚实边界**：以上为本地确定性测试验证，不含平台隐藏测试集成绩；真实 Base Agent vs Skill Agent 增益以 Harbor 评测为准。
