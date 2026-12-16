# 证据矩阵的录入接口

Python 3.10+ 标准库。以 UTF-8 保存资料包。只读来源文件可以位于工作目录，路径相对于可选的 --source-root。

    python -B /skills/weekly-skill/scripts/assemble.py /app/work/packet.json --out /app/work/assessment

assessment.json 与 assessment.md 便于组装正式产物。case.json 与 task.md 决定最终输出字段与文件名。机器检查可防漏项、错引、伪造本地逐字引文和同一论文重复计数。引用是否支持判断，需要对照全文和提案逐维复核。

| 键 | 内容 |
| --- | --- |
| case_id | 原始标识 |
| status | completed、partial、missing_material 或 failed |
| question | 明确研究问题与边界 |
| protocol | scope、include、exclude、stop 均为文字，search_log 数组逐条含实际 source、query、date、outcome |
| sources | id、work_id、可选 doi、title、version、pointer、access、screen、reason、evidence |
| claims | id、statement、falsifier、scope，scope 含 object、target、method、comparison、evaluation |
| matrix | 每行含 claim_id、source_id、dimensions，五维各含 relation、reason、refs |
| feasibility | id、condition、state、test、refs。state 可为 verified、assumption、blocked 或 unknown |
| uncertainty | conflicts、biases、gaps、unknowns，逐项含 statement、refs |
| recommendation | 可执行的有条件建议 |
| change_records | 可选数组，逐条记录 change、reason 与可选 refs |

来源记录以 work_id 表示同一文献，可用 DOI 在不同版本间合并。access 可为 verified、metadata_only 或 unavailable，screen 可为 include、exclude 或 pending。被纳入的证据条目含 id、locator、quote、可选 excerpt_file。refs 引用 SourceID/EvidenceID。relation 为 same、different 或 unknown。明确的相同、不同、已核实前提均需证据。

下面的最小示例演示关键材料缺失时如何诚实落盘，实际题目需遵循各自的材料和输出契约。

    {
      "case_id": "demo-missing",
      "status": "missing_material",
      "question": "拟议方法是否已有同任务同评价条件的先例？",
      "protocol": {"scope":"给定材料","include":"目标和协议相近的原始研究","exclude":"仅关键词重合","stop":"完成材料检查","search_log":[]},
      "sources": [], "claims": [], "matrix": [], "feasibility": [],
      "uncertainty": {"conflicts":[],"biases":[],"gaps":[{"statement":"原始提案和证据附件均缺失","refs":[]}],"unknowns":[]},
      "recommendation": "补充提案和文献材料后比较。"
    }

将示例保存为 packet.json，执行 python -B scripts/assemble.py packet.json --out out。示意输出中 case_id 为 demo-missing，status 为 missing_material，main_result 的建议为补充材料后比较，sources 和 evidence_matrix 为空。


## 按原案例契约发布

将下方命令中的路径换成当前工作区。case.json 必须保持原样。支持 output_contract 直接列出字段名，或以对象键（也可置于 properties）声明字段。mapping.json 对除 case_id 之外的每个字段精确给出一个来源，比如 `{"study":{"assessment":"/main_result"},"notes":{"assessment":"/uncertainty"},"status":{"assessment":"/status"}}`。此例仅展示映射语法，实际字段取自当次题面。独有字段可录入经核验的 JSON 值，例如 `{"value":[]}`，不可借此跳过原来必需的内容。工具核对字段集合、源结果和 case_id；对象中明确声明的 JSON 类型会被检查，包括嵌套 properties、required 与数组 items。枚举、值域和题面语义由调用者复审。

```sh
python -B scripts/publish.py case.json packet.json mapping.json --source-root . --output output
```

文件写入前校验完整证据包；发布失败继续保留先前已落盘的部分结果，修正工作副本后重试。最终件为 result.json 和 assessment.md。原有 assemble.py 中间步骤仍可独立调用。
