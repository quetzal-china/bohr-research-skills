# 研究路径的局部复核

Python 3.10+ 标准库。脚本只读明确列出的本地 UTF-8 文件，不发网络请求。安装后在本目录运行以下命令，换用一个尚不存在的输出路径。

```sh
python inquiry.py sample-plan.json sample-result.json
```

两个自编试验卡的示例。第一张给出 8，复测为 7。示意输出中 retrieval_status 为 executed，结论 h 为 check_counter。撤去 family:first 会缺第 1 组证据，撤去 family:second 会失去反证 q。两张卡都写 8 的假设不成立。不能用撤去反证后的样本支持这一假设。

## 两次运行

复制 [sample-plan.json](sample-plan.json)，填入自己的 question、sources 和 steps，先不写 evidence 与 claims。默认从计划所在目录取材料，也可用 --root 指定授权根目录。路径不能越界或穿过链接。检索后回读原文，把选取的锚点、判断和反证加入计划，再使用新输出名复算。

- sources 每项需 id 和相对 file，支持 txt、md、csv、tsv、json、jsonl。可带来源 URL、版本、纳排理由、family 及文件 sha256。用 excluded 写排除原因则不打开。PDF 先用允许的解析器按页导出并保留页码、原文件摘要和转换日志，关键表或双栏要目视核原页。搜 JSON/CSV 文本时也要回查字段或行列，脚本只提供物理行号。
- steps 依次给 id、terms 数组，可指定 scope 来源 ID 列表，默认查全部可读来源。after 引用前序步骤，仅表示先查的顺序，搜索独立材料时不要求前序必须命中。可另写 question、stop 和下一步，脚本原样保留。任一字面词命中即召回该文档，不区分大小写，压缩空白，不做分词或相关性裁决。相同文档和规范词只扫描一次。
- evidence 每条含 id、step、source、quote。摘录要来自该步召回的文件，区分大小写，须在一行中唯一命中。重复时给 line（从 1 起）或扩展上下文。begin 从 0 起，end 不含末位，按 Unicode 码点。review_context 提醒另行核对检索命中行与引文的关联。line_sha256 固定命中行的 UTF-8 内容，review_surrounding_text 说明引文未覆盖整行。尤其要核对否定、条件和上下文。原始段落、版本与解释可写到额外字段。
- claims 每条含 id、text、needs，例如 [[ "a", "b" ], [ "c" ]] 表示 a 与 b 任一加上 c。counter 为反证 ID 列表。若上游判断成立才可使用下游结论，给后者 requires 数组，引用前面已声明的结论 ID。stress 可声明额外的来源 ID 分组，模拟多篇共用数据同时失去。各字段 ID 须在本类内唯一。

## 如何读结果

inventory 和 steps 定位不可读文件、哈希变化、空文档、未命中和前置缺口。没有读到的文件不会算入 no_hits。evidence 中 linked 只代表唯一文字定位。conclusions 中 source_gap 说明支持不足，check_counter 要回看反证，counter_unavailable 表示有反证未能定位，blocked 表示某个 requires 上游未通过结构核验或待复核。linked 仍要审核推理。shared_alternatives 标出同来源家族、同字节文件或同一情景中的替代项，不可当作多份独立支撑。不得由证据丢失推出结论为假或反证消失后可推广。sensitive_to 返回逐组排除后的证据变化，available_by_group 可检查失去一个替代来源后的余量。groups_removed 同时列明同字节别名、来源家族和声明的相关性情景。默认家族为来源 ID，必须自己核查共同数据和版本。资料增加、提取更改、撤证引发新检索或改变推断规则时要重跑，静态投影只能描述固定计划下的来源可用性。

partial 表示检索或回链不完整。核对 inventory、steps 和 evidence 后在许可范围内恢复缺失输入，修复定位再写到新路径。版本变化时先检查差异，不可直接覆盖旧哈希。executed 只代表声明的搜索和结构检查已运行。脚本的 JSON 是中间证据，不包含未经审核的正式答案。
