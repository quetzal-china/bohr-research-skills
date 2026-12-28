# 科研资料自动分类：失效模式核对表与边缘案例决策矩阵

本参考文档沉淀科研资料整理、去重、版本梳理与工作单修复中的高频失效模式、边缘判定准则及最小合成调用示例，供 Agent 执行核对与社区直接复用。

## 1. 高频失效模式与反误判核对表

| 编号 | 常见失效模式（基础 Agent 痛点） | 本 Skill 强制护栏 | 核验方式 |
| --- | --- | --- | --- |
| F1 | **只给整理建议，不落地实体文件或索引** | 按授权执行 `organize.py apply` 或工作单落盘，输出真实文件与 `operations.jsonl` | 检查输出目录文件与 `audit_output.py --organized` |
| F2 | **凭文件名或错误领域标签臆造作者/年份/DOI** | 每条元数据字段强制要求 `evidence` 原文定位；缺证留空记入 `missing`/`uncertainty` | 复核 `missing_evidence:*` 告警与原文首页 |
| F3 | **按文件名/标题把不同版本当重复件覆盖或删除** | 仅 SHA-256 字节完全一致才判 `exact_duplicate` 并隔离；异字节版本全部保留 | `audit_output.py` 校验 `false_exact_duplicate` |
| F4 | **按修改时间或目录名猜测 `preferred` 正式版** | 仅当原文或行政工作单唯一指定时标 `preferred: true`，否则并列留待核查 | 核查 `preferred_source` 对应原文条款 |
| F5 | **静默漏掉损坏 PDF、空文件、乱码或符号链接** | `inspect_library.py` 盘点全部条目并显式标出 6 类异常，绝不静默丢弃 | `audit_output.py` 检测 `silent_file_drop` |
| F6 | **输出契约漂移或强套脚本私有字段** | 契约优先：`/input/case.json` 的 `output_contract` 与 `case_id` 为唯一交付边界 | `audit_output.py --case /input/case.json` 退出码 0 |

## 2. 六类边缘异常决策矩阵

| 异常信号 | 探测条件 | 强制处置动作 | 禁止行为 |
| --- | --- | --- | --- |
| `corrupted_file` / `invalid_pdf_signature` | `.pdf` 缺 `%PDF-` 头、`.docx`/`.pptx` Zip 损坏、`.json` 解析失败或文本含 NUL 字节 | 保留原字节不动，原样记录异常码与失败原因 | 禁止凭文件名补造元数据或声称解析成功 |
| `encrypted_pdf` | PDF 含 `/Encrypt` 标记或工具报加密/密码错误 | 标记 `encrypted_pdf`；仅引用经交叉核实的外部登记元数据并注明出处 | 禁止尝试破解密码 |
| `scanned_no_text_layer` | 合法 PDF 首页无提取文本层 | 标为 `scanned_no_text_layer`（可归 `scan`）；仅在授权且有 OCR 工具时做 OCR | 禁止把空提取结果写成“无 DOI/无作者”事实 |
| `mojibake_encoding` | 非 UTF-8 字节（如 GBK/GB18030）或含 `\ufffd`/`锟斤拷` | 保留原文件字节不变，回退编码提取线索并显式标注 `mojibake_encoding` | 禁止覆写原文件或静默丢弃乱码文本 |
| 同名异字节冲突 | 不同子目录下同名文件但 SHA-256 不同 | 目标路径附加源路径哈希后缀 `--<hash>`，两份全部保留并记录版本线索 | 禁止覆盖已有异字节文件 |
| `permission_denied` / `empty_file` / `skipped_link` | 权限拒绝、0 字节文件或符号链接/重解析点 | 跳过 symlink（绝不跟随），逐条写入错误/跳过状态，整体状态标 `partial` | 禁止把未完成项写成完成 |

## 3. 精确重复 vs 版本关系判定表

| 对比维度 | 精确重复 (`exact_duplicate`) | 同作异版 (`possible_related_versions_or_roles`) | 同名无关文件 (`destination_name_collision`) |
| --- | --- | --- | --- |
| 字节哈希 (SHA-256) | 完全一致 | 不同 | 不同 |
| 标识/题录关系 | 任意（若元数据矛盾标 `conflicting_exact_alias_metadata`） | 共享规范化 DOI、arXiv 基号、显式 `relation_to` 或同题+首作者+年 | 无共同标识 |
| 目录处置 | 保留规范件，其余隔离至 `duplicates/<sha256[:16]>/` | 全部保留于主库目录，写入 `relationships` | 全部保留，以源路径哈希后缀防重名 |

## 4. 最小调用示例（合成演示，非正式案例结果）

```sh
# Step 1: 一步盘点原始目录，识别重复簇、版本线索与异常（示意命令）
python scripts/inspect_library.py --source ./sample_materials --out /tmp/inspect.json

# Step 2 (可选): 当任务要求生成实体目录时执行 plan -> apply（示意命令）
python scripts/organize.py apply --source ./sample_materials --output /tmp/organized --hierarchy kind,year

# Step 3: 对最终交付的 result.json 执行契约、完整性与哈希审计（示意命令）
python scripts/audit_output.py --case ./sample_case.json --output /tmp/result.json --materials ./sample_materials
```

**示意输出（合成示例，非正式测评结果）**：
```json
{
  "status": "PASS",
  "error_count": 0,
  "warning_count": 0,
  "fix_items": [],
  "warnings": []
}
```
