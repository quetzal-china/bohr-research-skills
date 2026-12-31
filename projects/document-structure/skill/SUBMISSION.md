# 好任务

科研 PDF 解析最常见的四类失真是：忽略版面几何导致双栏串行错读或跨页断段丢失、页眉页脚/DOI 混入正文、复杂或跨页续表丢失合并单元格与表头归属、公式符号与上下标扁平化失真，以及遇到扫描无文字层/加密/乱码字体（`\ufffd`/`(cid:XX)`/私用区字符）时靠猜测补齐文本而不标记异常页。本作品围绕“提得全、排得对、拆得清、核得回”保障阅读顺序正确、全结构可逐页/逐块回查、疑难与不可读区域诚实披露，同时以低轮次一键直出架构规避长 PDF 解析超时。

# 好作品

本 Skill 采用「4 轮防超时契约优先流程 + 一键体检/版面双模引擎 + 严格 warn-first 审计」架构，零强制中间 schema：

1. **`SKILL.md`**：定义 4 轮防超时执行协议（第 1 轮一键体检+全量结构抽取、第 2 轮先落盘合法 checkpoint、第 3 轮逐字补全与按需视觉复核、第 4 轮 warn-first 审计定稿），覆盖标题/作者单位/摘要/章节树/图表题注/脚注/公式/参考文献、跨页重复页眉页脚剔除、全宽带与多栏分离阅读顺序、合并/跨页续表及扫描/加密/乱码诚实标注。
2. **`scripts/inspect_inputs.py`**（直读输入体检 + `--extract-dir` 一键批量调用 `layout.py`）：单命令扫描 `/input` 全页，自动启用 PyMuPDF 优先（带单 PDF 表格抽取时间预算保护与 Poppler 回退），产出精简上下文安全的 `.summary.json`、完整 `.structure.json` 与双栏复排 `.reading.txt`，同步预警双栏页、重复页眉页脚、图表题注、跨页续表、公式编号、低文字扫描页及 `\ufffd`/`(cid:XX)`/PUA 乱码字形。
3. **`layout.py`**（几何版面与结构引擎，详见 `METHOD.md`）：支持跨页重复页眉页脚自动归入 `running_matter` 并保持块守恒、分带双栏阅读顺序复排、PyMuPDF 合并单元格（`rowspan`/`colspan`）与跨页续表关联、公式数学字体与上下标基线提示、`--time-budget` 防卡死保护、`--summary` 与 `--render-flagged` 视觉复核渲染。
4. **`scripts/audit_output.py`**（严格 warn-first 直出契约与版式保真审计）：**仅对可证实的契约错误返回 exit code `1`**（缺失输出、非法严格 JSON/`NaN`、`case_id` 错配、`output_contract` 缺键/错型/错枚举、字面占位符）；页数偏差、章节页序倒挂、空表、缺失题注（兼容 `Fig.`/`Figure` 归一）、缺失公式编号、未关联续表、重复页眉页脚渗入正文（含 `pages[].blocks`）、缺摘要/参考文献、未披露扫描页与未标注乱码均以非阻塞 `warnings` 输出（exit `0`）。
5. **`references/RUBRIC_AND_CHECKLIST.md` & `references/EDGE_CASE_PLAYBOOK.md`**：沉淀评分映射、核查表与对抗边界处置。

适用条件：纯 UTF-8 文本 Skill，零强制第三方依赖（有 PyMuPDF 或 Poppler 时自动启用深度页级版面解析与交叉审计）。

# 好效果

- **本地单元测试与对抗验证**：`python -B -m pytest -p no:cacheprovider tests` 与 `examples/demo.py`、`tools/pack_check.py` 全部通过，覆盖双栏复排块守恒、跨页重复页眉页脚自动剔除、`--extract-dir` 一键批量抽取与时间预算保护、合并单元格与跨页续表、公式数学字体/PUA 标记、扫描与加密 PDF 诚实处置，以及 `audit_output.py` 严格 warn-first 契约与软质量警告。
- **诚实边界**：以上为本地确定性测试与公开几何重放验证，不含平台隐藏测试集成绩；真实 Base Agent vs Skill Agent 增益以 Harbor 评测为准。
