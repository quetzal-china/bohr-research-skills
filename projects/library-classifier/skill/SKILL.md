---
name: research-library-classifier
description: Organize mixed research libraries into verifiable browsable files with SHA-256 duplicate quarantine, version distinctions, source-evidenced metadata, direct input inspection, contract verification, and hash-verified rollback.
---

# 文献与资料自动分类

适用于混有期刊论文、预印本、会议论文、学位论文、补充材料、数据集、扫描件、导出书目与行政版本说明的科研资料整理、去重、检索问答与可回滚修复任务。

**契约优先原则**：`/input/case.json` 与 `/input/task.md` 的 `output_contract` 及工作单要求高于任何脚本默认结构。凡题面明确要求特定文件名、目录结构、恢复动作、检索问答或索引字段，严格按题面补全；脚本输出仅作为可复核佐证。尽早在 `/app/output/result.json` 写入含 `case_id`、原契约全部键与 `partial` 状态的初始检查点，再逐步用实测结果更新。

## 3 步轻量化执行流（零强制中间仪式）

1. **一步盘点输入真相（Direct-Input Inspector）**
   - 读取 `/input/case.json`、`/input/task.md` 与环境资源清单，确认授权范围与全部 `output_contract` 字段；输入目录默认只读，工作文件写入 `/app/work`。
   - 一条命令扫描输入目录，直接拿到全部相对路径、权限位、字节数、SHA-256 精确重复簇、同名异字节冲突、DOI/arXiv/版本线索、6 类异常与随包书目摘要：
     ```sh
     python /skills/weekly-skill/scripts/inspect_library.py --source /input/materials --out /app/work/inspect.json
     ```
2. **按工作单与原文执行（可选 `plan` / `apply` / `rollback`）**
   - 对照原文首页、版本说明、行政工作单与随包书目核实每份文件的归属、标签、元数据与版本关系；**每条采用的字段均保留原文定位**（如 `paper.pdf#p1`、`workorder.csv#row-7`），无证据字段留空并记入 `uncertainty`，严禁凭文件名或错误领域标签臆造作者、年份或 DOI。
   - 若任务要求生成规范化实体目录、可浏览副本与可回滚操作台账，可选用标准库整理工具（按题面指定 `--hierarchy`，如 `project,kind,year` 或 `kind,year`；无须先手写复杂中间表，可直接传精简 `metadata.json` 或仅盘点复制）：
     ```sh
     python /skills/weekly-skill/scripts/organize.py plan --source /input/materials --output /app/work/plan [--metadata /app/work/metadata.json]
     python /skills/weekly-skill/scripts/organize.py apply --source /input/materials --output /app/output/organized [--metadata /app/work/metadata.json]
     python /skills/weekly-skill/scripts/organize.py rollback --output /app/output/organized
     ```
   - 若题面要求在授权可写副本上执行特定重命名、恢复、去重归档或检索问答，直接按工作单执行并记录真实前后路径、SHA-256、命中定位与未完成项。
3. **一步契约与哈希自检（Direct-Output Auditor）**
   - 写入最终 `/app/output/result.json` 后，立刻执行确定性审计；若返回非零退出码，按 `fix_items` 一轮定点修复：
     ```sh
     python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input/materials [--organized /app/output/organized]
     ```

## 核心决策树与反误判规则

- **精确重复 vs 版本差异（反误合并）**：仅 SHA-256 字节完全一致才判定 `exact_duplicate`（副本隔离至 `duplicates/<sha256[:16]>/`，不直接删除；同字节异元数据并列留痕）。DOI、arXiv 基号或标题+第一作者+年相同但**字节不同**的文件（预印本、正式版、修订版、补充材料）**全部保留**，仅记录版本/关联关系。
- **优先版本判定（反时间戳猜测）**：仅当原文或工作单唯一明确指定时标注 `preferred: true`，绝不按文件修改时间、目录名或文件名猜测正式版。
- **六类必报要素**：文件类型（含 PDF 文本层状态）、带定位元数据与缺失项、目录层级与命名降级、精确重复簇、版本差异关系、权限与操作/恢复日志。
- **六类异常显式处置**：损坏文件（`corrupted_file`/`invalid_pdf_signature`）、加密 PDF（`encrypted_pdf`，不破解）、无文本层扫描件（`scanned_no_text_layer`，无授权工具不做 OCR）、中文乱码（`mojibake_encoding`，保留原字节回退解码）、同名异字节冲突（加源路径摘要后缀不覆盖）、权限不足/空文件/符号链接（不跟随 symlink，明确标记跳过或失败，不把未完成写成完成）。

详细失败模式核对表、边缘案例决策矩阵与最小合成示例见 [references/RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md) 与 [METHOD.md](METHOD.md)。可选分类一致性/元数据冲突辅助检查：`python /skills/weekly-skill/scripts/classify_helper.py /app/work/records.json --out /app/work/classify_check.json`。依赖 Python 3.11+ 标准库（可选 `pymupdf`/`pdftotext`），完全离线运行。
