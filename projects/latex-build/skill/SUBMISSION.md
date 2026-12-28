# 好任务

LaTeX 写作与编译常见四类高代价失误：只看退出码或停在首条报错而忽略后续 `Undefined reference`/`??`、未跑足编译轮次导致交叉引用未收敛、盲目使用 `\resizebox` 掩盖宽表溢出且忽略 `Overfull \hbox`/未转义 `%`/`_`/`&`/宏包冲突，以及用错 `pdflatex`/`xelatex` 引擎或交付无法复跑的碎片源码。本作品把源码静态体检、多轮收敛编译、全量日志诊断与 PDF 文本回读串成可复现闭环。

# 好作品

本 Skill 采用「契约优先 + 双件套直读工具 + 可复现 LaTeX 构建校验器」架构：

1. **`SKILL.md`**：定义契约优先规则、模板与宏包最小改动原则、CJK/`fontspec` 引擎路由、全量 `.log` 错误/警告排查、PDF 文本回读与缺 TeX 环境诚实降级策略。
2. **`scripts/inspect_inputs.py`**（直读输入体检，纯标准库）：一条命令扫描 `/input`，探测主文件候选、宏包集合、重复 `\label`、未定义 `\ref`/`\cite`、CJK/`fontspec` 引擎建议及当前环境可用工具。
3. **`scripts/audit_output.py`**（直出契约、源码与编译日志审计，纯标准库）：校验严格 JSON、`case_id`、`output_contract`、占位符、静态引用完整性与致命 `.log`/伪 PDF 拦截；同时以 **soft-WARN（exit 0）** 检出未配对数学/环境定界符、正文未转义 `%`/`_`/`&`、磁盘缺失的 `\includegraphics` 资产、宏包顺序/选项冲突（`inputenc`+`xeCJK`/`fontspec`、`cleveref` 早于 `hyperref`、重复选项冲突）、重跑提示以及 `Overfull`/重度 `Underfull (badness 10000)` 排版预警。
4. **`scripts/build.py`（保留原有构建器，详见 `references/CONTRACT.md`）**：执行多轮编译直至 `.aux` 稳定、记录输入 SHA-256 与标签页码，并对编译 PDF 执行断言核查。
5. **`references/RUBRIC_AND_CHECKLIST.md`**：沉淀评分映射、核查表与常见 LaTeX 报错恢复对照手册。

适用条件：纯 UTF-8 文本 Skill；完整编译需运行环境安装 TeX Live/Poppler（缺失时自动诚实降级）。

# 好效果

- **本地单元测试与对抗故障注入验证**：`pytest -v -p no:cacheprovider tests` 全部通过（无 TeX 环境时按设计跳过集成编译测试），覆盖既有 `build.py`、`inspect_inputs.py`、`audit_output.py` 以及 R4 对抗用例（裸 `15%` 截断正文、未转义 `_`/`&`、缺失 `\includegraphics` 与无扩展名 `.png` 解析、`inputenc`+`xeCJK` / `cleveref`-before-`hyperref` / `xcolor` 选项冲突、重度 `Underfull (badness 10000)` 均以 warn-only 精准报告）。
- **诚实边界**：以上为本地确定性测试验证，不含平台隐藏测试集成绩；真实 Base Agent vs Skill Agent 增益以 Harbor 评测为准。
