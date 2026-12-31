# 好任务

将科研汇报迁入指定 PowerPoint 模板时，常见失效是只换配色不继承母版/版式/占位符、纵横比切换（如 4:3 → 16:9）导致图表被拉伸变形、通过把字号缩到不可读硬塞长段、只改前三页而漏掉后半册一致性、漏掉讲稿备注，以及导出 PDF 后缺字或丢数字。本作品保证真实母版继承、安全区几何排布、排版层级保真、整册版式一致与真实渲染校验，同时以 4 轮防超时链路规避模板适配与渲染超时。

# 好作品

本 Skill 采用「4 轮防超时契约优先流程 + 一键模板/源稿双透视体检 + 严格 warn-first 语义谱系审计 + 可选迁移引擎」架构（纯文本 UTF-8，无 `.ps1`、无二进制）：

1. **`SKILL.md`**：定义 4 轮防超时执行协议（第 1 轮单命令透视模板布局+源稿内容与渲染器状态、第 2 轮基于真实模板生成可编辑 `.pptx` 并立刻落盘合法 `result.json` checkpoint、第 3 轮隔离 LibreOffice profile 导出 PDF/PNG 并运行 warn-first 审计、第 4 轮单轮精修并定稿），覆盖真实母版/版式/占位符继承、安全区排布、字体层级（严禁压缩至 `<10pt`）、等比缩放防拉伸、讲稿备注对齐及无渲染器诚实 `partial` 降级。
2. **`scripts/inspect_inputs.py`**（直读输入体检 + `--dump-source` 摘要生成器，标准库优先、可选 PyMuPDF）：一条命令扫描 `/input` 中模板/源稿 PPTX 与源 PDF，输出 `layout_index`、占位符 `idx`/类型与**精确安全区包围盒（英寸）**、主题字体与色板、源稿逐页文本/图表/备注预览与 PDF 摘要，并自动预警跨文件宽高比变化。
3. **`scripts/audit_output.py`**（严格 warn-first 直出契约与语义模板谱系审计，标准库优先、可选 PyMuPDF）：**仅对可证实的契约错误返回 exit code `1`**（缺失输出、非法严格 JSON/`NaN`、`case_id` 错配、`output_contract` 缺键/错型/错枚举、缺失或损坏 `.pptx`/`.pdf`、字面占位符）；采用**免疫 `python-pptx` XML 重序列化误报的语义模板谱系核查**，连同偏离主题字体、`<10pt` 极小字号风险、空白页、讲稿备注缺失、EMU 文本溢出、图像拉伸变形、源稿（含 PDF/PPTX）图表与数值遗漏及 PDF 页数/空白页核对均以非阻塞 `warnings` 输出（exit `0`）。
4. **`slide_adapter.py`（严格可选辅助）**：按需提供 `doctor` 环境自检、内嵌图表工作簿保留、渲染 PDF 逐页可见文本核查，以及无渲染器时诚实输出 `partial`。
5. **`references/RUBRIC_AND_CHECKLIST.md`**：沉淀评分映射、适配检查表与最小调用示例。

适用条件：纯 UTF-8 文本 Skill；完整生成/渲染需运行环境提供 `python-pptx`、`pymupdf` 及 LibreOffice/Poppler（缺失时自动降级并诚实报告）。

# 好效果

- **本地单元测试与对抗验证**：`python -B -m pytest -p no:cacheprovider tests`、`tools/demo.py` 与 `tools/pack_check.py` 全部通过，覆盖目标占位符 ID 解析、错误时长/丢失引文/无效页号拒收、OpenXML 模板谱系与嵌入工作簿保留、真实 PDF 漏数拦截、无渲染器诚实 `partial` 降级、`inspect_inputs.py`（`layout_index`、占位符安全区包围盒、主题色板、源稿/PDF 摘要与宽高比变化预警）及 `audit_output.py`（契约错误与字面占位符精准 exit `1`；语义模板漂移、偏离主题字体、`<10pt` 极小字号、缺失备注、空白页、拉伸图片与 PDF/PPTX 源锚点缺失准确 warn 且保持 exit `0`，XML 属性重排零误报）。
- **诚实边界**：以上为本地确定性测试验证，不含平台隐藏测试集成绩；真实 Base Agent vs Skill Agent 增益以 Harbor 评测为准。
