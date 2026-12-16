# 从摘录到成对比较

Python 3.10+ 标准库，不联网。在含 matrix.py 的目录执行。

```sh
python matrix.py sample.json sample-run
```

[sample.json](sample.json) 是自编示例，不能作为研究证据。预期生成 sample-run/comparison.json，2 行与 1 个组合。报告 A 为 0.02 min⁻¹，乘 60 得 1.20 h⁻¹。报告 B 为 0.8 h⁻¹。已列条件相同，左减右得 0.40 h⁻¹。该演示仅检查声明的字段，实际材料应增加其余相关条件。

## 输入约定

- question 是比较问题。保留原 case_id。documents 中每份 source_document_id 唯一。study 为同一研究的共同标识，version 说明文件修订，source 可记实际文件路径。paragraphs 是原段落 ID 到文本的映射。需要把表头、正文和脚注分别保留。段落 ID 为字符串。自有无段号材料才可定义且记录本地坐标规则。
- observations 每行含唯一 id、原 source_document_id 和 cells。每格写成 [原文短串, 段号]。分类字段或条件可追加第 3 项作为明确核定的比较名称或等值条件，需在交付物另附映射依据和推导。value 和 units 禁止这种覆盖。缺报写成 {"missing":"not_reported","detail":"查过的位置"}，还可用 unreadable、not_checked、unresolved。
- 固定字段为 task、metric、units、material、pollutant、budget 和 value。用 conditions 列出所有额外比较条件，例如浓度、光源和数据划分，避免漏检。非此场景或不适用字段须单独解释。脚本缺少固定条件会保留待核；此时按任务人工完成适用的子集。contrast_field 可选 material 或一个额外条件，只放开同一文件内主动改变的那一项。
- 可选 claims 逐条登记要复查的说法。填 id、left、right、source_document_id、evidence 数组和 relation。gt 或 lt 表示左值大于或小于右值。same_measurement 表示已人工确认两处描述同一测量，复核值与量纲。指定关系由读者从原句解释，程序只检查定位和数字逻辑。

## 输出与边界

每个单元格返回文档、版次、段号、原文和定位状态。offset 为 NFKC 与空白折叠后的零基字符偏移。短串重复时回查并补充更细坐标。值限定为独立的十进制数或科学计数法。范围、误差、限值、含糊单位请在最终矩阵原样保留。h⁻¹ 为速率换算目标。g/L 乘 1000 得 mg/L，h 乘 60 得 min。fraction 乘 100 得 %，两个百分数相减得百分点。只有表头明确表示纯比例时才能用 fraction。ppm、mM 和质量浓度不互换。未知单位不做数值综合。

每一对列出 different、reasons、scope 和 status。aligned 只表示声明的字段相容。separate 有明确差异，review 需再核。只有 aligned 才有 arithmetic。涉争议且其余条件相符的同文表内算式单独存入 audit_only，供查错使用，不能作为可用差值。跨文档禁用争议值的作差。coverage 按全部观测、配对和可核对的正文主张分开计数。导出前验证全量配对、用途及原值换算。程序不计算合并效应、不推断统计显著性。相同字串无法证明两项定义相同。结果需按工单整理后再交付。

输出必须是新目录。遇到无效 JSON、重复标识或缺失材料时，先保留原始文件和已核对单元格，修订副本后换新目录运行。新增一篇时追加文档和观测，再按 input_sha256 以及受影响的行对比修订。
