---
name: argument-review
description: Audit scientific manuscripts for claim-evidence gaps, causal overreach, cross-section contradictions, and citation fidelity using two-direction reverse checks, full-text PDF structural indexing, and deterministic sign/digit-safe quote & contract verification.
---

# 论文逻辑与论证审查：从结论反查原文

适用于论文审稿、主张—证据对齐、引文支持、方法/统计口径一致与跨章节前后矛盾核查。不替用户重分析原始数据、判定学术不端、查重或推荐期刊。

**契约优先原则**：先读 `/input/case.json` 与 `/input/task.md`，锁定 `case_id`、逐项审查维度、证据边界与 `output_contract` 全部键/类型/枚举。工作放 `/app/work`，尽早在 `/app/output/result.json` 保存符合原契约的部分检查点，再逐步更新。切勿强行凑缺陷——没有确证问题也可诚实交付。

## 1. 先确认能查到哪里（一步全稿结构盘点）

- 读实际原稿、附录与允许来源（领域标签不能替代正文）。面对长篇全文或 PDF 稿件，先运行一步盘点器提取按页分段的 UTF-8 文本并建立章节/图表/强结论/统计线索索引，明确总页数、可读范围与缺页/扫描页：
  ```sh
  python /skills/weekly-skill/scripts/inspect_manuscript.py --materials /input/materials --extract-dir /app/work/extracted --out /app/work/inspect.json
  ```
- 扫描页、乱码或缺失附件写明页码与所需补件；材料缺失、实质无法判断与程序执行失败分别记载；可读部分继续审，严禁把节选写成全文。

## 2. 做两次方向相反的核查 + 对齐后再报

1. **从承诺到交付**：给核心主张编号，保留作者、原话、限定词、章节及页段。把引言承诺的问题/假设逐项连到方法可观测对象、结果图表具体行列与讨论结论；明确谁在说话，将**转述他人观点、明确假设、预设对照、反例与被反驳旧观点**单独标明，绝不误判为作者自相矛盾。
2. **从结论到必要前提**：对标题、摘要与讨论中的强结论追问：哪条观察支持它？还需何种前提？先找文中最能替作者辩护的限定、稳健性检验或相反结果再判定；若同观测可由另一机制产生，写出符合材料的替代解释及区分所需证据（明示为推理反例而非新观测）。
3. **对齐后再报矛盾**：两句先按**版本、对象、分组与基线、结局定义、单位与时间窗**对齐，核查否定词与不确定性；仅同口径且不能同时成立才报矛盾，并同时给两端逐字短摘录与精确位置。同一根因波及多处归在一条下并保留全部定位。

## 3. 六类检查面（以任务具体子项为主，勿用通项取代契约字段）

| 检查面 | 可检验的核心问题 |
|---|---|
| 事实核验 | 正文的对象、数值、正负号、单位与方向能否在对应表格、图注或原始材料逐项找到？ |
| 引用支持 | 回到实际来源区分作者证据与转述；被引对象、条件与强度是否一致？仅有标题/摘要时标明核查边界。 |
| 方法设计 | 研究问题需要何种比较、时间次序或识别条件？方法实际提供哪些？外推对象是否越界？ |
| 统计报告 | 核对效应量、区间、分母、分组与脚注；未检出差异≠等效，组内变化≠组间差异。 |
| 论证链 | 从前提经隐含假设到主张是否跳步？关联升级为因果时核对是否具备识别设计。 |
| 学术规范 | 证据归属、探索与验证区分、局限披露是否达标；缺材料时不猜测动机。 |

## 4. 可执行修订与一步契约/引文自检

- 每项给 `pass`/`issue`/`pending`/`unchecked`（通过也附依据）。缺陷类型区分**事实错误、证据不足、规范问题、建议性意见**（建议单列，不计确证缺陷）。
- 每条确证问题必含：精确页段/句首定位、逐字原文（与释义分离、不加省略号篡改数值符号）、推理断点、最强反证或限定、仍成立的最窄结论、**严重度依据**（高=改变主结论/核心依据失效；中=影响局部解释/复核；低=不改实质结论的澄清；证据把握另写），以及**可直接替换的修订句**（或保留强结论所需补证条件）。
- 多版本/跨章节精确引文复核可选 `scripts/anchor.py`（见 [GUIDE.md](GUIDE.md)）。交付前务必运行一步输出审计，对 `/app/output/result.json` 做契约检查与防正负号/截断数字漂移的逐字回查；若退出码为 1，按 `fix_items` 一轮定点修复：
  ```sh
  python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input/materials --extracted /app/work/extracted
  ```

详细反误判清单、严重度标尺、降强改写模板与合成示例见 [references/RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md) 与 [references/EDGE_CASE_PLAYBOOK.md](references/EDGE_CASE_PLAYBOOK.md)。可选论证链/因果过度声称/混杂缺口检查：`python /skills/weekly-skill/scripts/check_arguments.py /app/work/claims.json --out /app/work/arg_check.json`。依赖 Python 3.10+ 标准库（可选 `pymupdf`/`pdftotext`），完全离线运行。
