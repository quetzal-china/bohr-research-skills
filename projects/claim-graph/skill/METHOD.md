# 可执行接口与边界

Python 3.10+，仅标准库。脚本只读取本地 UTF-8 JSON。在 Skill 目录运行以下命令。目标文件须为新路径。

```sh
python graph.py tiny.json annotations.json check.json
```

这是一份自编单句接口演示，预期图有两个节点、一条 uses 边，查询 Q 在 claims 中返回 E，状态 direct_records。多文献实跑要读所有来源，按工单逐篇补齐。用原文替换 tiny.json，按论文修改 annotations.json，不能把示例直接当答案。

## 从实际材料转换

- corpus 包含 case_id、sources。每个来源有唯一 source_id、paragraphs 及可选 doi、title、authors、license、url、version、raw_sha256。每段保留原 paragraph_id 和 text。若原材料的键不同，保留原表，另做一一对应转换。以来源内的段号作键，原字符串不折叠空白。可附 sha256 锁定该文本 UTF-8 字节。
- annotations 包含相同 case_id、nodes、claims、links、queries。各列表内 id 唯一，推荐节点名采用论文简称和文内稳定标识的组合。后续加篇只追加记录，原 ID 不变。输出不修改输入。更新时将上轮的 mentions、evidence、qualifiers 中的 paragraph_sha256 一并带回，防止同句留存而上下文已变。
- 引文均写 source_id、paragraph_id 和 quote。重复出现时给 start，按从零起算的 Unicode 码位，end 为开区间。校验要求原文连续匹配。失效边或节点进入 graph.review，其余材料仍可查。重复 ID、输入来源重号、原文摘要哈希错误会停止，请修复映射再重跑。
- 节点使用 kind、label、mentions，label 是原文词，在其 mentions 至少一处出现。每个节点只属于一个来源。跨篇规范同义词用 links 关联。工单额外要求的标准名、单位、权重、置信度及原始字段保留在原标注和交付表内。
- 关系使用 from、predicate、to、condition、role、evidence，可附同篇限定短引数组 qualifiers。角色 direct 是原文直接报告，excluded 是明确未用，reported 是转述，hypothesis 是推测，uncertain 为未能确定。禁止跨篇拼接单条关系。结论冲突请各列一条原边，在交付中另列冲突组与条件。
- links 使用 from、to、decision、reason。bridge 只对同类 concept、method、product、metric_definition 有效。来自双方的第一条 mentions 作为定义依据，请优先放有定义的短引。separate 表示明确区分，unresolved 表示尚无依据，不作等价推断。同 DOI 的来源尝试桥接会转入复核。不同 DOI 也可能有版本关系，须另外阅读判断。
- queries 使用 id、question、node，可附 predicate、direction（from、to 或 either）、source_id、expand、follow。expand 为 true 时只在起点纳入明确桥接的一跳邻居。source_id 约束返回的源内关系，不是访问权限控制，务必只输入获准材料。follow 要求首跳方向明确，从首跳另一端出发匹配指定第二谓词的出边。

## 读输出

graph 存来源、节点、关系、对齐及复核表。queries 中每项的 claims 为首跳直接边，context 是相关非直接材料，paths 为两跳路径，links 显示所涉及的跨篇判断。两跳问题只看完整 paths 判断命中。direct_records 表示有直接记录，check_roles 表示同时存在需核读的非直接材料，context_only 表示仅有上下文，not_established 表示没有完整直接记录，unknown_node 表示起点不在图内。integrity 只反映结构与引文校验，不能证明语义方向正确、许可完备或交付完整。

不要把整本材料直接发给无权限者。结果可能包含短引或存档路径。用于正式交付时按原契约映射输出并写出具体答案，查询空集需要指出未能核查的材料。

