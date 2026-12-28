# 好任务

将科研汇报迁入指定 PowerPoint 模板时，常见失效是只换配色不继承母版/版式/占位符、纵横比切换（如 4:3 → 16:9）导致图表被拉伸变形、通过把字号缩到不可读硬塞长段、只改前三页而漏掉后半册一致性，以及导出 PDF 后缺字或丢数字。本作品保证真实母版继承、整册版式一致、页级证据可溯源并经过真实渲染校验。

# 好作品

本 Skill 采用「契约优先 + 双件套直读工具 + 模板继承迁移引擎」架构（纯文本 UTF-8，无 `.ps1`、无二进制）：

1. **`SKILL.md`**：定义契约优先流程、母版/版式/占位符继承、等比缩放防拉伸、整册批量一致性、讲稿备注对齐及 PDF/PNG 渲染校验闭环。
2. **`scripts/inspect_inputs.py`**（直读输入体检，纯标准库）：一条命令扫描 `/input` 中模板/源稿 PPTX，提取母版数、版式与占位符 `idx`/类型、主题字体、嵌入式工作簿数与画布比例，自动预警**跨文件宽高比变化**。
3. **`scripts/audit_output.py`**（直出契约与模板谱系审计，纯标准库）：校验严格 JSON、`case_id`、`output_contract`、JSON 与 PPTX 占位符拦截、形状越界预警、PDF 魔数校验，以及**模板 `slideMasters`/`slideLayouts`/`theme` XML 逐部件 SHA-256 谱系一致性拦截**（母版被擅改或丢失即返回 exit code `1`）。
4. **`slide_adapter.py`（保留原有模板迁移与 PDF 可见文本核验核心）**：包含 `doctor` 运行环境自检、内嵌图表工作簿保留、渲染 PDF 逐页可见文本核查，以及无渲染器时诚实输出 `partial`。
5. **`references/RUBRIC_AND_CHECKLIST.md`**：沉淀评分映射、适配检查表与最小调用示例。

适用条件：纯 UTF-8 文本 Skill；完整生成/渲染需运行环境提供 `python-pptx`、`pymupdf` 及 LibreOffice/Poppler（缺失时自动降级并诚实报告）。

# 好效果

- **本地单元测试与故障注入验证**：`pytest -v -p no:cacheprovider tests` 全部通过，覆盖目标占位符 ID 解析、错误时长/丢失引文/无效页号拒收、OpenXML 模板谱系与嵌入工作簿保留、真实 PDF 漏数拦截、无渲染器诚实 `partial` 降级、`-S` 环境 `doctor` 自检、受限目录暂存复用，以及新增 `inspect_inputs.py`（宽高比变化预警）和 `audit_output.py`（篡改模板主题 XML、占位符、伪 PDF 精准返回 exit code `1`）。
- **诚实边界**：以上为本地确定性测试验证，不含平台隐藏测试集成绩；真实 Base Agent vs Skill Agent 增益以 Harbor 评测为准。
