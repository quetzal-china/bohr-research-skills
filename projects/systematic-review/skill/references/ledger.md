# 可回放筛选账

Python 3.10+ 标准库。写 UTF-8 JSON，运行：

    python -B scripts/review.py ledger.json --out review-output

| 键 | 字段要求 |
| --- | --- |
| case_id, status | 原始标识；completed、partial、missing_material、failed |
| protocol | version、question、scope、stop_rule；rules 含 id、stage、decision、reason；searches 含 id、database、date、query、filters、status；quality_dimensions 为名称数组 |
| records | id、report_id、search_id、title、version、url；duplicate_of 可指向同报告同版本的独立命中 |
| reports | id、study_id、primary_record、label、title_screen、full_screen |
| quality | report_id、dimension、judgment、record_id、location、rationale；judgment 为 met、concern 或 unclear |
| evidence | id、report_id、record_id、origin_study、origin_type（original 或 reused）、outcome、metric、design、unit、conditions、location、intervention、comparator、intervention_value、comparator_value |
| summaries | id、scope、finding、kind、evidence_ids；kind 为 supported、inference、uncertain 或 conflict |
| uncertainty | coverage、bias、gaps |
| change_records | 协议或判断变更说明，可选 |

题录决定是 retain、exclude 或 pending，stage 为 title。全文是 include、exclude 或 pending，stage 为 full。两者均有 decision、rule_id、reason、reviewer、locator。只有题录 retain 的报告填全文判定。全文登记 access 为 read、partial、unavailable 或 not_fetched，后三者对应 pending。若新旧版本报告同一试验，证据引用实际读到的位置；相同来源重复报告只能计作一个研究。

结局、指标、设计、单位相同的提取值组成叙述分组。可把不同任务、分割、训练规模等写入 design 或更细条件，避免混用。程序校验引用归属、计数与基础字段；需回到原文判断指标、实验和结论是否真的可比。定性证据可设 kind 为 narrative，写 observation，以定性的结局和单位独立分组。复用结果的 original_locator 应明确原实验位置。

以下示意输入表示收到问题但题录附件缺失。输出 review.json 的筛选计数均为 0，主结果为无法判定。

    {
      "case_id": "demo-missing",
      "status": "missing_material",
      "protocol": {
        "version": "1", "question": "同数据集上哪些方法的误差更低？",
        "scope": "所给文献附件", "stop_rule": "浏览全部附件",
        "rules": [], "searches": [], "quality_dimensions": ["可复核"]
      },
      "records": [], "reports": [], "quality": [], "evidence": [],
      "summaries": [{"id":"S1","scope":"给定材料","finding":"缺少附件，等待补充","kind":"uncertain","evidence_ids":[]}],
      "uncertainty": {"coverage":"原始资料缺失","bias":"无法评估","gaps":"需补论文附件"}
    }

