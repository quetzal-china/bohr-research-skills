# 好任务

学术 PPT 生成与迭代最常见的四类失真是：按 zip 文件名而非放映顺序（`sldIdLst`）定位页面导致改错页、局部改动顺带破坏母版/字体/未改页、静默修改隐藏页或丢失证据定位与回退哈希、以及不检查文本框溢出/越界与渲染 PDF 就直接交稿。本作品保障每一轮修改都保留母版与 run 级样式、精准留痕、可回退并经过版式/渲染核验。

# 好作品

本 Skill 采用「契约优先 + 双件套直读工具 + 外科手术式 PPTX 修订引擎」架构：

1. **`SKILL.md`**：定义契约优先规则、放映顺序索引、母版与 `<a:rPr>` 保护、隐藏页显式授权、科学证据零改写及 PDF/PNG 渲染闭环。
2. **`scripts/inspect_inputs.py`**（直读输入体检，纯标准库）：一条命令扫描 `/input` 中 `.pptx`/JSON/CSV，按 `sldIdLst` 列出真实页序、隐藏页、字数密度、图表/图片数、声明字体与画布 EMU 尺寸，自动预警**隐藏页**与**放映顺序≠文件编号**。
3. **`scripts/audit_output.py`**（直出契约与 PPTX 越界审计，纯标准库）：校验严格 JSON（禁 `NaN`/`Infinity`）、`case_id`、`output_contract`、占位符拦截（JSON 与 PPTX 双重检查）、**形状越界（canvas EMU 1% 容差）**、**高文本密度预警（>1200 字符/页）**及 **PDF 预览魔数/完整性检查**，失败返回 exit code `1`。
4. **`revise.py` & `preview.py`（保留原有修订与预览核心，详见 `METHOD.md`）**：精确替换文本并保留两边 `<a:rPr>`，校核未改部件字节一致、父版 SHA-256 防错覆盖及无 LibreOffice 时诚实降级 `partial`。
5. **`references/RUBRIC_AND_CHECKLIST.md`**：沉淀评分映射、核查表与最小调用示例。

适用条件：纯 UTF-8 文本 Skill，零强制第三方依赖。不适用：无渲染器时伪造 PDF/PNG 预览，或无源数据臆造实验图。

# 好效果

- **公开示例与本地测试**：`pytest -v -p no:cacheprovider tests` 全部通过，覆盖重排页序两轮修订、run 级样式保留、父版 SHA-256 校验、隐藏页拦截、XML 转义与多 run 编辑、同页脚注与跨页漂移拦截、无渲染器诚实 `partial` 降级，以及新增 `inspect_inputs.py`（放映顺序≠文件名 + 隐藏页预警）和 `audit_output.py`（PPTX 占位符、越界形状预警、伪 PDF 拦截均精准触发）。
- **诚实边界**：以上为本地确定性测试验证，不含平台隐藏测试集成绩；真实 Base Agent vs Skill Agent 增益以 Harbor 评测为准。

- **Round-4 对抗性加固验证（`tests/test_r4_hardening.py`）**：`audit_output.py`（严格 warn-first）新增原生 PPTX 批注（`ppt/comments/comment*.xml`）解析、非背景元素 2D 碰撞重叠检出、小字号（`<12pt`）与标题/正文层级倒置预警，以及审稿修订条目的幻灯片目标与闭环状态核查。
