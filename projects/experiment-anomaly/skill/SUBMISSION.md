# 好任务

实验结果判读与异常分析最常见的四类失真是：把趋势写成数字复述、没有明确基线与阈值就把正常波动误判成异常、直接跳到单一未经验证的机理猜测而不列排除证据、以及写出"检查数据质量"这类不可执行的复核建议。本作品将原始曲线、多工作表工作簿与配对计算结果转化为「趋势—异常点—排序原因候选—可执行复核—后续实验建议」五段可复核结论。

# 好作品

本 Skill 采用「契约优先 + 双件套直读工具（warn-first 审计）+ 配对偏差对比器」架构：

1. **`SKILL.md`**：定义契约优先流程、五段式判读结构、精确坐标定位（文件/sheet/行/批次/通道/切分）、阈值歧义诚实区分（`source_stated` vs `exploratory`）、支持与排除证据并列及禁编造湿实验数据/因果结论红线。
2. **`scripts/inspect_inputs.py`**（直读输入体检，纯标准库）：一条命令扫描 `/input` 中 CSV/TSV 表格（表头/行数/缺失单元数）、**多工作表 `.xlsx`（通过 zip XML 列出全部 sheet 名并提醒全表检查）**、JSON 及代码/文本文件。
3. **`scripts/audit_output.py`**（warn-first 直出契约审计，纯标准库）：**仅对可证实的契约错误返回 exit code `1`**（缺失输出、非法 JSON/`NaN`、`case_id` 错配、`output_contract` 缺键或错型/错枚举、字面占位符）；趋势、异常阈值、原因假设与复核建议信号以 `warnings` 输出（exit `0`）。
4. **`scripts/contrast.py`（保留原有配对对比核心，详见 `METHOD.md`）**：量化序列/曲线间偏离并定位差异坐标。
5. **`references/RUBRIC_AND_CHECKLIST.md`**：沉淀评分映射、五段核查表与最小调用示例。

适用条件：纯 UTF-8 文本 Skill，零强制第三方依赖。不适用：编造缺失湿实验测量、重复样本或未经检验的因果根因。

# 好效果

- **本地单元测试与故障注入验证**：`pytest -v -p no:cacheprovider tests` 全部通过，覆盖既有 `test_contrast.py` 全部用例，以及新增 `inspect_inputs.py`（多工作表 XLSX sheet 探测 + CSV 缺失统计）与 `audit_output.py`（契约错误返回 `1`、缺信号预警保持 exit `0`）。
- **诚实边界**：以上为本地确定性测试验证，不含平台隐藏测试集成绩；真实 Base Agent vs Skill Agent 增益以 Harbor 评测为准。
