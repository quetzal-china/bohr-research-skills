# 好任务

专利与技术文献检索最常见的四类失真是：混用申请号/公开号/授权号与优先权号、把仅观察到的引用或同优先权关联夸张成"完整同族/等效权利要求"、拿过期转载页推断当前法律状态、以及在模糊 OCR（如 WO 合并扫描页）或受限库缺口处猜测字段甚至越界给出侵权/FTO 法律结论。本作品保障号码规范可回溯、权利版本定位清晰、法律状态与授权边界诚实标注。

# 好作品

本 Skill 采用「契约优先 + 双件套直读工具（warn-first 审计）+ 专利线索核对器」架构：

1. **`SKILL.md`**：定义契约优先流程、四类号码分离、有限语料与 USPTO 原件区分、WO OCR 边界保留、法律状态 `unknown` 诚实规则、双轨（号码 + 主题/文献）检索及授权/合规红线。
2. **`scripts/inspect_inputs.py`**（直读输入体检，纯标准库）：一条命令扫描 `/input`，抽取专利号（US/WO/EP/CN/JP/KR/GB/DE）、IPC/CPC 分类号、科学文献 DOI 与原件 PDF 数量并提示逐页核对权利要求与 OCR 边界。
3. **`scripts/audit_output.py`**（warn-first 直出契约审计，纯标准库）：**仅对可证实的契约错误返回 exit code `1`**（缺失输出、非法 JSON/`NaN`、`case_id` 错配、`output_contract` 缺键或错型/错枚举、字面占位符）；同族/侵权越界表述、法律状态、来源定位与授权边界检查以 `warnings` 输出（exit `0`）。
4. **`trail.py`（保留原有专利线索工具，详见 `METHOD.md`）**：规范化号码、校核观察到的同族/引用链路与权利要求版本定位。
5. **`references/RUBRIC_AND_CHECKLIST.md`**：沉淀评分映射、核查表与最小调用示例。

适用条件：纯 UTF-8 文本 Skill，零强制第三方依赖。不适用：绕过付费墙抓取受限商业库，或出具侵权/FTO 法律意见。

# 好效果

- **本地单元测试与故障注入验证**：`pytest -v -p no:cacheprovider tests` 全部通过，覆盖既有 `test_trail.py` 全部用例，以及新增 `inspect_inputs.py`（专利号/IPC/DOI/PDF 探测）与 `audit_output.py`（契约错误返回 `1`、越界表述预警保持 exit `0`）。
- **诚实边界**：以上为本地确定性测试验证，不含平台隐藏测试集成绩；真实 Base Agent vs Skill Agent 增益以 Harbor 评测为准。
