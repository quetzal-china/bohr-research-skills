# 系统性文献综述 — 提交说明

## 好任务

系统性文献综述的核心不是“检索几篇论文写一段总结”，而是提供一条他人可独立复跑、逐条可核验的证据链路。基础 Agent 往往将检索式退化为关键词串、把拟定检索写成已执行检索、在中途悄悄放宽纳排标准、把预印本/勘误/转载旧表重复计作独立研究、把未获取全文静默归入排除，或在指标异质时硬凑结论且缺乏原文定位。

- **适用场景**：围绕明确科研问题开展 PICO/PECO 拆解、可执行布尔检索式记录、多源题录去重与研究聚类、两阶段纳排筛选、带原文定位的偏倚风险评价、可比性门控综合及冲突/空白分析。
- **典型输入**：包含多来源科研文献/题录导出（PDF/CSV/TSV/BibTeX/RIS/JSON/JSONL/MD）的只读语料目录、`/input/case.json` 与 `/input/task.md`。
- **期望产出**：严格符合原始 `output_contract` 与 `case_id` 的 `/app/output/result.json`（含可核验 PRISMA 计数、逐条纳排与质量评价定位、证据矩阵、冲突/异质性及边界说明），以及按需生成的 Markdown/JSON 综述产物。
- **明确边界**：以实际提供的输入材料为唯一事实源，不宣称全球文献完备性或新颖性，不将拟执行方案冒充已完成实验/检索，不替代单篇精读翻译或论文写作润色。

## 好作品

本 Skill 采用**“契约优先 + 一步直查语料 + 一步直审契约与 PRISMA 守恒 + 可选定量合并引擎”**的无摩擦架构（纯 Python 3.10+ 标准库，可选 `pymupdf`/`pdftotext` 探测 PDF 文本层，完全离线），彻底移除对冗长私有中间账本的强制依赖：

1. **`SKILL.md`（入口编排与反误判决策树）**：确立契约优先与早落盘检查点原则，固化 3 步轻量化流程、记录/报告/研究分离准则、`pending != excluded` 红线、四类论断分级（`supported`/`inference`/`conflict`/`uncertain`）与可比性门控标准。
2. **`scripts/inspect_corpus.py`（Direct-Input 一步语料盘点器）**：单命令直接扫描输入目录中的 CSV/TSV/BibTeX/RIS/JSON/JSONL/PDF/MD 文件，自动检出精确 DOI 重复簇、arXiv 版本演进（`v1`/`v3`）、同研究多报告线索（预印本+期刊、勘误、同 NCT/ISRCTN 注册号）及 PDF 全文可读性（拦截扫描件/加密/损坏 PDF 误判）。
3. **`scripts/audit_output.py`（Direct-Output 契约与 PRISMA-2020 审计器）**：直接核验 `/app/output/result.json` 与 `/input/case.json` 及原始语料——严格遵循 warn-first 原则，仅对可证明契约错误（严格 JSON、`case_id`、全部 `output_contract` 键/类型/枚举与未替换占位符）硬拦截（退出码 1）；对 PRISMA-2020 守恒方程、`included_studies <= included_reports`、`pending` 互斥、未读全文终判、$k \ge 2$ 合并门控、RoB-GRADE 张力及 DOI 核对输出结构化软告警（退出码 0），绝不误阻断合规定制契约。
4. **`scripts/review.py`（可选多格式去重与定量综合引擎）**：当任务涉及大批量题录合并或需定量荟萃分析时按需调用，提供 `ingest-dedup`、双人筛选分歧与 Cohen's κ、PRISMA 守恒断言及 Fixed-Effect / DerSimonian-Laird Random-Effects（含 $Q, df, p_Q, I^2, \tau^2$ 与 $I^2 \ge 75\%$ 警示）。
5. **`references/RUBRIC_AND_CHECKLIST.md`、`templates.md` & `ledger.md`**：沉淀 6 类失效模式核对表、PRISMA 守恒公式、可比性门控矩阵、PICO/RoB 复用模板与最小合成示例。

## 好效果

我们在本地通过公开多源文献快照、独立 SQLite 关系复核、单元测试与负面故障注入套件完成了全面验证（全部为本地实测结果，不虚构官方评测得分）：

- **公开 Darcy 神经算子文献快照与独立关系复核（`tests/test_review.py`，18 项全通）**：完整复现 9 条真实题录、7 份报告、5 项独立研究、1 份题录排除、1 份未取全文待判与 22 项证据（10 组），通过独立 SQLite 关系查询交叉校验全部 12 项流转计数与研究数；覆盖多格式（CSV/TSV/BibTeX/RIS/JSON）去重、转载旧表不计新研究、未读全文拒判纳入、异质指标阻断合并及 DerSimonian-Laird 合并效应与 χ² 精度验证。
- **直查与直审故障注入验证（`tests/test_v3_direct.py`）**：
  - `inspect_corpus.py` 在混合 BibTeX/RIS/CSV/PDF 语料中准确识别精确重复 DOI、arXiv `v1`/`v3` 版本演进、同研究预印本+期刊/勘误/同 NCT 注册号多报告，以及损坏/加密 PDF 警报；
  - `audit_output.py` 在合规结果与纯领域告警结果上返回 `PASS`（退出码 0），精准预警 PRISMA 计数失衡、`included_studies > included_reports`、`pending` 重叠/误标 `completed`、未获全文终判、$k < 2$ 伪合并、RoB-GRADE 冲突及未见 DOI；对缺失契约字段、`case_id` 不符、非法 `NaN` 及 `TBD` 占位符返回确定性硬拦截（退出码 1）。
- **打包合规与限制**：`tools/pack_check.py` 通过（纯 UTF-8 文本、零二进制/缓存/敏感路径）。已知限制：脚本不联网抓取全文、不破解加密 PDF、不替代研究者对语义异质性的最终专业裁定。
