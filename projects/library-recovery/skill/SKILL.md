---
name: research-library-recovery
description: 在授权目录落地科研资料库，按内容哈希与版本管理实体文件，支持一步盘点、权限域隔离、归档投影、独立还原演练、编辑冲突保护与契约审计。Use for evidence-backed research file organization, archival snapshots and recovery.
---

# 科研资料库与文件管理：交给另一位研究者，能否完整取回？

适用于科研资料落库、元数据与版本链维护、跨目录迁移交接、版本恢复与检索核对任务。全部脚本仅依赖 Python 3.10+ 标准库（可选 `pymupdf`/`pdftotext` 探测 PDF 文本层），完全离线运行。

**契约优先原则**：先读 `/input/case.json`、`/input/task.md` 与环境清单，以题目原始 `output_contract`、`case_id` 及工单要求为唯一交付边界。原件只读，工作放 `/app/work`，交付放 `/app/output`。尽早在 `/app/output/result.json` 写入含 `case_id`、原契约全部键与 `partial` 状态的检查点，再逐步补齐。**若工单只要求检索、验证或恢复现有资料，直接核查实际目录与日志，不强制重新入库。**

## 3 步轻量化执行流

1. **一步只读盘点与权限摸底（Direct-Input Inspector）**
   - 先核实权限边界（允许列名/读取/复制/外发的范围；连列名都受限的目录绝不遍历）。按权限域拆分，**不同权限域严禁共享对象库、索引或哈希对照表，绝不把内容相同当作授权**。
   - 在获准范围内运行一步盘点（不可读内容时加 `--list-only`）：
     ```sh
     python /skills/weekly-skill/inspect_vault_inputs.py --source /input/materials --out /app/work/inspect.json
     ```
   - 一次性获取全部文件权限位、字节数、SHA-256 字节别名组、同名异字节冲突、空目录、版本线索、随包书目与异常文件（损坏/加密/扫描 PDF、非 UTF-8、空文件、符号链接、无权限项）。
2. **真实落库、版本链维护与独立还原演练（可选 `vault.py`）**
   - 元数据优先取项目登记、文件内部与伴随记录，逐字段标明出处与定位；缺失、推测与矛盾项单列，严禁凭文件名猜测或填示例值。**行政修订号与论文发表版本分列，时间戳只作线索**；同名异字节分开保留，字节相同可共享归档对象但各自保留原路径、来源与版本链。
   - 需执行不可变归档、目录投影或新根还原演练时，按 [METHOD.md](METHOD.md) 使用 `vault.py`（`inventory` / `capture` / `verify` / `project` / `restore`）：
     ```sh
     python /skills/weekly-skill/vault.py capture /app/work/plan.json /app/output/vault --pin /app/work/pin.txt
     python /skills/weekly-skill/vault.py project /app/output/vault /app/output/library --pin /app/work/pin.txt
     python /skills/weekly-skill/vault.py restore /app/output/vault /app/work/restore-drill --pin /app/work/pin.txt
     ```
   - 归档前保留来源基准表（相对路径、字节数、SHA-256），对每个目标路径重读核对哈希（索引正确≠副本已恢复）；在隔离空目录演练恢复再复制到新交付位，**绝不覆盖现场已编辑稿件**；未实际执行的动作必须标明 `planned`。
3. **一步契约与哈希自检（Direct-Output Auditor）**
   - 写入最终 `/app/output/result.json` 后运行确定性审计，校验契约、严格 JSON、零占位符、声称 SHA-256 与实际字节一致及交付文件真实存在；若退出码为 1，按 `fix_items` 一轮修复：
     ```sh
     python /skills/weekly-skill/scripts/verify_recovery.py --source /input/materials --delivered /app/output --plan /app/output/result.json
     python /skills/weekly-skill/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input/materials [--delivered /app/output]
     ```

## 异常与反误判红线

- **单项失败隔离**：权限不足、原件损坏、重名冲突、哈希不符、对象缺失或空间不足逐项记录影响路径与恢复步骤，**保留其余可验证产物，禁止通过改口径让失败项消失**。
- **六类要素全覆盖**：文件类型、带出处元数据、目标目录层级、字节重复别名、版本差异链、权限与操作/恢复日志逐一交代。涉及删改或不可逆操作须额外授权。

详细失效模式核对表、权限域与恢复演练决策矩阵及最小合成示例见 [references/RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md) 与 [METHOD.md](METHOD.md)。
