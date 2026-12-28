# 好任务

科研 PDF 解析最常见的四类失真是：忽略版面几何导致双栏串行错读、页眉页脚/DOI 混入正文、复杂或跨页续表丢失合并单元格与表头归属、以及遇到扫描无文字层/加密/乱码字体（`\ufffd`）时靠猜测补齐文本而不标记异常页。本作品保障阅读顺序正确、结构可逐页/逐块回查、疑难与不可读区域诚实披露。

# 好作品

本 Skill 采用「契约优先 + 双件套直读工具（warn-first 审计）+ 可选几何版面引擎」架构（保持 `layout.py` 轻量可选，绝不强加中间 schema）：

1. **`SKILL.md`**：定义契约优先流程、全宽带与多栏分离阅读顺序、页眉页脚剔除、章节层级树、跨页/合并表格与公式符号保真，以及扫描/加密/乱码 PDF 诚实处置。
2. **`scripts/inspect_inputs.py`**（直读输入体检，标准库优先、可选 PyMuPDF）：一条命令扫描 `/input`，校验 PDF 文件头、页数、加密状态、**低文字页（疑为扫描件）**与 **Unicode 替换符 `\ufffd`（疑为乱码字体）**，并读取 `case.json` 契约键。
3. **`scripts/audit_output.py`**（warn-first 直出契约审计，纯标准库）：**仅对可证实的契约错误返回 exit code `1`**（缺失输出、非法 JSON/`NaN`、`case_id` 错配、`output_contract` 缺键或错型/错枚举、字面占位符）；页码/区块锚点、结构信号与扫描/乱码/缺失披露以 `warnings` 输出（exit `0`）。
4. **`layout.py`（保留原有可选版面解析引擎，详见 `METHOD.md`）**：按需提供分带、分栏与阅读顺序重构。
5. **`references/RUBRIC_AND_CHECKLIST.md`**：沉淀评分映射、核查表与最小调用示例。

适用条件：纯 UTF-8 文本 Skill，零强制第三方依赖（有 PyMuPDF 时自动启用深度页级体检）。

# 好效果

- **本地单元测试与故障注入验证**：`pytest -v -p no:cacheprovider tests` 全部通过，覆盖既有 `test_layout.py` 全部用例，以及新增 `inspect_inputs.py`（PDF 头部校验）与 `audit_output.py`（契约错误返回 `1`、缺信号预警保持 exit `0`）。
- **诚实边界**：以上为本地确定性测试验证，不含平台隐藏测试集成绩；真实 Base Agent vs Skill Agent 增益以 Harbor 评测为准。
