# 好任务

专利与技术文献检索最常见的五类失真是：混用申请号/公开号/授权号与优先权号、把仅观察到的引用或同优先权关联夸张成“完整同族/等效权利要求”、拿申请日/优先权日之后才公开的文献误当作现有技术（post-filing leakage）、拿过期转载页推断当前法律状态，以及在模糊 OCR 或受限库缺口处猜测字段甚至越界给出侵权/FTO 法律结论。本作品保障号码规范可回溯、优先权截止日期严审、权利层级与 NPL 轨道清晰分离、法律状态与授权边界诚实标注。

# 好作品

本 Skill 采用「契约优先 + 双件套直读工具（warn-first 审计）+ 专利线索核对器」架构：

1. **`SKILL.md`**：定义契约优先流程、四类号码分离、有限语料与 USPTO 原件区分、WO OCR 边界保留、法律状态 `unknown` 诚实规则、双轨（专利 + 非专利文献 NPL）检索及授权/合规红线。
2. **`scripts/inspect_inputs.py`**（直读输入体检，纯标准库）：一条命令扫描 `/input`，抽取专利号、IPC/CPC 小类覆盖（`cpc_ipc_subclasses`）、非专利文献 NPL 桥接（DOI/期刊/arXiv/PMID）、独立/从属权利要求拆解、优先权/申请/公开时间线，并自动标记**晚于最早优先权/申请日的潜在 post-filing 文献日期**。
3. **`scripts/audit_output.py`**（warn-first 直出契约审计，纯标准库）：**仅对可证实的契约错误返回 exit code `1`**；同族/侵权越界表述、**优先权截止日后文献泄漏（`post_filing_prior_art_leakage`）**、四类号码未分离、独权/从权未分轨、NPL 与专利未分轨、法律状态与授权边界检查均以 `warnings` 输出（exit `0`）。
4. **`trail.py`（保留原有专利线索工具，详见 `METHOD.md`）**：规范化号码、校核观察到的同族/引用链路与权利要求版本定位。
5. **`references/RUBRIC_AND_CHECKLIST.md`**：沉淀评分映射、核查表与权利要求/优先权截止日/NPL 桥接实操手册。

适用条件：纯 UTF-8 文本 Skill，零强制第三方依赖。不适用：绕过付费墙抓取受限商业库，或出具侵权/FTO 法律意见。

# 好效果

- **本地单元测试与对抗故障注入验证**：`pytest -v -p no:cacheprovider tests` 全部通过，覆盖既有 `test_trail.py`、R3 独权/从权拆解与时间线测试，以及 R4 对抗用例（CPC/IPC 小类 + NPL 桥接提取、优先权截止日后 `post_filing_prior_art_leakage` 检测、号码类型与 NPL 分轨预警均精准触发且保持 warn-first exit `0`）。
- **诚实边界**：以上为本地确定性测试验证，不含平台隐藏测试集成绩；真实 Base Agent vs Skill Agent 增益以 Harbor 评测为准。
