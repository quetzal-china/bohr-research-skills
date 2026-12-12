---
name: research-library-classifier
description: Organize mixed research libraries into actual browsable files with source-evidenced metadata, exact duplicate quarantine, version distinctions, searchable indexes and verified recovery.
---

# 文献与资料自动分类

适合有一批待整理文件和目录、导出记录或版本说明的任务。以字节哈希确定重复内容，以原文或行政记录确定文献身份、分类和版本。先提交可核查的盘点，再按授权生成整理后的实体文件、索引和恢复记录。

## 平台运行

1. 读取 /input/case.json、原题 task.md 和环境资源清单，逐项记录 case_id、任务权限、目标布局、声明的字段和 output_contract。输入材料只读。工作文件放 /app/work；及早在 /app/output/result.json 写入 case_id、已做盘点、原约定字段和 partial 状态，随后用实际产物更新。
2. 找到材料的实际根目录。先运行 plan，输出至 /app/work/inspection，得到相对路径、大小、权限、哈希、PDF 首页面探测及失败记录。若资料散落在多个目录，只盘点授权范围，用稳定、唯一的来源前缀汇合。
3. 将资料正文、随包元数据、版本说明和原始登记表交叉核查，生成 /app/work/metadata.json。每个字段必须附来源定位，如 metadata.csv#record-24、文件名#第2页，或原题工作单#第7条。对同名条目按哈希、来源路径或登记编号落实对应。扫描件、损坏或加密材料记录实际状态，只有授权且有工具时做 OCR；PDF 第一页没有文本仅是探查信号。
4. 先做计划并检查所有冲突、未分类、缺失字段与关系，必要时用原题指定层级。确认目标和授权后运行 apply，实际复制可用的实体文件。默认保留原输入，对确有权限的改名、移动或恢复要求，在可写副本上按工作单执行并记录真实的前后路径、哈希、结果和未完成项。凡题面明确要求特定文件名、恢复动作或索引字段，按题面补全；脚本的通用输出可作为佐证。
5. 对每项检索问题用 CSV 或 JSON 实际搜索，记录命中的路径、字段和值，复查正文后再回答。对相近版本保留全部文件、列出依据。读取真实输出重新核验任意恢复、索引和统计；将最终 JSON、可编辑实体及日志放到 /app/output，填写所有原 output_contract 字段与 case_id。失败、无材料、未确认分别标记。

## 调用

需要 Python 3.11+。可选 Poppler 的 pdftotext 用于首页探查。脚本不联网。

    python /skills/weekly-skill/scripts/organize.py plan --source /input/materials --output /app/work/inspection
    python /skills/weekly-skill/scripts/organize.py plan --source /input/materials --metadata /app/work/metadata.json --output /app/work/plan
    python /skills/weekly-skill/scripts/organize.py apply --source /input/materials --metadata /app/work/metadata.json --output /app/output/organized

命令里的材料路径按原案例替换。输出目录必须与输入目录分离，重复运行使用同一套元数据、层级和路径。默认 --hierarchy project,kind,year，可选任意非空子序列，如 kind,year。按场景独占输出目录，避免并发写入。操作前确认包内示例与格式说明见 METHOD.md。

## 决策

- 内容字节一致形成重复关系；副本进入 duplicates 并保留。元数据冲突保持并列记录。DOI、arXiv 基号和标题＋第一作者＋年只用于发现潜在关系，哈希不同的文件全部保存。
- 预印本、正式发表、补充材料、修订版由原文或工作单支持；不得把共同 DOI 视作同一文件，也不得因为较新的时间戳或文件名推断优先版本。只有证据支持且关系内唯一标明时采用 preferred。粗粒度标签需以原文内容为依据。
- 未证实字段留空并记录不确定性，名称模板可退回原始文件名。使用确定的可移植名称，再以源路径摘要解决目标冲突。输入内容、附件、链接和特殊文件不执行；目录副本中链接不跟随。
- 默认复制流程永不覆盖已有异字节目标。以日志复核每次实体复制；必要时运行 rollback，只清理记录证明由工具创建且哈希仍匹配的输出副本。
